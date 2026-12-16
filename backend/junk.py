"""Match a finite set of cache rules, or find generated caches in a chosen project."""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

from backend.paths import (
    ALWAYS_SKIP,
    FILE_ZONES,
    PRIVATE_DIRS,
    Context,
    File,
    expand_dirs,
    key,
    plain_dir,
    safe_chain,
    walk,
)
from backend.results import MAX_ITEMS, Bucket, Scan
from backend.rules import DEV, Locations, Rule, Source, rules_for

PY_CACHE = {"__pycache__": ("*.pyc", "*.pyo"), ".pytest_cache": (), ".mypy_cache": (), ".ruff_cache": ()}
WEB_CACHE = {"node_modules": (".cache", ".vite"), ".next": ("cache",), ".turbo": ("cache",)}
NO_PROJECT_DESCENT = (
    ALWAYS_SKIP
    | PRIVATE_DIRS
    | FILE_ZONES
    | {
        ".venv",
        "venv",
        "env",
        "vendor",
        "dist",
        "build",
        "target",
        "out",
        ".idea",
        ".gradle",
    }
)


def project_sources(root: str, ctx: Context) -> Iterator[tuple[str, Source]]:
    """Never treat the parent build output, environment or dependencies as junk."""
    if not safe_chain(root) or ctx.excluded(root):
        return
    stack = [root]
    while stack:
        current = stack.pop()
        ctx.tick(current)
        if not plain_dir(current):
            continue
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    ctx.check()
                    name = entry.name.lower()
                    if name in NO_PROJECT_DESCENT or not entry.is_dir(follow_symlinks=False):
                        continue
                    if not plain_dir(entry.path) or ctx.excluded(entry.path):
                        continue
                    if name in PY_CACHE:
                        yield "py", Source(entry.path, PY_CACHE[name])
                    elif name in WEB_CACHE:
                        for folder in WEB_CACHE[name]:
                            yield "web", Source(os.path.join(entry.path, folder))
                    else:
                        stack.append(entry.path)
        except OSError:
            ctx.skipped += 1


def project_rules(root: str, ctx: Context) -> list[Rule]:
    ctx.stage = "正在定位项目缓存"
    sources = {"py": [], "web": []}
    for kind, src in project_sources(root, ctx):
        sources[kind].append(src)
    return [
        Rule(
            "project_py",
            "Python 项目缓存",
            "字节码以及 pytest、mypy、Ruff 缓存。",
            DEV,
            tuple(sources["py"]),
            "review",
        ),
        Rule(
            "project_web",
            "前端构建缓存",
            "只匹配依赖目录下的 .cache、.vite 与 Next.js、Turbo 缓存。",
            DEV,
            tuple(sources["web"]),
            "review",
        ),
    ]


class _Claims:
    """One count per local path, with one memory limit for all workers."""

    def __init__(self):
        self.paths: set[str] = set()
        self.lock = threading.Lock()

    def claim(self, path: str, ctx: Context) -> bool:
        ident = key(path)
        with self.lock:
            if ident in self.paths:
                return False
            if len(self.paths) >= MAX_ITEMS:
                ctx.truncated = True
                return False
            self.paths.add(ident)
            return True


def _scan(rule: Rule, ctx: Context, seen: _Claims, age_days: int) -> Bucket:
    protected = rule.risk == "protected"
    age = 0 if protected else max(age_days, rule.age)
    bucket = Bucket(rule.id, rule.name, rule.desc, rule.group, rule.risk, age, rule.admin)
    before = ctx.skipped
    roots = set()
    for src in rule.sources:
        for root in expand_dirs(src.path, ctx):
            # A second source may intentionally restrict a different filename pattern.
            if (key(root), src.patterns) in roots:
                continue
            roots.add((key(root), src.patterns))
            bucket.roots.append(root)
            for path, st in walk(
                root,
                ctx,
                mode=rule.mode,
                recursive=src.recursive,
                patterns=src.patterns,
                age=age,
                read_only=protected,
            ):
                if protected:
                    bucket.protected_bytes += st.st_size
                    bucket.protected_count += 1
                    continue
                if not seen.claim(path, ctx):
                    if ctx.truncated:
                        break
                    continue
                item = File.read(path)
                if not item or item.mtime_ns > (ctx.now - age * 86400) * 1e9:
                    ctx.skipped += 1
                    continue
                bucket.items.append(item)
                ctx.found += 1
            if ctx.truncated and not protected:
                break
        if ctx.truncated and not protected:
            break
    bucket.items.sort(key=lambda item: item.size, reverse=True)
    bucket.skipped = ctx.skipped - before
    return bucket


def scan(
    kind: str,
    ctx: Context,
    age_days: int = 1,
    project: str = "",
    locations: Locations | None = None,
    tool: str = "",
) -> Scan:
    rules = project_rules(project, ctx) if kind == "project" else rules_for(kind, locations, tool)
    ctx.check()
    seen = _Claims()
    ctx.total = len(rules)
    # Start the deepest directory trees first. Small rule sets run synchronously.
    if len(rules) <= 2:
        result = Scan(kind, [])
        for i, rule in enumerate(rules):
            ctx.index, ctx.stage = i, rule.name
            ctx.tick()
            result.buckets.append(_scan(rule, ctx, seen, age_days))
        ctx.check()
        return result.finish(ctx, root=project, age=age_days, tool=tool)

    progress_lock = threading.Lock()
    children = {r.id: Context(ctx.cancel, ctx.ignored, now=ctx.now) for r in rules}

    def report(data):
        with progress_lock:
            ctx.stage = data["stage"]
            ctx.visited = sum(c.visited for c in children.values())
            ctx.found = sum(c.found for c in children.values())
            ctx.skipped = sum(c.skipped for c in children.values())
            ctx.tick(data["path"])

    def run(rule):
        child = children[rule.id]
        child.stage = rule.name
        child.notify = report
        result = _scan(rule, child, seen, age_days)
        with progress_lock:
            ctx.index += 1
        return result

    heavy = {"npm", "npx", "antigravity_history", "cursor_workspace", "trae_workspace", "pip"}
    order = sorted(rules, key=lambda r: r.id not in heavy)
    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="cache") as pool:
        futures = {r.id: pool.submit(run, r) for r in order}
        # Preserve the catalogue order regardless of filesystem timing.
        result = Scan(kind, [futures[r.id].result() for r in rules])
    ctx.check()
    ctx.truncated = any(c.truncated for c in children.values())
    report({"stage": "整理扫描结果", "path": ""})
    return result.finish(ctx, root=project, age=age_days, tool=tool)
