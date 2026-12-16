"""Filesystem fixtures live in an isolated temporary tree, never in real cache folders."""

from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import cleaner, junk, largefiles
from backend.paths import Cancelled, Context, File, expand_dirs, safe_chain
from backend.results import Scan
from backend.rules import AI_TOOLS, Locations, rules_for

MB = 1024 * 1024


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="liubai-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.p = Locations(
            *(
                str(self.root / x)
                for x in (
                    "Home",
                    "Local",
                    "Roaming",
                    "Temp",
                    "Windows",
                    "ProgramData",
                    "Home/.codex",
                    "Home/.claude",
                )
            )
        )

    def put(self, rel, data=b"content", days=40) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        modified = time.time() - days * 86400
        os.utime(path, (modified, modified))
        return path

    def scan(self, mode="all", *, days=1, ignored=()) -> Scan:
        return junk.scan(mode, Context(ignored=ignored), days, locations=self.p)


class Rules(Fixture):
    def test_tool_specific_scan_is_disjoint_and_complete(self):
        all_ids = [r.id for r in rules_for("ai", self.p)]
        targets = [r.id for name in AI_TOOLS for r in rules_for("ai", self.p, name)]
        self.assertCountEqual(all_ids, targets)
        self.put("Roaming/Cursor/Cache/test")
        self.put("Roaming/Cursor/logs/test.log")
        self.put("Roaming/Cursor/User/workspaceStorage/data")
        self.put("Roaming/Codex/Cache/test")
        r = junk.scan("ai", Context(), locations=self.p, tool="cursor")
        self.assertEqual(sum(b.count for b in r.buckets), 3)
        self.assertEqual(sum(len(b.items) for b in r.buckets), 2)
        self.assertTrue(all(b.id.startswith("cursor") for b in r.buckets))
        with self.assertRaises(ValueError):
            self.scan("../bad")

    def test_unique_rules_and_safe_defaults(self):
        rules = rules_for("all", self.p)
        self.assertEqual(len(rules), len({r.id for r in rules}))
        self.assertTrue(all(r.risk in {"protected", "review", "suggested"} for r in rules))
        self.assertTrue(all(r.risk == "review" for r in rules if r.admin))
        self.assertTrue(all(r.age >= 1 for r in rules if r.risk != "protected"))

    def test_desktop_cache_nested_and_partition(self):
        targets = [
            self.put("Roaming/Codex/web/Codex/Default/Cache/Cache_Data/data_1"),
            self.put("Roaming/Codex/web/Codex/Default/Partitions/codex-browser-app/Code Cache/js/data_2"),
            self.put("Roaming/Codex/web/Codex/codex-browser-app/GPUCache/data_3"),
            self.put("Local/Packages/OpenAI.Codex_test/LocalCache/Roaming/Codex/Cache/data_4"),
        ]
        for rel in (
            "Roaming/Codex/web/Codex/Default/Network/Cookies",
            "Roaming/Codex/web/Codex/Default/Local Storage/leveldb/abc",
            "Roaming/Codex/web/Codex/Default/IndexedDB/something",
            "Home/.codex/auth.json",
            "Home/.codex/state.sqlite",
            "Home/.codex/cache/mystery/notes.md",
            "Home/.codex/tmp/arg0/binary",
            "Home/.codex/skills/user/code",
        ):
            self.put(rel)
        r = self.scan("ai")
        self.assertEqual({f.path for b in r.buckets for f in b.items}, set(map(str, targets)))
        self.assertEqual(r.bucket("codex_cache").count, 4)

    def test_histories_works_models_are_storage_only(self):
        files = [
            "Home/.codex/sessions/a.jsonl",
            "Home/.codex/archived_sessions/b.jsonl",
            "Home/.codex/history.jsonl",
            "Home/.codex/generated_images/a/image.png",
            "Home/.codex/worktrees/work/file.py",
            "Home/.claude/projects/repo/f.jsonl",
            "Home/.claude/file-history/notes",
            "Home/.gemini/tmp/project/chats/session.json",
            "Home/.gemini/antigravity/brain/plan",
            "Home/.ollama/models/blobs/large",
            "Roaming/Cursor/User/workspaceStorage/abc/state.vscdb",
        ]
        for rel in files:
            self.put(rel)
        r = self.scan("ai")
        self.assertEqual(sum(b.protected_count for b in r.buckets), len(files))
        self.assertFalse(any(b.items for b in r.buckets))
        with self.assertRaises(ValueError):
            r.selection({"codex_history": {"all": True, "indices": []}})
        self.assertFalse(r.bucket("codex_history").page(0, "", "size")["items"])

    def test_age_and_exclusions_do_not_weaken_per_rule_minimum(self):
        self.put("Local/Codex/Logs/2026/new.log", days=2)
        self.put("Local/Codex/Logs/2026/old.log", days=8)
        self.put("Roaming/Cursor/Cache/fresh", days=0)
        self.put("Roaming/Cursor/Cache/stale", days=4)
        self.put("Roaming/Cursor/Cache/skip/a", days=40)
        self.put("Roaming/Cursor/Cache/skip-other/a", days=40)
        excluded = (str(self.root / "Roaming/Cursor/Cache/skip"),)
        r = self.scan("ai", ignored=excluded)
        self.assertEqual(r.bucket("cursor").count, 2)
        self.assertEqual(r.bucket("codex_logs").count, 1)
        r = self.scan("ai", days=14, ignored=excluded)
        self.assertEqual(r.bucket("cursor").count, 1)
        self.assertEqual(r.bucket("codex_logs").count, 0)
        self.assertEqual(self.scan("ai", ignored=(self.p.roaming,)).bucket("cursor").count, 0)

    def test_logs_and_configuration(self):
        targets = [
            self.put("Home/.claude/debug/2.txt"),
            self.put("Home/.codex/log/codex-tui.log"),
            self.put("Home/.local/share/opencode/log/old.log"),
            self.put("Roaming/Trae CN/logs/old/foo.log.1"),
        ]
        for rel in (
            "Home/.claude/debug/config.json",
            "Home/.claude/settings.json",
            "Home/.codex/log/note.md",
            "Home/.gemini/tmp/xyz/logs.json",
            "Roaming/Trae CN/User/settings.json",
        ):
            self.put(rel)
        found = [f.path for b in self.scan("ai").buckets for f in b.items]
        self.assertCountEqual(found, list(map(str, targets)))

    def test_temp_and_browser(self):
        self.put("Temp/old.tmp")
        self.put("Temp/project/.git/config")
        self.put("Temp/project/valuable")
        self.put("Temp/doc.pdf")
        self.put("Temp/session.jsonl")
        self.put("Temp/picture.png")
        self.put("Temp/now.tmp", days=1)
        self.put("Temp/playwright_chromiumdev_profile-x/Default/Cache/a")
        self.put("Temp/playwright_chromiumdev_profile-x/Default/Network/Cookies")
        self.put("Local/Google/Chrome/User Data/Profile 1/Cache/data")
        self.put("Local/Google/Chrome/User Data/Default/Network/Cookies")
        self.put("Local/Mozilla/Firefox/Profiles/xyz/cache2/entries/x")
        self.put("Roaming/Microsoft/Windows/Recent/file.lnk")
        self.put("Roaming/Microsoft/Windows/Recent/AutomaticDestinations/foo")
        r = self.scan()
        self.assertEqual(r.bucket("temp").count, 1)
        self.assertEqual(r.bucket("automation").count, 1)
        self.assertEqual(r.bucket("browser").count, 2)
        self.assertEqual(r.bucket("recent").count, 1)
        self.assertEqual(sum(b.count for b in r.buckets), 5)

    def test_project_is_scoped_by_exact_cache_locations(self):
        project = self.root / "repository"
        for rel in (
            "app/__pycache__/app.pyc",
            ".ruff_cache/x",
            ".next/cache/y",
            "web/node_modules/.cache/data",
            "web/node_modules/.vite/deps/a.js",
        ):
            self.put(Path("repository") / rel)
        for rel in (
            "app/__pycache__/script.py",
            "web/node_modules/plugin/main.js",
            "dist/bundle.js",
            "build/__pycache__/a.pyc",
            ".git/__pycache__/secret.pyc",
            ".next/server/main.js",
            ".venv/__pycache__/x.pyc",
            ".codex/.ruff_cache/cache",
        ):
            self.put(Path("repository") / rel)
        r = junk.scan("project", Context(), project=str(project))
        self.assertEqual(r.bucket("project_py").count, 2)
        self.assertEqual(r.bucket("project_web").count, 3)
        self.assertTrue(all(b.risk == "review" for b in r.buckets))

    def test_hard_link_readonly_and_linked_root(self):
        target = self.put("outside/origin")
        cache = self.root / "Roaming/Cursor/Cache"
        cache.mkdir(parents=True)
        os.link(target, cache / "linked")
        self.assertIsNone(File.read(str(target)))
        readonly = self.put("Roaming/Cursor/Cache/readonly")
        readonly.chmod(0o444)
        self.addCleanup(readonly.chmod, 0o666)
        self.assertEqual(self.scan("ai").bucket("cursor").count, 0)

    @unittest.skipUnless(os.name == "nt", "NTFS junction test")
    def test_skips_junction_in_root_wildcard_and_nested_tree(self):
        import _winapi

        self.put("outside/Cache/data")
        for rel in (
            "Roaming/Cursor/Cache",
            "Roaming/Windsurf/Cache/nested",
            "Local/Google/Chrome/User Data/fake",
        ):
            j = self.root / rel
            j.parent.mkdir(parents=True, exist_ok=True)
            _winapi.CreateJunction(str(self.root / "outside"), str(j))
            self.addCleanup(os.rmdir, str(j))
            self.assertFalse(safe_chain(str(j / "Cache")))
        self.assertEqual(sum(b.count for b in self.scan().buckets), 0)
        self.assertEqual(
            list(expand_dirs(str(self.root / "Local/Google/Chrome/User Data/*/Cache"), Context())), []
        )

    def test_invalid_and_cancelled(self):
        event = threading.Event()
        event.set()
        with self.assertRaises(Cancelled):
            junk.scan("ai", Context(event), locations=self.p)
        with self.assertRaises(ValueError):
            self.scan("bad_mode")
        self.assertFalse(safe_chain("tmp"))
        self.assertFalse(safe_chain(r"\\network.invalid\share"))


