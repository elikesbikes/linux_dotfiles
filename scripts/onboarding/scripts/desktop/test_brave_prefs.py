#!/usr/bin/env python3
"""Tests for brave_prefs.py on a throwaway profile. Run: python3 test_brave_prefs.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HELPER = Path(__file__).with_name("brave_prefs.py")
EXT = {"location": 4, "path": os.path.expanduser("~/x/extension")}
DATA = {"prefs": {"bookmark_bar.show_on_all_tabs": True, "search.suggest_enabled": None, "sync.passwords": True}, "unpacked": {"abc": EXT}}


class BravePrefs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "Default").mkdir()
        self.prefs = self.root / "Default/Preferences"
        self.write({"search": {"suggest_enabled": True}, "keep": "é"})

    def write(self, d):
        self.prefs.write_text(json.dumps(d), encoding="utf-8")

    def read(self):
        return json.loads(self.prefs.read_text(encoding="utf-8"))

    def run_(self, cmd, data=None):
        env = {**os.environ, "BRAVE_DIR": str(self.root), "XDG_STATE_HOME": str(self.root / "state")}
        return subprocess.run([sys.executable, str(HELPER), cmd], input=json.dumps(data), capture_output=True, text=True, env=env)

    def test_apply_sets_unsets_and_keeps_the_rest(self):
        self.assertEqual(self.run_("apply", DATA).returncode, 0)
        p = self.read()
        self.assertTrue(p["bookmark_bar"]["show_on_all_tabs"])
        self.assertNotIn("suggest_enabled", p["search"])
        self.assertEqual(p["keep"], "é")
        self.assertEqual(p["extensions"]["settings"]["abc"], EXT)
        self.assertEqual(self.prefs.stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(list((self.root / "state/onboarding/backups/brave").iterdir())), 1)

    def test_sync_choices_wait_for_the_chain(self):
        self.run_("apply", DATA)
        self.assertNotIn("sync", self.read())
        self.assertIn("not in the Brave Sync chain", self.run_("check", DATA).stdout)
        self.write({**self.read(), "brave_sync_v2": {"seed": "made-up"}})
        self.assertEqual(self.run_("has-chain").returncode, 0)
        self.assertEqual(self.run_("check", DATA).returncode, 1)
        self.run_("apply", DATA)
        self.assertEqual(self.run_("check", DATA).returncode, 0)

    def test_a_stale_lock_is_not_a_running_brave(self):
        os.symlink("oldname-999999999", self.root / "SingletonLock")
        self.assertEqual(self.run_("apply", DATA).returncode, 0)

    def test_export_never_carries_the_sync_code(self):
        self.write({"brave_sync_v2": {"seed": "SECRETSEED"}, "sync": {"passwords": True}})
        self.assertNotIn("SECRETSEED", self.run_("export").stdout)


if __name__ == "__main__":
    unittest.main()
