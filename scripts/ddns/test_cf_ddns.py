"""Tests for cf-ddns (pytest only; no network). Addresses are from the documentation ranges, except where a real
non-home address is the point of the test."""
import importlib.machinery
import importlib.util
import io
import json
from pathlib import Path

HERE = Path(__file__).parent
_loader = importlib.machinery.SourceFileLoader("cf_ddns", str(HERE / "cf-ddns"))
cd = importlib.util.module_from_spec(importlib.util.spec_from_loader("cf_ddns", _loader))
_loader.exec_module(cd)

PUB, PUB2 = "8.8.4.4", "9.9.9.9"     # global addresses (documentation ranges are not "global" in Python)


def test_parse_both_sources():
    assert cd.parse("cloudflare", f"fl=1\nip={PUB}\nts=1\n") == PUB
    assert cd.parse("icanhazip", f"{PUB}\n") == PUB
    assert cd.parse("icanhazip", "<html>") is None


def test_agreeing_public_ip_is_used():
    assert cd.decide({"cloudflare": PUB, "icanhazip": PUB}) == (PUB, "ok")


def test_disagreement_or_missing_answer_writes_nothing():
    assert cd.decide({"cloudflare": PUB, "icanhazip": PUB2})[0] is None
    assert cd.decide({"cloudflare": PUB, "icanhazip": None})[0] is None


def test_cloudflare_and_private_addresses_are_refused():
    for bad in ("1.1.1.1", "1.0.0.1", "192.168.5.196", "100.69.120.57", "127.0.0.1"):
        ip, reason = cd.decide({"cloudflare": bad, "icanhazip": bad})
        assert ip is None and "not a public home IP" in reason


class _Fake:
    """Stands in for urlopen: answers the Cloudflare API from a dict, records the PATCH."""
    def __init__(self, content):
        self.content, self.patched = content, None

    def __call__(self, req, timeout):
        url, method = req.full_url, req.get_method()
        if "/zones?name=" in url:
            body = [{"id": "z1"}]
        elif method == "GET":
            body = [{"id": "r1", "content": self.content}] if self.content else []
        else:
            self.patched = json.loads(req.data)["content"]
            body = {"content": self.patched}
        resp = io.BytesIO(json.dumps({"result": body}).encode())
        resp.__enter__ = lambda *a: resp
        resp.__exit__ = lambda *a: None
        return _Ctx(resp)


class _Ctx:
    def __init__(self, r):
        self.r = r

    def __enter__(self):
        return self.r

    def __exit__(self, *a):
        self.r.close()


def test_round_changes_only_when_different(monkeypatch):
    monkeypatch.setattr(cd, "log", lambda *a, **k: None)
    fake = _Fake(PUB2)
    cf = cd.Cloudflare("t", "example.com", "r.example.com", opener=fake)
    assert cd.round_once(cf, cd.decide({"cloudflare": PUB, "icanhazip": PUB})) == f"changed {PUB2} -> {PUB}"
    assert fake.patched == PUB
    same = _Fake(PUB)
    cf = cd.Cloudflare("t", "example.com", "r.example.com", opener=same)
    assert cd.round_once(cf, cd.decide({"cloudflare": PUB, "icanhazip": PUB})) == f"r.example.com already {PUB}"
    assert same.patched is None


def test_round_refuses_bad_ip_without_touching_cloudflare(monkeypatch):
    monkeypatch.setattr(cd, "log", lambda *a, **k: None)
    fake = _Fake(PUB)
    cf = cd.Cloudflare("t", "example.com", "r.example.com", opener=fake)
    assert "not a public home IP" in cd.round_once(cf, cd.decide({"cloudflare": "1.1.1.1", "icanhazip": "1.1.1.1"}))
    assert "disagree" in cd.round_once(cf, cd.decide({"cloudflare": PUB, "icanhazip": "1.0.1.1"}))   # the 2026-12-03 value
    assert fake.patched is None


def test_missing_record_is_an_error_not_a_create(monkeypatch):
    monkeypatch.setattr(cd, "log", lambda *a, **k: None)
    cf = cd.Cloudflare("t", "example.com", "r.example.com", opener=_Fake(None))
    try:
        cd.round_once(cf, cd.decide({"cloudflare": PUB, "icanhazip": PUB}))
        raise AssertionError("expected LookupError")
    except LookupError as e:
        assert "never creates" in str(e)


class _Out:
    def __init__(self, stdout, returncode=0):
        self.stdout, self.returncode = stdout, returncode


def test_tailscale_ip_accepts_only_one_tailnet_address():
    assert cd.tailscale_ip(lambda *a, **k: _Out("100.64.0.7\n")) == ("100.64.0.7", "ok")
    for bad in (_Out(""), _Out("100.64.0.7\n", 1), _Out("192.168.5.1\n"), _Out(PUB), _Out("junk"),
                _Out("100.64.0.7\n100.64.0.8\n")):
        ip, reason = cd.tailscale_ip(lambda *a, **k: bad)
        assert ip is None and "not updating" in reason


def test_tailscale_missing_or_hanging_writes_nothing():
    for exc in (FileNotFoundError("tailscale"), cd.subprocess.TimeoutExpired("tailscale", 10)):
        def run(*a, _e=exc, **k):
            raise _e
        assert cd.tailscale_ip(run)[0] is None


def test_each_record_gets_its_own_kind_and_one_failure_does_not_stop_the_rest(monkeypatch):
    monkeypatch.setattr(cd, "log", lambda *a, **k: None)
    monkeypatch.setattr(cd, "lookup", lambda: {"cloudflare": PUB, "icanhazip": PUB})
    monkeypatch.setattr(cd, "tailscale_ip", lambda: ("100.64.0.7", "ok"))

    def down(req, timeout):
        raise TimeoutError("read timed out")
    pub, ts = _Fake(PUB2), _Fake("100.64.0.9")
    records = [(cd.Cloudflare("t", "example.com", "down.example.com", opener=down), "public"),
               (cd.Cloudflare("t", "example.com", "p.example.com", opener=pub), "public"),
               (cd.Cloudflare("t", "example.com", "t.example.com", opener=ts), "tailscale")]
    last = {}
    cd.update_all(records, last)
    assert last["down.example.com"].startswith("error")
    assert (pub.patched, ts.patched) == (PUB, "100.64.0.7")


def test_public_problem_does_not_stop_the_tailscale_record(monkeypatch):
    monkeypatch.setattr(cd, "log", lambda *a, **k: None)
    monkeypatch.setattr(cd, "lookup", lambda: {"cloudflare": None, "icanhazip": None})
    monkeypatch.setattr(cd, "tailscale_ip", lambda: ("100.64.0.7", "ok"))
    pub, ts = _Fake(PUB2), _Fake("100.64.0.9")
    cd.update_all([(cd.Cloudflare("t", "example.com", "p.example.com", opener=pub), "public"),
                   (cd.Cloudflare("t", "example.com", "t.example.com", opener=ts), "tailscale")], {})
    assert (pub.patched, ts.patched) == (None, "100.64.0.7")


def test_records_table_is_well_formed():
    for zone, wanted in cd.RECORDS.values():
        assert wanted and all(name.endswith("." + zone) and kind in ("public", "tailscale") for name, kind in wanted)
