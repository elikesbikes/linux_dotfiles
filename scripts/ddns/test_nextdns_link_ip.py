"""Tests for nextdns-link-ip (pytest only; no network). Fake key, ids and tokens; addresses are global examples."""
import importlib.machinery
import importlib.util
import io
import json
import socket
import urllib.error
from pathlib import Path

HERE = Path(__file__).parent
_loader = importlib.machinery.SourceFileLoader("nextdns_link_ip", str(HERE / "nextdns-link-ip"))
nl = importlib.util.module_from_spec(importlib.util.spec_from_loader("nextdns_link_ip", _loader))
_loader.exec_module(nl)

PUB, OLD = "8.8.4.4", "9.9.9.9"
BOTH = {"cloudflare": PUB, "icanhazip": PUB}


class FakeAPI:
    """Fake NextDNS: profiles by name, linked IP per id; link-IP calls move the linked IP to `caller_ip`."""

    def __init__(self, linked, token="tok", caller_ip=PUB, fail=None):
        self.linked = dict(linked)          # id -> ip
        self.token, self.caller_ip, self.fail = token, caller_ip, fail
        self.calls = []

    def __call__(self, req, timeout=None):
        url = req.full_url
        self.calls.append(url)
        if self.fail:
            raise urllib.error.HTTPError(url, self.fail, "x", {}, io.BytesIO(b""))
        if url.endswith("/profiles"):
            body = {"data": [{"id": "abc123", "name": "Home"}, {"id": "def456", "name": "Kids"}]}
        elif "/profiles/" in url:
            pid = url.rsplit("/", 1)[1]
            body = {"data": {"setup": {"linkedIp": {"ip": self.linked[pid], "updateToken": self.token}}}}
        elif url.startswith(nl.LINK):
            pid = url.split("/")[-2]
            self.linked[pid] = self.caller_ip
            return io.BytesIO(self.caller_ip.encode())
        else:
            raise AssertionError(url)
        return io.BytesIO(json.dumps(body).encode())


def test_read_key(tmp_path):
    f = tmp_path / "key"
    f.write_text("k\nHome, Kids")
    assert nl.read_key(str(f)) == ("k", ["Home", "Kids"])
    f.write_text("k\n")
    assert nl.read_key(str(f)) == ("k", [])
    assert nl.read_key(str(tmp_path / "missing")) == (None, [])


def test_unchanged_ip_calls_no_link():
    api = FakeAPI({"abc123": PUB})
    assert nl.sync_profile(nl.NextDNS("k", api), "Home", PUB) == f"Home already linked to {PUB}"
    assert not any(c.startswith(nl.LINK) for c in api.calls)


def test_changed_ip_is_linked_and_verified():
    api = FakeAPI({"abc123": OLD})
    assert nl.sync_profile(nl.NextDNS("k", api), "Home", PUB) == f"changed Home: {OLD} -> {PUB}"
    assert f"{nl.LINK}/abc123/tok" in api.calls


def test_link_that_does_not_take_is_an_error():
    api = FakeAPI({"abc123": OLD}, caller_ip=OLD)       # NextDNS saw the call from another address
    try:
        nl.sync_profile(nl.NextDNS("k", api), "Home", PUB)
    except ValueError as e:
        assert "not 8.8.4.4" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_unknown_profile_and_missing_token():
    for api, name in ((FakeAPI({"abc123": OLD}), "Nope"), (FakeAPI({"abc123": OLD}, token=None), "Home")):
        try:
            nl.sync_profile(nl.NextDNS("k", api), name, PUB)
        except LookupError:
            pass
        else:
            raise AssertionError("expected LookupError")


def test_round_links_every_profile_and_then_waits_for_recheck():
    api = FakeAPI({"abc123": OLD, "def456": OLD})
    state = {}
    texts = nl.round_once(nl.NextDNS("k", api), ["Home", "Kids"], BOTH, state, 1000)
    assert texts == [f"changed Home: {OLD} -> {PUB}", f"changed Kids: {OLD} -> {PUB}"]
    n = len(api.calls)
    nl.round_once(nl.NextDNS("k", api), ["Home", "Kids"], BOTH, state, 1000 + nl.INTERVAL)
    assert len(api.calls) == n                            # same IP, inside RECHECK: no API call
    nl.round_once(nl.NextDNS("k", api), ["Home", "Kids"], BOTH, state, 1000 + nl.RECHECK)
    assert len(api.calls) > n                             # rechecked after RECHECK


def test_no_agreed_public_ip_changes_nothing():
    api = FakeAPI({"abc123": OLD})
    for found in ({"cloudflare": PUB, "icanhazip": OLD}, {"cloudflare": PUB, "icanhazip": None},
                  {"cloudflare": "192.168.1.9", "icanhazip": "192.168.1.9"}):
        nl.round_once(nl.NextDNS("k", api), ["Home"], found, {}, 0)
    assert api.calls == []


def test_api_error_is_reported_not_raised():
    api = FakeAPI({"abc123": OLD}, fail=403)
    assert nl.round_once(nl.NextDNS("k", api), ["Home"], BOTH, {}, 0) == ["error: Home: NextDNS HTTP 403"]


def test_ipv4_only_resolver():
    got = nl.ipv4_only("localhost", 80)
    assert got and all(fam == socket.AF_INET for fam, *_ in got)