class Snapshots(Fixture):
    def test_confirmed_records_only_and_replaced_content(self):
        a = self.put("Roaming/Cursor/Cache/a")
        b = self.put("Roaming/Cursor/Cache/b")
        scan = self.scan("ai")
        selected = scan.selection({"cursor": {"all": True, "indices": []}})
        added = self.put("Roaming/Cursor/Cache/new")
        b.write_bytes(b"changed")
        r = cleaner.clean(scan, selected, "permanent", Context())
        self.assertEqual((r["removed"], r["failed"]), (1, 1))
        self.assertFalse(a.exists())
        self.assertEqual(b.read_bytes(), b"changed")
        self.assertTrue(added.exists())
        self.assertEqual(scan.bucket("cursor").count, 1)

    def test_exclusions_checked_again_and_bad_indices(self):
        a = self.put("Roaming/Cursor/Cache/a")
        b = self.put("Roaming/Cursor/Cache/b")
        scan = self.scan("ai")
        token = scan.token
        for invalid in ([True], [-1], [2], ["0"]):
            with self.assertRaises(ValueError):
                scan.selection({"cursor": {"all": False, "indices": invalid}})
        sel = scan.selection({"cursor": {"all": True, "indices": [1]}})
        self.assertEqual(len(sel["cursor"]), 1)
        r = cleaner.clean(scan, sel, "permanent", Context(ignored=(str(a.parent),)))
        self.assertTrue(a.exists() and b.exists())
        self.assertEqual(r["failed"], 1)
        self.assertNotEqual(token, scan.token)

    def test_failed_recycle_never_permanently_removes(self):
        path = self.put("Roaming/Claude/Cache/test")
        scan = self.scan("ai")
        sel = scan.selection({"claude_cache": {"all": True, "indices": []}})
        with patch("backend.cleaner.recycle", return_value=set()) as fake:
            r = cleaner.clean(scan, sel, "recycle", Context())
        fake.assert_called_once()
        self.assertTrue(path.exists())
        self.assertEqual(r["reasons"], {"recycle": 1})
        self.assertEqual(r["removed"], 0)

    def test_locked_file_can_not_be_forced(self):
        path = self.put("Roaming/Claude/Cache/test")
        scan = self.scan("ai")
        sel = scan.selection({"claude_cache": {"all": True, "indices": []}})
        with path.open("rb"):
            r = cleaner.clean(scan, sel, "permanent", Context())
        self.assertTrue(path.exists())
        self.assertEqual(r["reasons"], {"locked": 1})

    def test_bin_must_be_unchanged_and_is_separate(self):
        with (
            patch("backend.cleaner.shell.SHEmptyRecycleBin") as empty,
            patch("backend.system.recycle_info", return_value={"available": True, "count": 5, "size": 10}),
        ):
            with self.assertRaises(ValueError):
                cleaner.empty_bin({"available": True, "count": 2, "size": 7})
            empty.assert_not_called()
        self.assertNotIn("bin", [r.id for r in rules_for("all", self.p)])

    def test_paginated_selection_and_multiple_files(self):
        for i in range(99):
            self.put(f"Roaming/Cursor/Cache/file-{i:02}", b"x" * (i + 1))
        scan = self.scan("ai")
        b = scan.bucket("cursor")
        self.assertEqual(len(b.page(0, "", "size")["items"]), 80)
        self.assertEqual(len(b.page(80, "", "size")["items"]), 19)
        top = b.page(0, "FILE-9", "name")
        self.assertEqual((top["total"], top["items"][0]["name"]), (9, "file-90"))
        selected = scan.selection({"cursor": {"all": False, "indices": [0, 0, 2]}})
        self.assertEqual([f.size for f in selected["cursor"]], [99, 97])


