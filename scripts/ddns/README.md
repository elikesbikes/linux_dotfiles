---
revision: 1
updated: 2026-12-03 18:01
---

# ddns: cf-ddns, a Cloudflare record that follows the public IP

`cf-ddns` keeps one Cloudflare A record at the public IPv4 of the host's internet line. It runs as `ecloaiza` (user
service, not root); the Cloudflare token comes from Proton Pass and stays in the process environment only.

| Host | Record | Token (Proton Pass HOMELAB, field `password`) |
|---|---|---|
| nursfly-srv (mom's house, VM 102 on proxmox-prod-5s) | `router2.home.elikesbikes.com` | `cloudflare - nursfly-srv ddclient` (DNS Write + Zone Read on elikesbikes.com only) |

Home's `router.elikesbikes.com` is still kept by the system ddclient on hailmary (`use=web, web=ipify-ipv4`).

## Why not ddclient here

On 2026-12-03 ddclient 3.11.2 on nursfly-srv (config `usev4=webv4, webv4=https://ipv4.icanhazip.com/`) set the record
to **1.0.1.1** on its first run; it was stopped within about 2 minutes and the record put back. Where that value came
from is not known (a one-pass `-query` run showed ddclient's built-in services all seeing the right IP). cf-ddns
writes only when two independent services agree on one public, global IPv4.

## How it works

1. `cf-ddns.service` starts `cf-ddns-start`, which loads the token with `pass-secrets.sh` (the host's own PAT sealed
   in its TPM; every load goes to syslog) and runs `cf-ddns` with it in the environment.
2. Every 5 minutes: ask Cloudflare's 1.1.1.1 trace and icanhazip for the public IP. Both must answer the same IPv4,
   and it must be global (not private, CGNAT, loopback, reserved, or Cloudflare's resolvers 1.0.0.0/24 and
   1.1.1.0/24). Otherwise nothing is written and the reason is logged.
3. Read the record through the API and write only when it differs (TTL and DNS-only setting are left as they are).
   The record is never created or deleted here; create it once.
4. Changes, refusals and errors go to syslog (tag `cf-ddns` → Graylog).
5. The CheckMK check `isp_ip` on the same host compares the record with the public IP: WARN for 15 min, then CRIT
   (service `Cloudflare router2.home.elikesbikes.com` on isp-mom).

## Install (per host)

```bash
install -D -m 644 ~/devops/github/linux_dotfiles/scripts/ddns/cf-ddns.service ~/.config/systemd/user/cf-ddns.service
systemctl --user daemon-reload && systemctl --user enable --now cf-ddns
```

A new host needs its record in `RECORDS` in `cf-ddns` and its own `cloudflare - <host> ddclient` token.

**Tests:** `python -m pytest -q scripts/ddns/test_cf_ddns.py` (7 tests, no network; clean with `-W error`).

## Revision History

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-12-03 18:01 | New: `cf-ddns` v1.0.0 for router2.home.elikesbikes.com from nursfly-srv (owner: "own updater" after ddclient wrote 1.0.1.1). |
