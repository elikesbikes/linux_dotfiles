import importlib.machinery
import importlib.util
from pathlib import Path

_l = importlib.machinery.SourceFileLoader("kipp_xcode", str(Path(__file__).with_name("kipp_xcode")))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader("kipp_xcode", _l))
_l.exec_module(k)
OK = {"version": "27.3", "setup": "ok", "sims": "ok", "metal": "ok"}


def test_all_ok():
    assert k.judge(OK, 5, 100) == (0, "Xcode 27.3: setup, simulators and Metal OK", None)


def test_problem_has_an_hour_then_crit():
    d = dict(OK, metal="bad")
    state, text, since = k.judge(d, None, 1000)
    assert (state, since) == (0, 1000) and "Metal toolchain missing" in text
    assert k.judge(d, since, 1000 + k.GRACE)[0] == 2


def test_no_answer_is_unknown_and_keeps_the_clock():
    assert k.judge(None, 7, 100)[0::2] == (3, 7)
