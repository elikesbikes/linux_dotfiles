import importlib.util
import socketserver
import threading
from pathlib import Path

import pytest

_s = importlib.util.spec_from_file_location("ups_guard", Path(__file__).with_name("ups_guard.py"))
u = importlib.util.module_from_spec(_s)
_s.loader.exec_module(u)
OB, OL = ({"OB", "DISCHRG"}, 1500.0), ({"OL"}, 1500.0)


def feed(g, *readings):
    return [g.step(r, i * u.POLL) for i, r in enumerate(readings)]


def test_line_power_never_shuts_down():
    assert not any(feed(u.Guard(480), *[({"OL", "LB", "CHRG"}, 10.0)] * 20))


def test_long_battery_time_waits():
    assert not any(feed(u.Guard(480), *[OB] * 20))


@pytest.mark.parametrize("low", [({"OB"}, 479.0), ({"OB", "LB"}, 900.0), ({"OB", "LB"}, None)])
def test_low_battery_three_times(low):
    r = feed(u.Guard(480), OB, low, low, low)
    assert r[:3] == [None] * 3 and r[3]


def test_power_back_resets():
    low = ({"OB"}, 100.0)
    assert not any(feed(u.Guard(480), low, low, OL, low, low))


def test_lost_server():
    assert not any(feed(u.Guard(480), OL, *[None] * 60))
    r = feed(u.Guard(480), OB, *[None] * 31)
    assert not any(r[:-1]) and r[-1]


@pytest.fixture
def server():
    class H(socketserver.StreamRequestHandler):
        def handle(self):
            for line in self.rfile:
                v = line.decode().split()[-1]
                a = self.server.answers.get(v)
                self.wfile.write((f'VAR myups {v} "{a}"\n' if a is not None else "ERR VAR-NOT-SUPPORTED\n").encode())
    s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def test_read(server):
    server.answers = {"ups.status": "OB LB", "battery.runtime": "290"}
    assert u.read("127.0.0.1", server.server_address[1], "myups") == ({"OB", "LB"}, 290.0)
    server.answers = {"ups.status": "OL"}
    assert u.read("127.0.0.1", server.server_address[1], "myups") == ({"OL"}, None)
    server.answers = {}
    with pytest.raises(ValueError):
        u.read("127.0.0.1", server.server_address[1], "myups")
