"""Server-owned scan snapshots. The UI can select indices, never submit paths."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field

from backend.paths import Context, File, key

PAGE = 80
MAX_ITEMS = 250_000


@dataclass(slots=True)
class Bucket:
    id: str
    name: str
    desc: str
    group: str
    risk: str = "review"  # suggested, review, protected
    age: int = 0
    admin: bool = False
    items: list[File] = field(default_factory=list)
    roots: list[str] = field(default_factory=list)
    protected_bytes: int = 0
    protected_count: int = 0
    digest: str = ""
    skipped: int = 0

    @property
    def size(self) -> int:
        return self.protected_bytes if self.risk == "protected" else sum(x.size for x in self.items)

    @property
    def count(self) -> int:
        return self.protected_count if self.risk == "protected" else len(self.items)

    def public(self) -> dict:
        protected = self.risk == "protected"
        out = {
            "id": self.id,
            "name": self.name,
            "desc": self.desc,
            "group": self.group,
            "risk": self.risk,
            "age": self.age,
            "admin": self.admin,
            "size": self.size,
            "count": self.count,
            "skipped": self.skipped,
            "detected": bool(self.roots) or bool(self.count),
            "savings": self.size - self.items[0].size
            if self.digest and self.items
            else (0 if protected else self.size),
        }
        if self.digest and self.items:
            out["first"] = self.items[0].public(0)
        return out

    def page(self, offset: int, query: str, order: str) -> dict:
        if type(offset) is not int or offset < 0 or not isinstance(query, str):
            raise ValueError("无效的分页参数")
        needle = query.strip().casefold()[:512]
        rows = [
            (i, item) for i, item in enumerate(self.items) if not needle or needle in item.path.casefold()
        ]
        # Files in junk/large buckets are pre-sorted by size.
        if order == "time":
            rows.sort(key=lambda x: x[1].mtime_ns, reverse=True)
        elif order == "name":
            rows.sort(key=lambda x: os.path.basename(x[1].path).casefold())
        elif order == "small":
            rows.sort(key=lambda x: x[1].size)
        return {
            "total": len(rows),
            "offset": offset,
            "roots": self.roots,
            "items": [item.public(i) for i, item in rows[offset : offset + PAGE]],
        }


@dataclass
class Scan:
    kind: str
    buckets: list[Bucket]
    token: str = field(default_factory=lambda: secrets.token_hex(16))
    meta: dict = field(default_factory=dict)

    def finish(self, ctx: Context, **extra) -> Scan:
        self.meta.update(visited=ctx.visited, skipped=ctx.skipped, truncated=ctx.truncated, **extra)
        return self

    def public(self) -> dict:
        return {
            "token": self.token,
            "kind": self.kind,
            "meta": self.meta,
            "buckets": [b.public() for b in self.buckets],
        }

    def bucket(self, ident: str) -> Bucket:
        for b in self.buckets:
            if b.id == ident:
                return b
        raise ValueError("项目已过期，请重新扫描")

    def selection(self, choices: dict) -> dict[str, list[File]]:
        """'all' uses indices as exceptions, otherwise indices are inclusions."""
        if not isinstance(choices, dict) or not choices:
            raise ValueError("请先选择文件")
        result = {}
        seen = set()
        for ident, spec in choices.items():
            b = self.bucket(ident)
            if (
                b.risk == "protected"
                or not isinstance(spec, dict)
                or type(spec.get("all")) is not bool
                or not isinstance(spec.get("indices"), list)
            ):
                raise ValueError("该项目不支持清理")
            ids = spec["indices"]
            if len(ids) > len(b.items) or any(type(i) is not int or not 0 <= i < len(b.items) for i in ids):
                raise ValueError("选择已过期，请重新扫描")
            picked = set(ids)
            group = [f for i, f in enumerate(b.items) if (i in picked) != spec["all"]]
            if b.digest and len(group) >= len(b.items):
                raise ValueError("每组重复文件至少要保留一份")
            for f in group:
                path = key(f.path)
                if path in seen:
                    raise ValueError("同一路径不能重复清理")
                seen.add(path)
            if group:
                result[ident] = group
        if not result:
            raise ValueError("请先选择文件")
        return result

    def after_cleanup(self, removed: set[File]) -> None:
        """Re-key all indices, leaving failed and unselected files visible."""
        for b in self.buckets:
            b.items = [f for f in b.items if f not in removed]
        self.buckets = [b for b in self.buckets if not b.digest or len(b.items) >= 2]
        self.token = secrets.token_hex(16)
