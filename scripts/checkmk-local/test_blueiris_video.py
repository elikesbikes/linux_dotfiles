"""Tests for the CheckMK local check blueiris_video (pytest only; no network: probe() is tested against a fake server)."""
import hashlib
import importlib.machinery
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).parent
_loader = importlib.machinery.SourceFileLoader("blueiris_video", str(HERE / "blueiris_video"))
bv = importlib.util.module_from_spec(importlib.util.spec_from_loader("blueiris_video", _loader))
_loader.exec_module(bv)

PICTURE = bv.JPEG + b"x" * 2000


def cam(name, **kw):
    return dict({"optionValue": name, "isEnabled": True, "isOnline": True, "isNoSignal": False, "FPS": 20.0}, **kw)


CAMLIST = [{"optionValue": "index", "group": [], "isEnabled": True, "FPS": 5.0},
           {"optionValue": "@index", "isEnabled": True, "FPS": 5.0},
           cam("Stairs"), cam("Kitchen"), cam("off-cam", isEnabled=False, isOnline=False)]


def test_cameras_of_drops_groups_views_and_disabled():
    assert [c["optionValue"] for c in bv.cameras_of(CAMLIST)] == ["Stairs", "Kitchen"]


def test_all_good_is_ok():
    cams = bv.cameras_of(CAMLIST)
    state, text, m = bv.judge(True, cams, {"Stairs": None, "Kitchen": None}, "Stairs", 3)
    assert state == 0 and "2 cameras" in text and m == {"cameras": 2, "cameras_bad": 0, "stream_frames": 3}


@pytest.mark.parametrize("change,word", [({"isNoSignal": True}, "no signal"), ({"isOnline": False}, "offline"),
                                         ({"FPS": 0.0}, "0.0 frames/s")])
def test_one_bad_camera_is_crit_and_named(change, word):
    cams = [cam("Stairs"), cam("Kitchen", **change)]
    state, text, m = bv.judge(True, cams, {}, "Stairs", 3)
    assert state == 2 and f"Kitchen: {word}" in text and "Stairs:" not in text and m["cameras_bad"] == 1


def test_picture_missing_is_crit():
    state, text, _ = bv.judge(True, [cam("Stairs")], {"Stairs": "HTTPError"}, "Stairs", 3)
    assert state == 2 and "Stairs: no picture (HTTPError)" in text


def test_the_2026_12_01_fault_cameras_fine_but_no_live_video():
    state, text, m = bv.judge(True, [cam("Stairs"), cam("Kitchen")], {}, "Kitchen", 0)
    assert state == 2 and text.startswith("NO VIDEO") and "live video from Kitchen: 0 frames" in text
    assert m["cameras_bad"] == 0


def test_login_refused_unreachable_and_empty_list_are_crit():
    assert bv.judge(False, [], {}, "", 0)[0] == 2 and "refused" in bv.judge(False, [], {}, "", 0)[1]
    assert bv.judge(False, [], {}, "", 0, error="URLError: timed out")[0] == 2
    assert bv.judge(True, [], {}, "", 0)[0] == 2


def test_render_is_piggyback_for_the_nvr_and_hands_the_section_back():
    lines = bv.render(0, "fine", {"cameras": 2}).split("\n")
    assert lines == ["<<<<nvr-prod-2>>>>", "<<<local:sep(0)>>>", '0 "Blue Iris Video" cameras=2 fine', "<<<<>>>>",
                     "<<<local:sep(0)>>>"]
    assert "(checked 2 min ago)" in bv.render(0, "fine", {}, age=130) and ' - fine' in bv.render(0, "fine", {})


def test_read_cred(tmp_path):
    f = tmp_path / "cred"
    assert bv.read_cred(str(f)) is None
    f.write_text("monitor\np w:x")
    assert bv.read_cred(str(f)) == ("monitor", "p w:x")
    f.write_text("monitor\n")
    assert bv.read_cred(str(f)) is None


