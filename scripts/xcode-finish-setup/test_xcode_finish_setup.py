"""The repair script against a fake Xcode: no macOS, root or download needed."""
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("xcode-finish-setup.sh")
XB = """#!/bin/bash
echo "$*" >> "$W/calls"
case $1 in
  -checkFirstLaunchStatus) [ -e "$W/setup" ] ;;
  -runFirstLaunch) [ -e "$W/stuck" ] || touch "$W/setup" ;;
  -downloadComponent) [ -e "$W/stuck" ] || touch "$W/metal" ;;
esac
"""
FAKES = {
    "plutil": 'cat "$W/build" 2>/dev/null',
    "xcrun": 'case $1 in metal) [ -e "$W/metal" ];; simctl) [ -e "$W/sims" ] && echo "iPhone 17";; esac',
    "pgrep": '[ -e "$W/building" ]',
    "codesign": '[ ! -e "$W/unsigned" ]',
    "logger": "true",
    "df": 'printf "h\\nd 1 1 %s\\n" "$(cat "$W/free")"',
    "sleep": '[ ! -e "$W/changing" ] || echo NEW > "$W/build"',
}


@pytest.fixture
def w(tmp_path):
    xb = tmp_path / "Xcode.app/Contents/Developer/usr/bin/xcodebuild"
    xb.parent.mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    for p, body in [(xb, XB)] + [(tmp_path / "bin" / n, "#!/bin/bash\n" + b + "\n") for n, b in FAKES.items()]:
        p.write_text(body)
        p.chmod(0o755)
    (tmp_path / "build").write_text("27C47")
    (tmp_path / "free").write_text(str(28 * 1048576))
    (tmp_path / "sims").touch()
    return tmp_path


def run(w, *args):
    env = dict(os.environ, W=str(w), T_XCODE=str(w / "Xcode.app"), T_STATE=str(w / "state"), T_PATH=str(w / "bin"))
    r = subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=20)
    f = w / "calls"
    did = [c for c in (f.read_text().splitlines() if f.exists() else []) if c != "-checkFirstLaunchStatus"]
    return r.returncode, r.stdout, did


def test_all_well_does_nothing(w):
    (w / "setup").touch(), (w / "metal").touch()
    assert run(w) == (0, "", [])


def test_after_an_update_both_are_repaired(w):
    rc, out, did = run(w)
    assert rc == 0 and "is ready" in out
    assert did == ["-runFirstLaunch", "-downloadComponent MetalToolchain"]
    assert not list((w / "state").iterdir())


def test_check_only_reports(w):
    rc, out, did = run(w, "--check")
    assert rc == 1 and "setup-not-finished metal-missing" in out and did == []


@pytest.mark.parametrize("flag", ["building", "changing", "unsigned"])
def test_keeps_its_hands_off(w, flag):
    (w / flag).touch()
    assert run(w)[2] == []


def test_low_disk_space_skips_the_download(w):
    (w / "free").write_text(str(2 * 1048576))
    rc, out, did = run(w)
    assert rc == 1 and did == ["-runFirstLaunch"] and "2 GB free" in out


def test_stops_after_three_tries_a_day(w):
    (w / "stuck").touch()
    for _ in range(5):
        rc, _, did = run(w)
        assert rc == 1
    assert did.count("-runFirstLaunch") == 3


def test_xcode_being_replaced(w):
    (w / "build").unlink()
    rc, out, did = run(w)
    assert rc == 0 and did == [] and "no Xcode version" in out
