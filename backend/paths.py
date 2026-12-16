"""Shared, non-following file traversal and immutable scan records."""

from __future__ import annotations

import fnmatch
import os
import stat
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

# Reparse points (including junctions), offline data and cloud placeholders.
SKIP_ATTRIBUTES = 0x400 | 0x1000 | 0x40000 | 0x400000
READ_ONLY = 0x1
SYSTEM = 0x4
SKIP_NAMES = frozenset(
    {
        "desktop.ini",
        "thumbs.db",
        "pagefile.sys",
        "hiberfil.sys",
        "swapfile.sys",
        "dumpstack.log.tmp",
        "dumpstack.log",
        "ntuser.dat",
        "usrclass.dat",
        ".env",
        ".npmrc",
        "credentials",
        "auth.json",
        "credentials.json",
        "config.toml",
        "settings.json",
        "agents.md",
        "claude.md",
        "gemini.md",
        "history.jsonl",
        "cookies",
        "login data",
        "local state",
        "preferences",
    }
)
ALWAYS_SKIP = frozenset(
    {
        "$recycle.bin",
        "system volume information",
        ".git",
        ".svn",
        ".hg",
        ".ssh",
        ".aws",
        ".gnupg",
        ".azure",
        ".kube",
        ".docker",
        "secrets",
        ".sandbox-secrets",
    }
)
PRIVATE_DIRS = frozenset(
    {
        ".codex",
        ".claude",
        ".gemini",
        ".cursor",
        ".windsurf",
        ".opencode",
        ".ollama",
        ".lmstudio",
        ".trae",
        ".kiro",
        ".qoder",
        ".continue",
        ".copilot",
        ".agents",
        ".openclaw",
        ".vscode",
        "huggingface",
        "workspacestorage",
        "globalstorage",
        "session storage",
        "local storage",
        "indexeddb",
    }
)
PROJECT_MARKERS = (".git", ".hg", "pyproject.toml", "package.json", "Cargo.toml", "AGENTS.md")
# Never interpret these as disposable Temp data, even in old unpacked folders.
KEEP_EXT = frozenset(
    {
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".pdf",
        ".psd",
        ".odt",
        ".ods",
        ".md",
        ".jsonl",
        ".key",
        ".pem",
        ".pfx",
        ".kdbx",
        ".sqlite",
        ".sqlite3",
        ".bak",
        ".vhd",
        ".vhdx",
        ".safetensors",
        ".gguf",
        ".py",
        ".rs",
        ".go",
        ".java",
        ".cpp",
        ".ps1",
        ".sh",
        ".ipynb",
        ".ts",
        ".tsx",
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".mp4",
        ".mov",
        ".mp3",
        ".wav",
    }
)
FILE_ZONES = frozenset(
    {
        "windows",
        "program files",
        "program files (x86)",
        "programdata",
        "recovery",
        "perflogs",
        "windows.old",
        "$windows.~ws",
        "$windows.~bt",
        "config.msi",
        "windowsapps",
        "msocache",
        "$winreagent",
        "appdata",
    }
)


