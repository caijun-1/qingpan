"""Atomic, local preferences. History entries contain counts, never file paths."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from backend.paths import local_path

CHOICES = {
    "theme": ("light", "dark", "system"),
    "delete_mode": ("recycle", "permanent"),
    "age": (1, 3, 7, 14, 30, 60, 90),
    "min_mb": (50, 100, 200, 500, 1024, 2048, 5120),
    "duplicate_mb": (1, 5, 10, 50, 100, 500),
}
DEFAULTS = {"theme": "light", "delete_mode": "recycle", "age": 1, "min_mb": 200, "duplicate_mb": 5}
HISTORY_LIMIT = 50


def _load_json(path: Path) -> dict:
    try:
        if path.stat().st_size < 1_048_576:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
    except (OSError, ValueError):
        pass
    return {}


def _valid(name: str, value) -> bool:
    return name in CHOICES and type(value) is type(DEFAULTS[name]) and value in CHOICES[name]


def _history(rows) -> list:
    if not isinstance(rows, list):
        return []
    return [
        row
        for row in rows[:HISTORY_LIMIT]
        if isinstance(row, dict)
        and row.get("kind") in ("all", "ai", "dev", "project", "large", "duplicates", "bin")
        and row.get("mode") in ("recycle", "permanent", "bin")
        and isinstance(row.get("time"), str)
        and all(type(row.get(k)) is int and row[k] >= 0 for k in ("removed", "size", "failed"))
    ]


class Preferences:
    def __init__(self, base: Path | None = None):
        base = base or Path(os.environ.get("APPDATA") or Path.home())
        self.path = base / "Liubai" / "settings.json"
        raw = _load_json(self.path)
        if not self.path.exists():
            legacy = _load_json(base / "QingPan" / "settings.json")
            # Do not carry over destructive defaults or inaccurate v1 space counters.
            raw = {name: legacy.get(name) for name in ("theme", "min_mb")}
        self.values = dict(DEFAULTS)
        self.values.update({k: v for k, v in raw.items() if _valid(k, v)})
        paths = raw.get("excluded", [])
        self.values["excluded"] = (
            [x for x in paths if isinstance(x, str) and local_path(x)] if isinstance(paths, list) else []
        )
        self.values["history"] = _history(raw.get("history"))
        for field in ("recycled", "deleted"):
            value = raw.get(field)
            self.values[field] = value if type(value) is int and value >= 0 else 0

    def update(self, patch: dict):
        if not isinstance(patch, dict) or not all(_valid(k, v) for k, v in patch.items()):
            raise ValueError("设置值无效")
        self._commit(patch)

    def exclusions(self, paths: list[str]):
        self._commit({"excluded": list(paths)})

    def clear_history(self):
        self._commit({"history": [], "recycled": 0, "deleted": 0})

    def record(self, result: dict):
        if not result["removed"] and not result["failed"]:
            return
        row = {name: result[name] for name in ("kind", "mode", "removed", "size", "failed", "cancelled")}
        row["time"] = time.strftime("%Y-%m-%d %H:%M")
        counter = "recycled" if row["mode"] == "recycle" else "deleted"
        self._commit(
            {
                "history": [row, *self.values["history"]][:HISTORY_LIMIT],
                counter: self.values[counter] + row["size"],
            }
        )

    def _commit(self, patch: dict):
        data = {**self.values, **patch}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent, delete=False, suffix=".tmp"
            ) as stream:
                tmp = Path(stream.name)
                json.dump(data, stream, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
            self.values = data
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
