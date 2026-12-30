"""Tests for docker_containers (pytest only; docker is never called)."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path

_l = importlib.machinery.SourceFileLoader("docker_containers", str(Path(__file__).parent / "docker_containers"))
dc = importlib.util.module_from_spec(importlib.util.spec_from_loader("docker_containers", _l))
_l.exec_module(dc)

GIB = 2**30
NOW = 1_800_000_000


def box(status="running", health=None, limit=0, count=0, cid="a", created="2026-01-01T00:00:00.123456789Z"):
    st = {"Status": status, "StartedAt": "2026-12-30T10:00:00.1Z"}
    if health:
        st["Health"] = {"Status": health}
    return {"Id": cid, "State": st, "HostConfig": {"Memory": limit}, "RestartCount": count, "Created": created}


def judge(info, stat=(GIB, 50.0), restarts=0):
    return dc.judge(info, stat, restarts, 64 * GIB, 10)


def test_conf_names_comments_and_ignores():
    assert dc.read_conf("# x\nweb  # the site\n\n!runner-*\nweb\ndb\n") == (["web", "db"], ["runner-*"])


def test_sizes():
    assert dc.size("5.708GiB") == 5.708 * GIB and dc.size("33.17MiB") == 33.17 * 2**20 and dc.size("0B") == 0
    assert dc.size("--") is None


def test_stats_skips_what_it_cannot_read():
    good = json.dumps({"Name": "web", "MemUsage": "1GiB / 57GiB", "CPUPerc": "43.73%"})
    bad = json.dumps({"Name": "gone", "MemUsage": "-- / --", "CPUPerc": "--"})
    assert dc.parse_stats(f"{good}\n{bad}\nnot json\n") == {"web": (GIB, 43.73)}
    assert dc.parse_stats(None) == {}


def test_running_is_ok_with_metrics():
    state, metrics, text = judge(box(health="healthy"))
    assert state == 0 and "health healthy" in text and "CPU 5.0% of the host" in text
    assert metrics == f"mem_used={GIB};{16 * GIB};{int(25.6 * GIB)};0;{64 * GIB}|util=5.00"


def test_missing_stopped_restarting_unhealthy_are_crit_and_starting_is_warn():
    assert judge(None)[0] == 2
    for status in ("exited", "restarting", "paused", "dead"):
        assert judge(box(status))[0] == 2
    assert judge(box(health="unhealthy"))[0] == 2
    assert judge(box(health="starting"))[0] == 1


def test_memory_levels_use_the_limit_when_there_is_one():
    assert [judge(box(), (g * GIB, 0))[0] for g in (15, 17, 26)] == [0, 1, 2]
    assert [judge(box(limit=GIB), (p * GIB, 0))[0] for p in (.8, .9, .96)] == [0, 1, 2]


def test_no_stats_keeps_the_state():
    state, metrics, text = judge(box(), None)
    assert (state, metrics) == (0, "-") and "not available" in text


def test_a_good_memory_value_never_hides_a_worse_state():
    assert judge(box(health="unhealthy"), (1, 0))[0] == 2


def test_restart_loop_counts_only_the_last_hour():
    saved = {}
    for t, count in ((0, 5), (60, 6), (120, 7), (180, 8)):
        n, saved = dc.recent_restarts(box(count=count), saved, NOW + t)
    assert n == 3 and judge(box(count=8), restarts=n)[0] == 1
    n, saved = dc.recent_restarts(box(count=8), saved, NOW + 180 + dc.LOOP_WINDOW + 1)
    assert n == 0


def test_first_run_and_recreated_container_start_from_zero():
    n, saved = dc.recent_restarts(box(count=9), {}, NOW)
    assert n == 0
    assert dc.recent_restarts(box(count=2, cid="b"), saved, NOW + 60)[0] == 0


def test_unlisted_ignores_young_stopped_listed_and_ignored():
    young = "2027-01-15T07:50:00Z"          # 10 minutes before NOW
    assert abs(dc.epoch("2027-01-15T08:00:00.5Z") - NOW) < 1
    infos = {"web": box(), "new": box(), "job": box(created=young), "old": box("exited"), "runner-1": box()}
    assert dc.unlisted(infos, ["web"], ["runner-*"], NOW) == ["new"]


def _run(monkeypatch, capsys, tmp_path, answers):
    conf = tmp_path / "c"
    conf.write_text("web\ndb\n")
    monkeypatch.setattr(dc, "CONF", str(conf))
    monkeypatch.setattr(dc, "STATE", str(tmp_path / "s"))
    monkeypatch.setattr(dc, "docker", lambda *a: answers.get(a[0]))
    dc.main()
    return capsys.readouterr().out.splitlines()


def test_whole_run(monkeypatch, capsys, tmp_path):
    infos = [dict(box(), Name="/web"), dict(box(), Name="/extra")]
    out = _run(monkeypatch, capsys, tmp_path, {"ps": "a\nb\n", "inspect": json.dumps(infos), "stats": ""})
    assert [l.split('"')[0] + l.split('"')[1] for l in out] == [
        "0 Docker daemon", "0 Docker container web", "2 Docker container db", "1 Docker unlisted containers"]
    assert "extra" in out[-1] and json.loads((tmp_path / "s").read_text())["web"]


def test_docker_down_reports_only_the_daemon(monkeypatch, capsys, tmp_path):
    assert _run(monkeypatch, capsys, tmp_path, {}) == ['2 "Docker daemon" - not responding']
