"""File tools: ordered large files and verified, byte-identical duplicates."""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from collections.abc import Iterator
from typing import BinaryIO

from backend.paths import Context, File, walk
from backend.results import MAX_ITEMS, Bucket, Scan

CHUNK = 1024 * 1024
SAMPLE = 64 * 1024
MAX_GROUPS = 300


def _candidates(root: str, minimum: int, ctx: Context) -> Iterator[File]:
    for path, _ in walk(root, ctx, mode="files", min_size=minimum * CHUNK):
        item = File.read(path)
        if not item or item.size < minimum * CHUNK:
            ctx.skipped += 1
            continue
        if ctx.found >= MAX_ITEMS:
            ctx.truncated = True
            break
        ctx.found += 1
        yield item


def scan(root: str, minimum: int, ctx: Context) -> Scan:
    ctx.stage = "查找大文件"
    items = sorted(_candidates(root, minimum, ctx), key=lambda f: f.size, reverse=True)
    ctx.check()
    b = Bucket("large", "大文件", "请确认文件用途后再处理。", "文件", items=items, roots=[root])
    return Scan("large", [b]).finish(ctx, root=root, minimum=minimum)


def _matches_handle(stream: BinaryIO, item: File) -> bool:
    info = os.fstat(stream.fileno())
    return (info.st_size, info.st_mtime_ns, info.st_ino, info.st_dev) == (
        item.size,
        item.mtime_ns,
        item.ino,
        item.dev,
    )


def digest(item: File, ctx: Context, sample: bool = False) -> str | None:
    """Check identity on the open file before reading. Never write a hash cache."""
    if not item.current(ctx.ignored):
        return None
    h = hashlib.sha256()
    try:
        with open(item.path, "rb") as stream:
            if not _matches_handle(stream, item):
                return None
            if sample:
                h.update(stream.read(SAMPLE))
                stream.seek(max(0, item.size - SAMPLE))
                h.update(stream.read(SAMPLE))
            else:
                while True:
                    ctx.tick(item.path)
                    data = stream.read(CHUNK)
                    if not data:
                        break
                    h.update(data)
            if _matches_handle(stream, item):
                return h.hexdigest()
    except OSError:
        pass
    return None


def identical(a: File, b: File, ctx: Context) -> bool:
    if a.size != b.size or (a.dev, a.ino) == (b.dev, b.ino):
        return False
    if not a.current(ctx.ignored) or not b.current(ctx.ignored):
        return False
    try:
        with open(a.path, "rb") as left, open(b.path, "rb") as right:
            if not _matches_handle(left, a) or not _matches_handle(right, b):
                return False
            while True:
                ctx.tick(a.path)
                block = left.read(CHUNK)
                if block != right.read(CHUNK):
                    return False
                if not block:
                    return _matches_handle(left, a) and _matches_handle(right, b)
    except OSError:
        return False


def _by_hash(groups: dict, ctx: Context, sample: bool) -> dict[str, list[File]]:
    ctx.stage = "比对文件首尾" if sample else "校验完整内容"
    ctx.index = 0
    ctx.total = sum(len(g) for g in groups.values() if len(g) > 1)
    matches = defaultdict(list)
    for group in groups.values():
        if len(group) < 2:
            continue
        for item in group:
            ctx.tick(item.path)
            value = digest(item, ctx, sample)
            if value:
                matches[f"{item.size}-{value}"].append(item)
            else:
                ctx.skipped += 1
            ctx.index += 1
    return matches


def duplicates(root: str, minimum: int, ctx: Context) -> Scan:
    ctx.stage = "按大小分组"
    by_size = defaultdict(list)
    for item in _candidates(root, minimum, ctx):
        by_size[item.size].append(item)
    samples = _by_hash(by_size, ctx, True)
    matches = _by_hash(samples, ctx, False)
    ctx.stage = "逐字节核对"
    ctx.total = sum(len(g) - 1 for g in matches.values())
    ctx.index = 0
    groups = []
    for value, group in matches.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda item: (-item.mtime_ns, item.path.lower()))
        verified = [group[0]]
        for item in group[1:]:
            if identical(group[0], item, ctx):
                verified.append(item)
            else:
                ctx.skipped += 1
            ctx.index += 1
        if len(verified) > 1:
            groups.append(
                Bucket(
                    f"dup{len(groups)}",
                    os.path.basename(verified[0].path),
                    "按修改时间从新到旧排列，至少保留一份。",
                    "重复文件",
                    items=verified,
                    digest=value.split("-", 1)[1],
                )
            )
    ctx.check()
    groups.sort(key=lambda b: b.items[0].size * (len(b.items) - 1), reverse=True)
    if len(groups) > MAX_GROUPS:
        ctx.truncated = True
    return Scan("duplicates", groups[:MAX_GROUPS]).finish(
        ctx, root=root, minimum=minimum, group_count=len(groups)
    )
