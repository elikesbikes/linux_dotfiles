"""Tests for tailscale_peers (CheckMK "Tailscale" service). Run: python -m pytest -q scripts/checkmk-local/test_tailscale_peers.py"""
import datetime
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_loader = importlib.machinery.SourceFileLoader("tailscale_peers", str(HERE / "tailscale_peers"))
tp = importlib.util.module_from_spec(importlib.util.spec_from_loader("tailscale_peers", _loader))
_loader.exec_module(tp)

NOW = datetime.datetime(2026, 11, 28, 18, 0, tzinfo=datetime.timezone.utc)
HOSTS = [("hailmary", "hailmary", "100.64.0.1"), ("router-prod-1b", "router-prod-1b", "100.64.0.9"), ("homenas", "homenas", "100.64.0.9")]


def _peer(name, online=True, expiry=None, expired=False, last_seen="0001-01-01T00:00:00Z"):
    p = {"HostName": name, "Online": online, "TailscaleIPs": ["100.64.0.9"], "LastSeen": last_seen}
    if expiry:
        p["KeyExpiry"] = expiry
    if expired:
        p["Expired"] = True
    return p


def _status(*peers, backend="Running", health=None, self_expiry="2027-01-14T14:42:56Z"):
    return {"BackendState": backend, "Health": health or [],
            "Self": {"HostName": "hailmary", "TailscaleIPs": ["100.64.0.1"], "KeyExpiry": self_expiry},
            "Peer": {str(i): p for i, p in enumerate(peers)}}


def _lines(hosts, status, error=None):
    """-> {checkmk host: (state, text)} from the agent output."""
    out, host = {}, "hailmary"
    for line in tp.report(hosts, status, error, NOW, me="hailmary").splitlines():
        if line.startswith("<<<<"):
            host = line.strip("<>") or "hailmary"
        elif line[0].isdigit():
            state, rest = line.split(" ", 1)
            assert rest.startswith('"Tailscale" - ')
            out[host] = (int(state), rest.split(" - ", 1)[1])
    return out


def test_everything_up_is_ok_and_each_host_gets_its_own_service():
    r = _lines(HOSTS, _status(_peer("router-prod-1b"), _peer("homenas")))
    assert {h: s for h, (s, _) in r.items()} == {"hailmary": 0, "router-prod-1b": 0, "homenas": 0}
    assert "logged in and running" in r["hailmary"][1] and "key expiry disabled" in r["router-prod-1b"][1]


def test_the_output_is_piggyback_for_the_others_and_a_local_check_for_this_host():
    text = tp.report(HOSTS, _status(_peer("router-prod-1b"), _peer("homenas")), None, NOW, me="hailmary")
    assert text.splitlines()[0] == "<<<local:sep(0)>>>"
    assert "<<<<router-prod-1b>>>>\n<<<local:sep(0)>>>\n0 " in text and text.count("<<<<>>>>") == 2
    assert "<<<<hailmary>>>>" not in text


def test_a_host_whose_tailscale_was_uninstalled_goes_critical_as_offline():
    """The router after the UniFi OS 6 upgrade (adastra#150): still a machine in the tailnet, but offline."""
    r = _lines(HOSTS, _status(_peer("router-prod-1b", online=False, last_seen="2026-11-15T08:22:00Z"), _peer("homenas")))
    assert r["router-prod-1b"][0] == 2 and "OFFLINE, last seen 13 d ago" in r["router-prod-1b"][1]
    assert r["homenas"][0] == 0


def test_a_host_removed_from_the_tailnet_goes_critical():
    r = _lines(HOSTS, _status(_peer("homenas")))
    assert r["router-prod-1b"][0] == 2 and "not in the tailnet" in r["router-prod-1b"][1]


def test_an_expired_key_is_critical_even_when_the_machine_looks_online():
    r = _lines(HOSTS, _status(_peer("router-prod-1b", expired=True), _peer("homenas", expiry="2026-11-20T00:00:00Z")))
    assert r["router-prod-1b"][0] == 2 and "EXPIRED" in r["router-prod-1b"][1]
    assert r["homenas"][0] == 2 and "EXPIRED" in r["homenas"][1]


def test_a_key_about_to_expire_warns_then_goes_critical():
    r = _lines(HOSTS, _status(_peer("router-prod-1b", expiry="2026-12-08T18:00:00Z"), _peer("homenas", expiry="2026-11-30T18:00:00Z")))
    assert r["router-prod-1b"] == (1, "online, 100.64.0.9, node key expires in 10 days (2026-12-08)")
    assert r["homenas"][0] == 2


def test_this_host_logged_out_is_critical_and_the_others_are_unknown_not_critical():
    r = _lines(HOSTS, _status(_peer("router-prod-1b"), _peer("homenas"), backend="NeedsLogin"))
    assert r["hailmary"][0] == 2 and "logged out" in r["hailmary"][1]
    assert r["router-prod-1b"][0] == 3 and r["homenas"][0] == 3


def test_tailscaled_not_answering_is_critical_here_and_unknown_elsewhere():
    r = _lines(HOSTS, None, error="failed to connect to local tailscaled")
    assert r["hailmary"][0] == 2 and "does not answer" in r["hailmary"][1]
    assert r["router-prod-1b"][0] == 3


