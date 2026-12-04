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
    assert cd.round_once(cf, {"cloudflare": PUB, "icanhazip": PUB}) == f"changed {PUB2} -> {PUB}"
    assert fake.patched == PUB
    same = _Fake(PUB)
    cf = cd.Cloudflare("t", "example.com", "r.example.com", opener=same)
    assert cd.round_once(cf, {"cloudflare": PUB, "icanhazip": PUB}) == f"r.example.com already {PUB}"
    assert same.patched is None


def test_round_refuses_bad_ip_without_touching_cloudflare(monkeypatch):
    monkeypatch.setattr(cd, "log", lambda *a, **k: None)
    fake = _Fake(PUB)
    cf = cd.Cloudflare("t", "example.com", "r.example.com", opener=fake)
    assert "not a public home IP" in cd.round_once(cf, {"cloudflare": "1.1.1.1", "icanhazip": "1.1.1.1"})
    assert "disagree" in cd.round_once(cf, {"cloudflare": PUB, "icanhazip": "1.0.1.1"})   # the 2026-12-03 value
    assert fake.patched is None


def test_missing_record_is_an_error_not_a_create(monkeypatch):
    monkeypatch.setattr(cd, "log", lambda *a, **k: None)
    cf = cd.Cloudflare("t", "example.com", "r.example.com", opener=_Fake(None))
    try:
        cd.round_once(cf, {"cloudflare": PUB, "icanhazip": PUB})
        raise AssertionError("expected LookupError")
    except LookupError as e:
        assert "never creates" in str(e)
