# ups-guard

Shuts a host down cleanly before its UPS battery is empty. First use: proxmox-prod-6s, the NVR host (adastra#163).

It reads a NUT server every 10 seconds with anonymous read-only queries, so **no password is stored on the host**;
that is why it is not `nut-client`.

| Situation | Action |
|---|---|
| on line power | nothing, whatever the battery says |
| on battery, runtime below the limit (default 480 s) or "low battery", 3 readings in a row | `systemctl poweroff`; Proxmox stops its guests first |
| on battery, then no answer from the NUT server for 5 minutes | the same |
| no answer while on line power | nothing |

Why 480 s: a guest gets up to 180 s to stop, and the UPS's runtime is an estimate.

**Install or update** on the host (as root):

```bash
install -D -m 755 ups_guard.py /usr/local/lib/ups-guard/ups_guard.py
install -m 644 ups-guard.service /etc/systemd/system/
echo 'UPS_GUARD_ARGS=--server <nut server> --ups <ups name>' > /etc/default/ups-guard
systemctl daemon-reload && systemctl enable ups-guard && systemctl restart ups-guard
```

**Look:** `journalctl -u ups-guard`. **Try without risk:** `python3 ups_guard.py --server ... --ups ... --dry-run`.
**Remove:** `systemctl disable --now ups-guard`, then delete the three files.

**After the power returns** the host stays off if the UPS never lost its output: switch it on by hand or with
Wake-on-LAN.

**Tested** 2027-01-01: 8 tests; a dry run on proxmox-prod-6s against a fake UPS going on battery. **Not tested:** a
real power cut.
