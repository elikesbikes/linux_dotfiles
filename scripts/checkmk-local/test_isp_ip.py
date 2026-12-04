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
    monkeypatch.setattr(ii, "ND_FILE", str(tmp_path / "nokey"))
    monkeypatch.setattr(ii, "dns_a", lambda name: ([A], None))
    ii.main()
    out = capsys.readouterr().out.splitlines()
    assert out[:2] == ["<<<<isp-home>>>>", "<<<local:sep(0)>>>"] and out[2].startswith(f'0 "Public IP" - {A}')
    assert out[3].startswith('3 "NextDNS linked IP" - no NextDNS API key in RAM')
    assert out[4] == f'0 "Cloudflare router.elikesbikes.com" - router.elikesbikes.com -> {A}, the home IP'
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


def _fetch(ip, error=None, calls=None):
    def f(key, profile):
        if calls is not None:
            calls.append(profile)
        return ip, error
    return f


def test_nextdns_linked_to_home_is_ok():
    state, text, cache = ii.judge_nextdns(A, ("k", "Home"), None, NOW, _fetch(A))
    assert state == 0 and f"linked to {A}, the home IP" in text and cache["ip"] == A


def test_nextdns_linked_elsewhere_is_crit():
    state, text, _ = ii.judge_nextdns(A, ("k", "Home"), None, NOW, _fetch(B))
    assert state == 2 and f"linked to {B}, but home is {A}" in text


def test_nextdns_without_linked_ip_is_crit():
    state, text, _ = ii.judge_nextdns(A, ("k", "Home"), None, NOW, _fetch(None))
    assert state == 2 and "no linked IP" in text


def test_nextdns_api_is_asked_at_most_every_ten_minutes():
    calls = []
    _, _, cache = ii.judge_nextdns(A, ("k", "Home"), None, NOW, _fetch(A, calls=calls))
    ii.judge_nextdns(A, ("k", "Home"), cache, NOW + 60, _fetch(A, calls=calls))
    assert calls == ["Home"]
    ii.judge_nextdns(A, ("k", "Home"), cache, NOW + 601, _fetch(A, calls=calls))
    assert calls == ["Home", "Home"]


def test_nextdns_errors_and_missing_setup_are_unknown():
    assert ii.judge_nextdns(A, (None, None), None, NOW)[0] == 3
    state, text, _ = ii.judge_nextdns(A, ("k", None), None, NOW)
    assert state == 3 and "profile" in text
    state, text, _ = ii.judge_nextdns(A, ("k", "Home"), None, NOW, _fetch(None, "API key refused (HTTP 403)"))
    assert state == 3 and "refused" in text


def test_read_nd_reads_key_and_profile(tmp_path):
    f = tmp_path / "key"
    f.write_text("abc\nHome")
    assert ii.read_nd(str(f)) == ("abc", "Home")
    f.write_text("abc\n")
    assert ii.read_nd(str(f)) == ("abc", None)
    assert ii.read_nd(str(tmp_path / "missing")) == (None, None)


def test_cloudflare_record_matching_home_is_ok():
    state, text, since = ii.judge_record("r.example", A, ([A], None), None, NOW)
    assert state == 0 and since is None


def test_cloudflare_mismatch_warns_then_goes_crit_after_grace():
    state, text, since = ii.judge_record("r.example", A, ([B], None), None, NOW)
    assert state == 1 and since == NOW and f"-> {B}, but home is {A}" in text
    state, text, since2 = ii.judge_record("r.example", A, ([B], None), since, NOW + 901)
    assert state == 2 and since2 == NOW and "it is not being updated (check ddclient on hailmary" in text


def test_cloudflare_mismatch_clears_when_fixed():
    state, _, since = ii.judge_record("r.example", A, ([A], None), NOW - 2000, NOW)
    assert state == 0 and since is None


def test_cloudflare_dns_error_or_no_record():
    assert ii.judge_record("r.example", A, ([], "DNS status 3"), None, NOW)[0] == 3
    state, text, _ = ii.judge_record("r.example", A, ([], None), None, NOW)
    assert state == 1 and "no A record" in text


def test_main_keeps_the_mismatch_time_between_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ii, "STATE", str(tmp_path / "s.json"))
    monkeypatch.setattr(ii, "lookup", lambda: {"cloudflare": A, "icanhazip": A})
    monkeypatch.setattr(ii, "router_wan", lambda: A)
    monkeypatch.setattr(ii, "ND_FILE", str(tmp_path / "nokey"))
    monkeypatch.setattr(ii, "dns_a", lambda name: ([B], None))
    ii.main()
    first = json.loads((tmp_path / "s.json").read_text())["cloudflare"]["router.elikesbikes.com"]
    ii.main()
    assert json.loads((tmp_path / "s.json").read_text())["cloudflare"]["router.elikesbikes.com"] == first
    assert json.loads((tmp_path / "s.json").read_text())["ip"] == A
    capsys.readouterr()