class Comparison(Fixture):
    def test_large_files_sort_threshold_and_protected_directories(self):
        for rel in (
            "project/big2",
            "project/.codex/sessions/data",
            "project/AppData/logs/item",
            "project/.git/pack",
            "project/.ollama/models/blobs/big",
        ):
            self.put(rel, b"x" * (2 * MB))
        self.put("project/normal", b"x" * MB)
        self.put("project/small", b"s" * (MB - 1))
        r = largefiles.scan(str(self.root / "project"), 1, Context())
        self.assertEqual([x.size for x in r.bucket("large").items], [2 * MB, MB])

    def test_duplicates_compare_middle_keep_one_and_recheck(self):
        same = b"1" * MB
        a = self.put("data/original", same, days=1)
        b = self.put("data/copy", same, days=10)
        self.put("data/similar", same[: MB // 2] + b"2" + same[MB // 2 + 1 :])
        self.put("data/small", b"1")
        r = largefiles.duplicates(str(self.root / "data"), 1, Context())
        self.assertEqual(len(r.buckets), 1)
        group = r.buckets[0]
        self.assertEqual((group.count, group.public()["savings"]), (2, MB))
        self.assertEqual(group.items[0].path, str(a))
        with self.assertRaises(ValueError):
            r.selection({group.id: {"all": True, "indices": []}})
        sel = r.selection({group.id: {"all": True, "indices": [0]}})
        a.write_bytes(b"unrelated")
        out = cleaner.clean(r, sel, "permanent", Context())
        self.assertTrue(b.exists())
        self.assertEqual(out["reasons"], {"keeper": 1})

    def test_no_duplicate_from_hardlinks_and_cancellation(self):
        x = self.put("data/first", b"1" * MB)
        os.link(x, self.root / "data/alias")
        self.assertFalse(largefiles.duplicates(str(self.root / "data"), 1, Context()).buckets)
        ctx = Context()
        ctx.cancel.set()
        with self.assertRaises(Cancelled):
            largefiles.scan(str(self.root / "data"), 1, ctx)

    def test_valid_duplicate_cleanup(self):
        for i in range(3):
            self.put(f"data/copy{i}", b"1" * MB, days=i + 1)
        r = largefiles.duplicates(str(self.root / "data"), 1, Context())
        sel = r.selection({"dup0": {"all": True, "indices": [0]}})
        out = cleaner.clean(r, sel, "permanent", Context())
        self.assertTrue((self.root / "data/copy0").exists())
        self.assertEqual(len(list((self.root / "data").iterdir())), 1)
        self.assertEqual(out["size"], 2 * MB)
        self.assertEqual(r.buckets, [])


if __name__ == "__main__":
    unittest.main()
