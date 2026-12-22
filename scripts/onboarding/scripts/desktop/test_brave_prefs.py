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
DATA = {"prefs": {"bookmark_bar.show_on_all_tabs": True, "search.suggest_enabled": None}, "bookmarks": 1, "extensions": ["storeext"]}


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

    def run_(self, cmd, data=None, text=None):
        # a made-up keyring: the real one is never touched
        tool = self.root / "secret-tool"
        tool.write_text("#!/bin/sh\nprintf made-up-key\n", encoding="utf-8")
        tool.chmod(0o755)
        env = {**os.environ, "BRAVE_DIR": str(self.root), "XDG_STATE_HOME": str(self.root / "state"),
               "PATH": f"{self.root}:{os.environ['PATH']}"}
        return subprocess.run([sys.executable, str(HELPER), cmd], input=json.dumps(data) if text is None else text, capture_output=True, text=True, env=env)

    def test_apply_sets_unsets_and_keeps_the_rest(self):
        self.assertEqual(self.run_("apply", DATA).returncode, 0)
        p = self.read()
        self.assertTrue(p["bookmark_bar"]["show_on_all_tabs"])
        self.assertNotIn("suggest_enabled", p["search"])
        self.assertEqual(p["keep"], "é")
        self.assertEqual(self.prefs.stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(list((self.root / "state/onboarding/backups/brave").iterdir())), 1)

    def test_sync_choices_wait_for_the_chain(self):
        self.run_("apply", DATA)
        self.assertNotIn("sync", self.read())
        self.assertIn("not in the Brave Sync chain", self.run_("check", DATA).stdout)
        self.write({**self.read(), "brave_sync_v2": {"seed": "made-up"}})
        self.assertEqual(self.run_("has-chain").returncode, 0)
        self.run_("apply", DATA)
        self.assertIs(self.read()["sync"]["keep_everything_synced"], True)

    def test_same_only_once_the_data_is_here(self):
        self.write({"brave_sync_v2": {"seed": "made-up"}})
        self.run_("apply", DATA)
        res = self.run_("check", DATA)
        self.assertEqual(res.returncode, 1)
        for text in ("still starting", "0 here, 1 on tars", "storeext missing"):
            self.assertIn(text, res.stdout)
        p = self.read()
        p["sync"]["feature_status_for_sync_to_signin"] = 3
        p["extensions"] = {"settings": {"storeext": {"location": 1}}}
        self.write(p)
        (self.root / "Default/Bookmarks").write_text(json.dumps({"roots": {"bar": {"children": [{"type": "url"}]}}}))
        self.assertEqual(self.run_("check", DATA).returncode, 0, self.run_("check", DATA).stdout)

    def test_a_stale_lock_is_not_a_running_brave(self):
        os.symlink("oldname-999999999", self.root / "SingletonLock")
        self.assertEqual(self.run_("apply", DATA).returncode, 0)

    def test_code_goes_in_locked_and_comes_back_out(self):
        code = " ".join(["abandon"] * 24)
        res = self.run_("code-in", text=code + "\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("abandon", self.prefs.read_text(encoding="utf-8") + res.stdout + res.stderr)
        self.assertTrue(self.read()["sync"]["has_setup_completed"])
        self.assertEqual(self.run_("code-out").stdout, code)
        self.assertNotEqual(self.run_("code-in", text=code).returncode, 0)  # never replaces a chain

    def test_a_bad_code_is_refused_and_not_repeated(self):
        res = self.run_("code-in", text="secret words here")
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn("secret words", res.stderr + res.stdout)
        self.assertNotIn("brave_sync_v2", self.read())

    def test_export_never_carries_the_sync_code(self):
        self.write({"brave_sync_v2": {"seed": "SECRETSEED"}, "sync": {"passwords": True}})
        self.assertNotIn("SECRETSEED", self.run_("export").stdout)


if __name__ == "__main__":
    unittest.main()