def test_each_nextdns_profile_gets_its_own_service(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ii, "STATE", str(tmp_path / "s.json"))
    monkeypatch.setattr(ii, "lookup", lambda: {"cloudflare": A, "icanhazip": A})
    monkeypatch.setattr(ii, "router_wan", lambda: A)
    monkeypatch.setattr(ii, "dns_a", lambda name: ([A], None))
    key = tmp_path / "key"
    key.write_text("k\nHome, Home-KIDS")
    monkeypatch.setattr(ii, "ND_FILE", str(key))
    monkeypatch.setattr(ii, "nextdns_linked", lambda k, p: ((A if p == "Home" else B), None))
    monkeypatch.setattr(ii.judge_nextdns, "__defaults__", (ii.nextdns_linked,))
    ii.main()
    out = capsys.readouterr().out
    assert f'0 "NextDNS linked IP Home" - profile Home is linked to {A}, the home IP' in out
    assert f'2 "NextDNS linked IP Home-KIDS" - profile Home-KIDS is linked to {B}' in out
    saved = json.loads((tmp_path / "s.json").read_text())["nextdns"]
    assert set(saved) == {"Home", "Home-KIDS"}


def test_mom_site_without_nextdns_gives_public_ip_and_her_record(tmp_path, monkeypatch, capsys):
    site = ii.SITES["nursfly-srv"]
    for k, v in (("CMK_HOST", site["cmk_host"]), ("ROUTER_HOST", site["router_host"]), ("NEXTDNS", False),
                 ("CF_RECORDS", site["cf_records"]), ("CHANGE_HINT", site["change_hint"])):
        monkeypatch.setattr(ii, k, v)
    monkeypatch.setattr(ii, "STATE", str(tmp_path / "s.json"))
    monkeypatch.setattr(ii, "lookup", lambda: {"cloudflare": A, "icanhazip": A})
    monkeypatch.setattr(ii, "router_wan", lambda: None)
    monkeypatch.setattr(ii, "dns_a", lambda name: ([A], None))
    monkeypatch.setattr(ii, "LINE_IP", f"{site['line']} IP")
    ii.main()
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "<<<<isp-mom>>>>" and out[2] == f'0 "Public IP" - {A} (first seen ' + out[2].split("(first seen ")[1]
    assert out[3] == f'0 "Cloudflare router2.home.elikesbikes.com" - router2.home.elikesbikes.com -> {A}, mom\'s line IP'
    assert out[4:] == ["<<<<>>>>", "<<<local:sep(0)>>>"]
    state, text, _, _ = ii.judge({"cloudflare": B, "icanhazip": B}, {"ip": A, "since": NOW}, NOW)
    assert state == 1 and "mom's house" in text


def test_unlisted_host_stays_isp_home():
    assert ii.SITES.get("hailmary") is None and ii.CMK_HOST == "isp-home" or ii.HOSTNAME in ii.SITES


def test_mom_site_nextdns_uses_its_own_field_and_wording(monkeypatch):
    site = ii.SITES["nursfly-srv"]
    monkeypatch.setattr(ii, "ND_FIELD", site["nd_field"])
    monkeypatch.setattr(ii, "LINE", site["line"])
    monkeypatch.setattr(ii, "LINE_IP", f"{site['line']} IP")
    state, text, _ = ii.judge_nextdns(A, ("k", None), None, NOW)
    assert state == 3 and "'profile-mom'" in text
    state, text, _ = ii.judge_nextdns(A, ("k", "Mom"), None, NOW, _fetch(A))
    assert state == 0 and text == f"profile Mom is linked to {A}, mom's line IP"
    state, text, _ = ii.judge_nextdns(A, ("k", "Mom"), None, NOW, _fetch(B))
    assert state == 2 and f"but mom's line is {A}" in text


def test_mom_site_record_names_its_own_updater(monkeypatch):
    site = ii.SITES["nursfly-srv"]
    assert site["cf_records"] == ("router2.home.elikesbikes.com",)
    monkeypatch.setattr(ii, "LINE", site["line"])
    monkeypatch.setattr(ii, "LINE_IP", f"{site['line']} IP")
    monkeypatch.setattr(ii, "UPDATER", site["updater"])
    assert ii.judge_record("r", A, ([A], None), None, NOW)[1] == f"r -> {A}, mom's line IP"
    state, text, since = ii.judge_record("r", A, ([B], None), None, NOW)
    assert state == 1 and "cf-ddns on nursfly-srv should fix it" in text
    state, text, _ = ii.judge_record("r", A, ([B], None), since, NOW + 901)
    assert state == 2 and "check cf-ddns on nursfly-srv (user service cf-ddns)" in text