class FakeBlueIris(BaseHTTPRequestHandler):
    password = "s3cret"
    stream = True

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if body["cmd"] == "login" and "response" not in body:
            out = {"result": "fail", "session": "abc"}
        elif body["cmd"] == "login":
            good = hashlib.md5(f"monitor:abc:{self.password}".encode()).hexdigest()
            out = {"result": "success" if body["response"] == good else "fail"}
        elif body["cmd"] == "camlist":
            out = {"result": "success", "data": CAMLIST}
        else:
            out = {"result": "success"}
        data = json.dumps(out).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/image/Kitchen"):
            self.send_response(503); self.send_header("Content-Length", "0"); self.end_headers(); return
        data = PICTURE if self.path.startswith("/image/") or self.stream else b""
        if self.path.startswith("/mjpg/") and self.stream:
            data = PICTURE * 3
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def server(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), FakeBlueIris)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(bv, "BASE", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setattr(bv, "STREAM_SECONDS", 1)
    FakeBlueIris.stream = True
    yield srv
    srv.shutdown()


def test_probe_against_fake_server_finds_the_camera_without_a_picture(server):
    state, text, m = bv.probe("monitor", "s3cret", 0)
    assert state == 2 and "Kitchen: no picture (HTTPError)" in text and m["cameras"] == 2 and m["stream_frames"] == 3


def test_probe_wrong_password(server):
    assert "refused" in bv.probe("monitor", "wrong", 0)[1]


def test_probe_no_live_video(server):
    FakeBlueIris.stream = False
    state, text, m = bv.probe("monitor", "s3cret", 0)
    assert state == 2 and "live video from Stairs: 0 frames" in text


def test_probe_server_down(monkeypatch):
    monkeypatch.setattr(bv, "BASE", "http://127.0.0.1:9")
    state, text, _ = bv.probe("monitor", "x", 0)
    assert state == 2 and "does not answer" in text


def test_main_reuses_a_fresh_ok_result_and_reports_missing_login(tmp_path, monkeypatch, capsys):
    import time
    res = tmp_path / "r.json"
    monkeypatch.setattr(bv, "RESULT", str(res)); monkeypatch.setattr(bv, "CRED", str(tmp_path / "none"))
    res.write_text(json.dumps({"at": time.time() - 10, "state": 0, "text": "saved ok", "metrics": {}}))
    bv.main(); assert '0 "Blue Iris Video" - saved ok' in capsys.readouterr().out
    res.write_text(json.dumps({"at": time.time() - 10, "state": 2, "text": "saved bad", "metrics": {}}))
    bv.main(); assert '3 "Blue Iris Video" - no Blue Iris login in RAM' in capsys.readouterr().out


def _load_as(monkeypatch, host):
    """Load the script again as if it ran on `host` (SITES is read at import time)."""
    monkeypatch.setattr("socket.gethostname", lambda: host)
    monkeypatch.delenv("BLUEIRIS_URL", raising=False)
    ldr = importlib.machinery.SourceFileLoader("blueiris_video_" + host.replace("-", "_").replace(".", "_"),
                                               str(HERE / "blueiris_video"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(ldr.name, ldr))
    ldr.exec_module(mod)
    return mod


@pytest.mark.parametrize("host,url,cmk", [
    ("hailmary", "http://192.168.5.43:81", "nvr-prod-2"),
    ("hailmary.home.elikesbikes.com", "http://192.168.5.43:81", "nvr-prod-2"),
    ("nursfly-srv", "http://192.168.5.8:81", "nursfly-nvr"),
    ("tars", "http://192.168.5.43:81", "nvr-prod-2"),   # anywhere else: home's NVR, as before v1.1.0
])
def test_site_picked_by_host_name(monkeypatch, host, url, cmk):
    mod = _load_as(monkeypatch, host)
    assert (mod.BASE, mod.CMK_HOST) == (url, cmk)
    assert mod.render(0, "ok", {}).startswith(f"<<<<{cmk}>>>>")


def test_missing_login_text_names_this_host(tmp_path, monkeypatch, capsys):
    mod = _load_as(monkeypatch, "nursfly-srv")
    monkeypatch.setattr(mod, "RESULT", str(tmp_path / "r.json")); monkeypatch.setattr(mod, "CRED", str(tmp_path / "x"))
    mod.main()
    out = capsys.readouterr().out
    assert "<<<<nursfly-nvr>>>>" in out and "on nursfly-srv run" in out and out.split("\n")[2].startswith("3 ")
