"""Tests for openldap_replica's parsers (no Docker needed): python3 -m pytest test_openldap_replica.py"""
import importlib.machinery
import importlib.util
import os

_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "openldap_replica")
_spec = importlib.util.spec_from_loader("openldap_replica", importlib.machinery.SourceFileLoader("openldap_replica", _p))
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

TCP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000:0185 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1001        0 1 1
   1: 020012AC:B1F2 6F807B64:027C 01 00000000:00000000 00:00000000 00000000  1001        0 2 1
   2: 020012AC:B1F4 6F807B64:027C 06 00000000:00000000 00:00000000 00000000  1001        0 3 1
"""


def test_established_counts_only_state_01_to_port():
    assert m.established_to_port(TCP, 636) == 1
    assert m.established_to_port(TCP, 389) == 0
    assert m.established_to_port("", 636) == 0


def test_parse_slapcat_counts_and_suffix_csn():
    text = ("dn: dc=home,dc=elikesbikes,dc=com\ncontextCSN: 20261206033217.905677Z#000000#000#000000\n\n"
            "dn: ou=people,dc=home,dc=elikesbikes,dc=com\nentryCSN: 20991231000000.000000Z#000000#000#000000\n")
    n, csn = m.parse_slapcat(text)
    assert n == 2
    assert csn.startswith("20261206033217")
