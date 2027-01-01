#!/usr/bin/env python3
"""ups-guard v1.0.0: shut this host down cleanly before the UPS battery is empty.

Reads the UPS from a NUT server every POLL seconds with anonymous read-only queries, so no password is stored (the
reason this is not nut-client, which needs one in /etc/nut/upsmon.conf). On battery, and runtime below LIMIT seconds or
the UPS says "low battery", three readings in a row: `systemctl poweroff` (Proxmox stops its guests first).
If the NUT server stops answering while on battery, it shuts down after LOST seconds. Never acts on line power.

  ups_guard.py --server HOST[:PORT] --ups NAME [--limit 480] [--dry-run]
"""
import argparse
import socket
import subprocess
import time

POLL, LOST, NEED = 10, 300, 3


def read(host, port, ups, timeout=5):
    """(status flags, runtime in seconds or None); raises OSError/ValueError when the answer is unusable."""
    with socket.create_connection((host, port), timeout) as s:
        f = s.makefile("rw", encoding="ascii", errors="replace", newline="\n")

        def get(var):
            f.write(f"GET VAR {ups} {var}\n")
            f.flush()
            line = f.readline().strip()
            head = f"VAR {ups} {var} "
            if not line.startswith(head):
                raise ValueError(line or "connection closed")
            return line[len(head):].strip('"')

        flags = set(get("ups.status").split())
        try:
            runtime = float(get("battery.runtime"))
        except ValueError:
            runtime = None
    if not flags & {"OL", "OB"}:
        raise ValueError(f"status {' '.join(sorted(flags)) or 'empty'}")
    return flags, runtime


class Guard:
    def __init__(self, limit):
        self.limit, self.on_battery, self.low, self.lost_since = limit, False, 0, None

    def step(self, reading, now):
        """reading = (flags, runtime) or None. Returns the reason to shut down, or None."""
        if reading is None:
            self.lost_since = self.lost_since if self.lost_since is not None else now
            if self.on_battery and now - self.lost_since >= LOST:
                return f"on battery and no answer from the UPS server for {int(now - self.lost_since)} s"
            return None
        self.lost_since = None
        flags, runtime = reading
        self.on_battery = "OB" in flags
        if self.on_battery and ("LB" in flags or (runtime is not None and runtime < self.limit)):
            self.low += 1
        else:
            self.low = 0
        if self.low >= NEED:
            return f"on battery, {'?' if runtime is None else int(runtime)} s left"
        return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--server", required=True)
    p.add_argument("--ups", required=True)
    p.add_argument("--limit", type=int, default=480)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    host, _, port = a.server.partition(":")
    g, last = Guard(a.limit), None
    while True:
        try:
            r, err = read(host, int(port or 3493), a.ups), ""
        except (OSError, ValueError) as e:
            r, err = None, str(e)
        state = "no answer" if r is None else "on battery" if "OB" in r[0] else "line power"
        if state != last:
            print(f"{state}: {err if r is None else ' '.join(sorted(r[0])) + f', runtime {r[1]} s'}", flush=True)
            last = state
        why = g.step(r, time.monotonic())
        if why:
            print(f"SHUTTING DOWN: {why}{' (dry run, nothing done)' if a.dry_run else ''}", flush=True)
            if a.dry_run:
                return
            subprocess.run(["systemctl", "poweroff"], check=False)
            time.sleep(600)
        time.sleep(POLL)


if __name__ == "__main__":
    main()