def test_a_health_problem_on_this_host_warns():
    r = _lines(HOSTS, _status(_peer("router-prod-1b"), _peer("homenas"), health=["Tailscale can't reach the configured DNS servers"]))
    assert r["hailmary"][0] == 1 and "DNS" in r["hailmary"][1]


def test_a_different_tailscale_machine_name_can_be_mapped_and_names_ignore_case():
    r = _lines([("hailmary", "hailmary"), ("nursfly-nvr", "NURSFLY-nvr-1")], _status(_peer("nursfly-nvr-1")))
    assert r["nursfly-nvr"][0] == 0


def test_the_host_list_file_is_read_with_comments_and_mappings(tmp_path):
    f = tmp_path / "hosts.conf"
    f.write_text("# comment\nhailmary ip=100.1.1.1\n\nnursfly-nvr nursfly-nvr-1 ip=100.2.2.2  # mapped\nkipp\n")
    assert tp.load_hosts(f) == [("hailmary", "hailmary", "100.1.1.1"), ("nursfly-nvr", "nursfly-nvr-1", "100.2.2.2"),
                                ("kipp", "kipp", None)]
    real = tp.load_hosts(HERE / "tailscale-hosts.conf")
    assert [h for h, _, _ in real][:2] == ["hailmary", "router-prod-1b"]
    assert all(ip and ip.startswith("100.") for _, _, ip in real)   # every listed host has its IP recorded


def test_the_output_hands_the_local_section_back_to_this_host_after_the_last_piggyback_block():
    # In the agent's local folder a later script's lines follow this output: they must not land in no section.
    out = tp.report([("hailmary", "hailmary"), ("homenas", "homenas")], _status(_peer("homenas")), None, NOW, me="hailmary")
    lines = out.strip().split("\n")
    assert lines[-2:] == ["<<<<>>>>", "<<<local:sep(0)>>>"]


def test_spool_mode_writes_one_complete_file_and_leaves_no_temp_file(tmp_path):
    fixture = tmp_path / "status.json"
    fixture.write_text(json.dumps(_status(_peer("router-prod-1b"), _peer("homenas"))))
    spool = tmp_path / "spool"
    spool.mkdir()
    subprocess.run([sys.executable, str(HERE / "tailscale_peers"), "--spool"], check=True, timeout=30,
                   env={**os.environ, "TAILSCALE_STATUS_JSON": str(fixture), "MK_SPOOLDIR": str(spool)})
    assert [p.name for p in spool.iterdir()] == ["300_tailscale"]
    assert "<<<<router-prod-1b>>>>" in (spool / "300_tailscale").read_text()


def test_a_changed_tailscale_ip_warns_and_names_old_and_new():
    hosts = [("hailmary", "hailmary", "100.64.0.1"), ("router-prod-1b", "router-prod-1b", "100.99.0.5")]
    r = _lines(hosts, _status(_peer("router-prod-1b")))
    assert r["router-prod-1b"][0] == 1
    assert "Tailscale IP CHANGED: recorded 100.99.0.5, now 100.64.0.9" in r["router-prod-1b"][1]
    assert "update DNS records" in r["router-prod-1b"][1]


def test_an_offline_host_with_a_changed_ip_stays_critical_and_says_both():
    hosts = [("hailmary", "hailmary", "100.64.0.1"), ("homenas", "homenas", "100.99.0.5")]
    r = _lines(hosts, _status(_peer("homenas", online=False, last_seen="2026-11-28T17:00:00Z")))
    assert r["homenas"][0] == 2 and "OFFLINE" in r["homenas"][1] and "IP CHANGED" in r["homenas"][1]


def test_this_hosts_own_ip_change_warns():
    r = _lines([("hailmary", "hailmary", "100.99.0.1")], _status())
    assert r["hailmary"][0] == 1 and "recorded 100.99.0.1, now 100.64.0.1" in r["hailmary"][1]


def test_an_unrecorded_ip_is_ok_and_says_so():
    r = _lines([("hailmary", "hailmary", "100.64.0.1"), ("homenas", "homenas")], _status(_peer("homenas")))
    assert r["homenas"][0] == 0 and r["homenas"][1].endswith("IP not recorded in tailscale-hosts.conf")


def test_an_update_available_notice_is_not_a_fault():
    msg = ("An update from version 1.106.4 to 1.106.5 is available. Run `tailscale update` or "
           "`tailscale set --auto-update` to update now.")
    r = _lines(HOSTS, _status(_peer("router-prod-1b"), _peer("homenas"), health=[msg]))
    state, text = r["hailmary"]
    assert state == 0 and "update available" in text and "health:" not in text


def test_a_real_health_problem_still_warns_next_to_an_update_notice():
    r = _lines(HOSTS, _status(_peer("router-prod-1b"), _peer("homenas"),
                              health=["An update from version 1.106.4 to 1.106.5 is available. Run `tailscale update`.",
                                      "Tailscale can't reach the configured DNS servers"]))
    state, text = r["hailmary"]
    assert state == 1 and "DNS servers" in text and "update available" in text
