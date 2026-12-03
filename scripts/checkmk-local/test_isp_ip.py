"""Tests for the CheckMK local check isp_ip (pytest only; no network). Addresses are from the documentation ranges."""
import importlib.machinery
import importlib.util
import json

HERE = __import__("pathlib").Path(__file__).parent
_loader = importlib.machinery.SourceFileLoader("isp_ip", str(HERE / "isp_ip"))
ii = importlib.util.module_from_spec(importlib.util.spec_from_loader("isp_ip", _loader))
_loader.exec_module(ii)

A, B = "203.0.113.7", "198.51.100.9"
NOW = 1_800_000_000.0


def test_parse_reads_both_sources_and_rejects_junk():
    assert ii.parse("cloudflare", f"fl=1\nh=1.1.1.1\nip={A}\nts=1\n") == A
    assert ii.parse("icanhazip", f"{B}\n") == B
    assert ii.parse("icanhazip", "<html>") is None
    assert ii.parse("icanhazip", "2001:db8::1") is None       # IPv4 only


def test_first_run_records_the_ip():
    state, text, _, new = ii.judge({"cloudflare": A, "icanhazip": A}, None, NOW)
    assert state == 0 and text.startswith(A) and new == {"ip": A, "since": NOW}


def test_same_ip_is_ok_with_days():
    saved = {"ip": A, "since": NOW - 3 * 86400}
    state, text, m, new = ii.judge({"cloudflare": A, "icanhazip": A}, saved, NOW)
    assert state == 0 and "unchanged since" in text and m == {"days_same": 3.0} and new is saved


def test_a_change_warns_names_both_and_clears_after_a_day():
    saved = {"ip": A, "since": NOW - 86400}
    state, text, _, new = ii.judge({"cloudflare": B, "icanhazip": B}, saved, NOW)
    assert state == 1 and f"{A} -> {B}" in text and new["ip"] == B and new["previous"] == A
    state, text, _, _ = ii.judge({"cloudflare": B, "icanhazip": B}, new, NOW + 3600)
    assert state == 1 and "clears 24 h after" in text
    state, text, _, _ = ii.judge({"cloudflare": B, "icanhazip": B}, new, NOW + 25 * 3600)
    assert state == 0 and text.startswith(B)


def test_disagreeing_services_warn_and_keep_the_saved_ip():
    saved = {"ip": A, "since": NOW}
    state, text, _, new = ii.judge({"cloudflare": A, "icanhazip": B}, saved, NOW)
    assert state == 1 and "disagree" in text and new is saved


def test_one_service_down_still_works_and_says_so():
    state, text, _, _ = ii.judge({"cloudflare": A, "icanhazip": None}, {"ip": A, "since": NOW}, NOW)
    assert state == 0 and "did not answer" in text


def test_no_answer_is_crit_and_keeps_the_saved_ip():
    saved = {"ip": A, "since": NOW}
    state, text, _, new = ii.judge({"cloudflare": None, "icanhazip": None}, saved, NOW)
    assert state == 2 and "internet down" in text and new is saved


def test_main_writes_piggyback_and_state(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ii, "STATE", str(tmp_path / "s.json"))
    monkeypatch.setattr(ii, "lookup", lambda: {"cloudflare": A, "icanhazip": A})
    monkeypatch.setattr(ii, "router_wan", lambda: A)
    ii.main()
    out = capsys.readouterr().out.splitlines()
    assert out[:2] == ["<<<<isp-home>>>>", "<<<local:sep(0)>>>"] and out[2].startswith(f'0 "Public IP" - {A}')
    assert out[-2:] == ["<<<<>>>>", "<<<local:sep(0)>>>"]
    assert json.loads((tmp_path / "s.json").read_text())["ip"] == A


def test_router_agreeing_is_ok_and_said():
    state, text, _, _ = ii.judge({"cloudflare": A, "icanhazip": A}, {"ip": A, "since": NOW}, NOW, router=A)
    assert state == 0 and text.endswith("router router-prod-1b WAN agrees")


def test_router_with_another_public_ip_warns():
    state, text, _, _ = ii.judge({"cloudflare": A, "icanhazip": A}, {"ip": A, "since": NOW}, NOW, router=B)
    assert state == 1 and f"WAN says {B}, but the internet sees {A}" in text


def test_private_router_wan_is_double_nat_and_not_compared():
    for wan in ("192.168.20.101", "100.72.1.1"):
        state, text, _, _ = ii.judge({"cloudflare": A, "icanhazip": A}, {"ip": A, "since": NOW}, NOW, router=wan)
        assert state == 0 and "double NAT" in text


def test_router_unavailable_is_only_a_note():
    state, text, _, _ = ii.judge({"cloudflare": A, "icanhazip": A}, {"ip": A, "since": NOW}, NOW, router=None)
    assert state == 0 and "not available from CheckMK" in text


def test_router_source_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(ii, "ROUTER_HOST", "")
    assert ii.router_wan() is None
    state, text, _, _ = ii.judge({"cloudflare": A, "icanhazip": A}, {"ip": A, "since": NOW}, NOW, router=B)
    assert state == 0 and "router" not in text


def test_router_wan_parses_the_unifi_device_line(monkeypatch):
    class R:
        stdout = "State: connected, Type: udm, Version: 6.0.21.1, IP: 203.0.113.7, Satisfaction: 0%\n"
    monkeypatch.setattr(ii.subprocess, "run", lambda *a, **k: R())
    assert ii.router_wan("router-prod-1b") == A