def key(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def inside(path: str, root: str) -> bool:
    """Compare normalized paths at a directory boundary."""
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def local_path(path: str) -> bool:
    if not path or not os.path.isabs(path) or "\x00" in path:
        return False
    if os.name != "nt":
        return True
    drive, tail = os.path.splitdrive(path)
    return (
        len(drive) == 2
        and drive[0].isalpha()
        and drive[1] == ":"
        and tail.startswith(("\\", "/"))
        and ":" not in tail
        and all(not part.endswith((" ", ".")) for part in tail.replace("/", "\\").split("\\"))
    )


def regular(st: os.stat_result) -> bool:
    return not stat.S_ISLNK(st.st_mode) and not getattr(st, "st_file_attributes", 0) & SKIP_ATTRIBUTES


def plain_dir(path: str) -> bool:
    try:
        st = os.lstat(path)
        return stat.S_ISDIR(st.st_mode) and regular(st)
    except (OSError, ValueError):
        return False


def safe_chain(path: str) -> bool:
    """Validate the root as well as each ancestor, without resolving links."""
    if not local_path(path):
        return False
    while plain_dir(path):
        parent = os.path.dirname(path)
        if path == parent:
            return True
        path = parent
    return False


def allowed_source(path: str) -> bool:
    # Applies to user-selected locations, not the narrowly matched cache rules.
    parts = set(key(path).casefold().split(os.sep))
    return not parts.intersection(ALWAYS_SKIP | PRIVATE_DIRS | FILE_ZONES) and safe_chain(path)


@dataclass(frozen=True, slots=True)
class File:
    path: str
    size: int
    mtime_ns: int
    dev: int
    ino: int
    created: int

    @classmethod
    def read(cls, path: str) -> File | None:
        try:
            # DirEntry.stat on Windows may omit file IDs/link counts.
            st = os.lstat(path)
            if (
                not regular(st)
                or not stat.S_ISREG(st.st_mode)
                or st.st_nlink != 1
                or getattr(st, "st_file_attributes", 0) & (READ_ONLY | SYSTEM)
            ):
                return None
            created = getattr(st, "st_birthtime_ns", None)
            return cls(
                path,
                st.st_size,
                st.st_mtime_ns,
                st.st_dev,
                st.st_ino,
                created if created is not None else st.st_ctime_ns,
            )
        except (OSError, ValueError):
            return None

    def current(self, ignored: tuple[str, ...] = ()) -> bool:
        return (
            local_path(self.path)
            and not any(inside(key(self.path), x) for x in ignored)
            and safe_chain(os.path.dirname(self.path))
            and self.read(self.path) == self
        )

    def public(self, index: int) -> dict:
        return {
            "index": index,
            "name": os.path.basename(self.path),
            "path": self.path,
            "size": self.size,
            "mtime": self.mtime_ns // 1_000_000,
        }


class Cancelled(Exception):
    """Stop between directory entries, I/O blocks, and cleanup batches."""


@dataclass
class Context:
    cancel: threading.Event = field(default_factory=threading.Event)
    ignored: tuple[str, ...] = ()
    notify: Callable[[dict], None] | None = None
    visited: int = 0
    skipped: int = 0
    found: int = 0
    stage: str = ""
    index: int = 0
    total: int = 0
    last: float = 0
    now: float = field(default_factory=time.time)
    truncated: bool = False

    def __post_init__(self):
        self.ignored = tuple(key(x) for x in self.ignored if x)

    def excluded(self, path: str) -> bool:
        if not self.ignored:
            return False
        value = key(path)
        return any(inside(value, root) for root in self.ignored)

    def check(self):
        if self.cancel.is_set():
            raise Cancelled

    def tick(self, path: str = "", force: bool = False):
        self.check()
        if not self.notify:
            return
        now = time.monotonic()
        if force or now - self.last >= 0.18:
            self.last = now
            self.notify(
                {
                    "stage": self.stage,
                    "path": path,
                    "index": self.index,
                    "total": self.total,
                    "visited": self.visited,
                    "found": self.found,
                    "skipped": self.skipped,
                }
            )


def expand_dirs(pattern: str, ctx: Context) -> Iterator[str]:
    """Expand only single-level * components, checking them before descent."""
    ctx.check()
    if "*" not in pattern:
        if not ctx.excluded(pattern) and safe_chain(pattern):
            yield pattern
        return
    parts = pattern.split(os.sep)
    index = next(i for i, name in enumerate(parts) if "*" in name)
    base = os.sep.join(parts[:index]) + os.sep
    if not safe_chain(base) or ctx.excluded(base):
        return
    try:
        with os.scandir(base) as entries:
            for entry in entries:
                ctx.check()
                if (
                    fnmatch.fnmatchcase(entry.name.lower(), parts[index].lower())
                    and entry.name.lower() not in ALWAYS_SKIP
                    and plain_dir(entry.path)
                ):
                    yield from expand_dirs(os.path.join(entry.path, *parts[index + 1 :]), ctx)
    except OSError:
        ctx.skipped += 1


def walk(
    root: str,
    ctx: Context,
    *,
    mode: str = "cache",
    recursive: bool = True,
    patterns: tuple[str, ...] = (),
    min_size: int = 0,
    age: int = 0,
    read_only: bool = False,
) -> Iterator[tuple[str, os.stat_result]]:
    if ctx.excluded(root) or not safe_chain(root):
        return
    cutoff = ctx.now - age * 86400
    stack = [root]
    while stack:
        current = stack.pop()
        ctx.tick(current)
        if not plain_dir(current):
            ctx.skipped += 1
            continue
        if mode == "temp" and any(os.path.lexists(os.path.join(current, p)) for p in PROJECT_MARKERS):
            continue
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    ctx.check()
                    name = entry.name.lower()
                    if name in ALWAYS_SKIP or (not read_only and name in SKIP_NAMES):
                        continue
                    try:
                        st = entry.stat(follow_symlinks=False)
                        if not regular(st):
                            continue
                        if stat.S_ISDIR(st.st_mode):
                            if not recursive or ctx.excluded(entry.path):
                                continue
                            if mode in ("files", "temp") and name in PRIVATE_DIRS | FILE_ZONES:
                                continue
                            if mode == "temp" and (
                                name
                                in {
                                    "node_modules",
                                    "projects",
                                    ".venv",
                                    "venv",
                                    "backups",
                                    "sessions",
                                    "worktrees",
                                    "downloads",
                                }
                                or name.startswith(
                                    (
                                        "_mei",
                                        "playwright_chromiumdev_profile-",
                                        "puppeteer_dev_chrome_profile-",
                                    )
                                )
                            ):
                                continue
                            stack.append(entry.path)
                            continue
                        if not stat.S_ISREG(st.st_mode):
                            continue
                        ctx.visited += 1
                        if ctx.visited % 256 == 0:
                            ctx.tick(current)
                        if st.st_size < min_size or (age and st.st_mtime > cutoff):
                            continue
                        if not read_only and not st.st_size:
                            continue
                        if patterns and not any(fnmatch.fnmatchcase(name, p) for p in patterns):
                            continue
                        if mode == "temp" and os.path.splitext(name)[1] in KEEP_EXT:
                            continue
                        if not read_only and name.endswith((".part", ".crdownload", ".download", ".lock")):
                            continue
                        yield entry.path, st
                    except OSError:
                        ctx.skipped += 1
        except OSError:
            ctx.skipped += 1
