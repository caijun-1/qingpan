"""The app bridge accepts selections from a live snapshot, never arbitrary file paths."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import junk
from backend.paths import Cancelled
from backend.preferences import DEFAULTS, Preferences
from backend.rules import Locations
from backend.service import Service


def finish(s, job, timeout=10):
    assert "id" in job, job
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        data = s.status(job["id"])
        if not data["running"]:
            return data
        time.sleep(0.01)
    raise AssertionError("Timed out waiting for worker")


class LocalService(unittest.TestCase):
    def setUp(self):
        area = Path(__file__).resolve().parents[1] / "build" / "fixture"
        area.mkdir(exist_ok=True, parents=True)
        tmp = tempfile.TemporaryDirectory(dir=area)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        locations = Locations(
            *(
                str(self.root / p)
                for p in (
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
        loc = patch.object(Locations, "system", return_value=locations)
        loc.start()
        self.addCleanup(loc.stop)
        self.s = Service(self.root)
        self.path = self.root / "Roaming" / "Cursor" / "Cache" / "test-file-name-sensitive"
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"liubai content")
        old = time.time() - 90 * 86400
        os.utime(self.path, (old, old))
        self.picks = {"cursor": {"all": True, "indices": []}}

    def ai(self):
        scan = finish(self.s, self.s.start_scan("ai"))
        self.assertNotIn("error", scan)
        return scan["result"]["token"]

    def test_expired_plan_wrong_mode_and_replay(self):
        self.s.settings("update", {"delete_mode": "permanent"})
        token = self.ai()
        plan = self.s.prepare(token, self.picks)
        self.assertEqual(self.s.review(plan["id"])["items"][0]["path"], str(self.path))
        self.assertIn("error", self.s.review("unknown"))
        self.assertEqual(plan["size"], self.path.stat().st_size)
        self.assertIn("error", self.s.execute(plan["id"], "recycle"))
        self.s._plan["expires"] = time.monotonic() - 0.1
        self.assertIn("error", self.s.review(plan["id"]))
        self.assertIn("error", self.s.execute(plan["id"], "permanent"))
        self.assertTrue(self.path.exists())
        plan = self.s.prepare(token, self.picks)
        result = finish(self.s, self.s.execute(plan["id"], "permanent"))["result"]
        self.assertEqual(result["removed"], 1)
        self.assertFalse(self.path.exists())
        self.assertIn("error", self.s.execute(plan["id"], "permanent"))
        self.assertIn("error", self.s.prepare(token, self.picks))
        raw = self.s._prefs.path.read_text(encoding="utf-8")
        self.assertNotIn(self.path.name, raw)
        self.assertNotIn(str(self.root), raw)
        self.assertEqual(Preferences(self.root).values["deleted"], len(b"liubai content"))

    def test_settings_invalidates_existing_selection(self):
        token = self.ai()
        plan = self.s.prepare(token, self.picks)
        self.assertEqual(plan["mode"], "recycle")
        self.s.settings("update", {"age": 3})
        self.assertIn("error", self.s.execute(plan["id"], "recycle"))
        self.assertIn("error", self.s.details(token, "cursor"))
        self.assertTrue(self.path.exists())

    def test_forged_path_unknown_token_protected_category(self):
        self.assertIn("error", self.s.prepare("random", self.picks))
        self.assertIn("error", self.s.start_scan("large", str(self.path.parent), 200))
        self.assertIn("error", self.s.start_scan("project", os.path.splitdrive(self.path)[0] + "\\"))
        self.assertIn("error", self.s.start_scan("other"))
        self.assertIn("error", self.s.prepare(self.ai(), {"codex_history": {"all": True, "indices": []}}))
        self.assertFalse(self.s.reveal("not-a-token", "cursor", 0))
        self.assertTrue(self.path.exists())

    def test_folder_picker_scope_and_exclude(self):
        folder = str(self.path.parent)
        self.assertEqual(self.s._remember(folder, False)["folder"], folder)
        self.assertIn("error", self.s.start_scan("large", folder, 0))
        self.assertIn("error", self.s.start_scan("duplicates", folder, True))
        self.assertIn("result", finish(self.s, self.s.start_scan("large", folder, 50)))
        self.s._remember(folder, True)
        self.assertIn("error", self.s.start_scan("large", folder, 50))
        self.assertEqual(self.s.details(self.ai(), "cursor")["total"], 0)
        self.s.settings("remove_exclusion", folder)
        self.assertEqual(self.s.details(self.ai(), "cursor")["total"], 1)

    def test_cancel_isolated_task_and_busy(self):
        signal = threading.Event()

        def wait_for_cancel(kind, ctx, *args):
            signal.set()
            ctx.cancel.wait(3)
            raise Cancelled

        with patch.object(junk, "scan", side_effect=wait_for_cancel):
            job = self.s.start_scan("all")
            self.assertTrue(signal.wait(2))
            self.assertFalse(self.s.cancel("wrong-id"))
            self.assertIn("error", self.s.start_scan("ai"))
            self.assertIn("error", self.s.settings("update", {"age": 30}))
            self.assertTrue(self.s.cancel(job["id"]))
            self.assertTrue(finish(self.s, job)["cancelled"])
        self.assertTrue(self.ai())
        self.assertTrue(self.path.exists())

    def test_worker_error_recovery(self):
        with patch.object(junk, "scan", side_effect=OSError("fixture")):
            self.assertIn("error", finish(self.s, self.s.start_scan("dev")))
        self.assertFalse(self.s._busy())
        self.assertTrue(self.ai())

    def test_no_settings_mutation_for_unrecognized_fields(self):
        for patch_ in (
            {"age": 0},
            {"theme": "evil"},
            {"delete_mode": None},
            {"history": []},
            {"min_mb": True},
            {"excluded": []},
            {"deleted": 999999999},
        ):
            self.assertIn("error", self.s.settings("update", patch_))
        self.assertEqual(self.s.boot()["settings"]["deleted"], 0)
        self.assertFalse(self.s._prefs.path.exists())

    def test_history_mode_accounting_clear_does_not_touch_files(self):
        pref = self.s._prefs
        for mode in ("recycle", "permanent", "bin"):
            pref.record(
                {
                    "mode": mode,
                    "kind": "bin" if mode == "bin" else "dev",
                    "removed": 1,
                    "failed": 0,
                    "size": 5000,
                    "cancelled": False,
                }
            )
        self.assertEqual(pref.values["recycled"], 5000)
        self.assertEqual(pref.values["deleted"], 10000)
        self.assertEqual(len(pref.values["history"]), 3)
        self.s.settings("clear_history")
        self.assertEqual(pref.values["history"], [])
        self.assertTrue(self.path.exists())

    def test_legacy_theme_and_threshold_only(self):
        legacy = self.root / "QingPan" / "settings.json"
        legacy.parent.mkdir()
        legacy.write_text(
            json.dumps({"theme": "dark", "delete_mode": "permanent", "min_mb": 500, "total_freed": 4000})
        )
        pref = Preferences(self.root)
        self.assertEqual(pref.values["theme"], "dark")
        self.assertEqual(pref.values["delete_mode"], "recycle")
        self.assertEqual(pref.values["min_mb"], 500)
        self.assertEqual(pref.values["deleted"], 0)
        self.assertFalse(pref.path.exists())
        pref.update({"theme": "system"})
        self.assertEqual(Preferences(self.root).values["theme"], "system")
        self.assertEqual(json.loads(legacy.read_text())["theme"], "dark")

    def test_malformed_settings_recover(self):
        p = self.s._prefs.path
        p.parent.mkdir()
        p.write_text("{bad")
        prefs = Preferences(self.root)
        for k, v in DEFAULTS.items():
            self.assertEqual(v, prefs.values[k])
        p.write_text('{"theme":[],"age":"oops","history":[null,{}],"deleted":-5}')
        prefs = Preferences(self.root)
        self.assertEqual(prefs.values["history"], [])
        self.assertEqual(prefs.values["deleted"], 0)
        self.assertTrue(self.path.exists())


if __name__ == "__main__":
    unittest.main()
