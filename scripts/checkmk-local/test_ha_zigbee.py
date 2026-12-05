"""Tests for the CheckMK local check ha_zigbee (pytest only; no network: ask_ha() is tested against a fake server)."""
import importlib.machinery
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).parent
_loader = importlib.machinery.SourceFileLoader("ha_zigbee", str(HERE / "ha_zigbee"))
hz = importlib.util.module_from_spec(importlib.util.spec_from_loader("ha_zigbee", _loader))
_loader.exec_module(hz)


def test_parse_skips_junk_lines():
    text = "sonoff-studio-button\t5\t0\n\n bad line\nx\ty\tz\nthirdreality-kidsbath-motion\t6\t6\n"
    assert hz.parse(text) == [("sonoff-studio-button", 5, 0), ("thirdreality-kidsbath-motion", 6, 6)]


def test_template_puts_parent_name_in_front_of_sub_devices():
    # HA 2026.12 sub-devices (outlets of a dual plug) are named only "Left"/"Right"; the parent's name goes in front.
    assert "device_attr(d, 'parent_device_id')" in hz.TEMPLATE
    assert "~ ' ' ~ own) if p else own" in hz.TEMPLATE


def test_parse_keeps_spaces_in_sub_device_names():
    assert hz.parse("thirdreality-office-multiple Left\t11\t0\n") == [("thirdreality-office-multiple Left", 11, 0)]


def test_all_online_is_ok():
    (state, text, m), per = hz.judge([("a", 5, 0), ("b", 3, 0)])
    assert state == 0 and text == "2 Zigbee devices, 0 offline" and m == {"devices": 2, "offline": 0}
    assert per == {"a": (0, "online, 5 entities"), "b": (0, "online, 3 entities")}


def test_device_with_every_entity_unavailable_is_crit_and_named_in_summary():
    (state, text, m), per = hz.judge([("a", 5, 0), ("zz-bulb", 4, 4), ("b-plug", 2, 2)])
    assert per["zz-bulb"][0] == 2 and "OFFLINE" in per["zz-bulb"][1]
    assert state == 0 and text.endswith("2 offline: b-plug, zz-bulb") and m["offline"] == 2  # one alert per device


def test_some_entities_unavailable_stays_ok():
    _, per = hz.judge([("a", 6, 2)])
    assert per["a"] == (0, "online, 2 of 6 entities unavailable")


def test_device_with_no_live_entities_is_skipped():
    (_, text, _), per = hz.judge([("all-disabled", 0, 0), ("a", 1, 0)])
    assert "all-disabled" not in per and text.startswith("1 Zigbee devices")


def test_render_is_piggyback_and_hands_section_back():
    out = hz.render((0, "1 Zigbee devices, 0 offline", {"devices": 1}), {"a b": (2, "OFFLINE")}).splitlines()
    assert out[0] == "<<<<home-assistant>>>>" and out[1] == "<<<local:sep(0)>>>"
    assert out[2] == '0 "Zigbee" devices=1 1 Zigbee devices, 0 offline'
    assert out[3] == '2 "Zigbee a b" - OFFLINE'
    assert out[-2:] == ["<<<<>>>>", "<<<local:sep(0)>>>"]


class _Fake(BaseHTTPRequestHandler):
    status = 200
    body = "dev-1\t3\t0\ndev-2\t2\t2\n"
    seen = {}

    def do_POST(self):
        _Fake.seen = {"auth": self.headers.get("Authorization"), "path": self.path,
                      "template": json.loads(self.rfile.read(int(self.headers["Content-Length"])))["template"]}
        self.send_response(_Fake.status)
        self.end_headers()
        self.wfile.write(_Fake.body.encode())

    def log_message(self, *a):
        pass


@pytest.fixture
def ha(monkeypatch, tmp_path):
    srv = HTTPServer(("127.0.0.1", 0), _Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(hz, "BASE", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setattr(hz, "RESULT", str(tmp_path / "result.json"))
    tok = tmp_path / "token"
    tok.write_text("secret-token\n")
    monkeypatch.setattr(hz, "TOKEN", str(tok))
    _Fake.status, _Fake.body = 200, "dev-1\t3\t0\ndev-2\t2\t2\n"
    yield tmp_path
    srv.shutdown()
    srv.server_close()


def test_main_asks_ha_with_token_and_saves(ha, capsys):
    hz.main()
    out = capsys.readouterr().out
    assert _Fake.seen["auth"] == "Bearer secret-token" and _Fake.seen["path"] == "/api/template"
    assert "integration_entities('zha')" in _Fake.seen["template"]
    assert '0 "Zigbee" devices=2|offline=1 2 Zigbee devices, 1 offline: dev-2' in out
    assert '2 "Zigbee dev-2" - OFFLINE' in out
    assert json.loads((ha / "result.json").read_text())["per"]["dev-1"] == [0, "online, 3 entities"]


def test_ha_down_gives_one_crit_and_repeats_last_device_states(ha, capsys, monkeypatch):
    hz.main()
    capsys.readouterr()
    monkeypatch.setattr(hz, "BASE", "http://127.0.0.1:9")
    hz.main()
    out = capsys.readouterr().out.splitlines()
    assert out[2].startswith('2 "Zigbee" - Home Assistant does not answer')
    assert out[3].startswith('0 "Zigbee dev-1" - online, 3 entities (last read ')
    assert out[4].startswith('2 "Zigbee dev-2" - OFFLINE')


def test_token_refused_says_so(ha, capsys):
    _Fake.status = 401
    hz.main()
    assert "token refused" in capsys.readouterr().out


def test_no_token_is_unknown_with_fix(ha, capsys, monkeypatch):
    monkeypatch.setattr(hz, "TOKEN", str(ha / "missing"))
    hz.main()
    out = capsys.readouterr().out
    assert '3 "Zigbee" - no Home Assistant token in RAM' in out and "homeassistant-monitor-cache" in out


def test_empty_answer_is_crit(ha, capsys):
    _Fake.body = ""
    hz.main()
    assert '2 "Zigbee" - Home Assistant answered, but lists no Zigbee devices' in capsys.readouterr().out
