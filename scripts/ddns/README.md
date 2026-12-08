---
revision: 3
updated: 2026-12-07 19:35
---

# ddns: cf-ddns and nextdns-link-ip, DNS that follows the public IP

`cf-ddns` keeps one Cloudflare A record at the public IPv4 of the host's internet line. It runs as `ecloaiza` (user
service, not root); the Cloudflare token comes from Proton Pass and stays in the process environment only.

| Host | Record | Token (Proton Pass HOMELAB, field `password`) |
|---|---|---|
| nursfly-srv (mom's house, VM 102 on proxmox-prod-5s) | `router2.home.elikesbikes.com` | `cloudflare - nursfly-srv ddclient` (DNS Write + Zone Read on elikesbikes.com only) |

Home's `router.elikesbikes.com` is still kept by the system ddclient on hailmary (`use=web, web=ipify-ipv4`).

## nextdns-link-ip: NextDNS linked IP (v1.0.1, 2026-12-07)

NextDNS matches plain-DNS queries (the routers send DNS to NextDNS's 45.90.x.x servers) to a profile only by the
profile's **linked IP**. When the ISP changes the line's IP, the profile's blocklists stop applying until the IP is
linked again. Until 2026-12-07 the CheckMK check `isp_ip` only detected this (service `NextDNS linked IP <profile>`
went CRIT at mom's after her IP changed); `nextdns-link-ip` now fixes it, and the check stays as the safety net.

| Host | Profiles (names from Proton Pass, kept out of this repo) | Why there |
|---|---|---|
| hailmary | field `profile` of `nextdns - api key` (two profiles) | NextDNS links the address the call comes from: home's line |
| nursfly-srv | field `profile-mom` of `nextdns - api key` | mom's line |

How it works:
1. Key and profile names come from RAM (`/dev/shm/nextdns-monitor/key`), written at boot by
   `scripts/checkmk-local/nextdns-monitor-cache` (Proton Pass, the host's own PAT). The unit starts after it.
2. Every 5 minutes: the line's public IPv4 with the same rule as cf-ddns (two services must agree on one global IPv4,
   otherwise nothing changes; it imports cf-ddns's `lookup`/`decide`).
3. Per profile: the linked IP from the NextDNS API (at most once an hour while the IP stays the same). When it
   differs, the profile's link-IP address (`https://link-ip.nextdns.io/<id>/<updateToken>`; token read from the
   API with the same key) is called, then the API is read again and the result logged. Every connection is forced
   to **IPv4**: on 2026-12-07 mom's LAN briefly had only IPv6 through the ISP modem, and that must never be linked.
4. Changes, refusals and errors go to syslog (tag `nextdns-link-ip` → Graylog). The key and token never reach the
   command line, a file or a log line.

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
# nextdns-link-ip (needs nextdns-monitor-cache.service installed and running on the host)
install -D -m 644 ~/devops/github/linux_dotfiles/scripts/ddns/nextdns-link-ip.service ~/.config/systemd/user/nextdns-link-ip.service
systemctl --user daemon-reload && systemctl --user enable --now nextdns-link-ip
# cf-ddns
install -D -m 644 ~/devops/github/linux_dotfiles/scripts/ddns/cf-ddns.service ~/.config/systemd/user/cf-ddns.service
systemctl --user daemon-reload && systemctl --user enable --now cf-ddns
```

A new host needs its record in `RECORDS` in `cf-ddns` and its own `cloudflare - <host> ddclient` token.

**Tests:** `python -m pytest -q -W error scripts/ddns/` (16 tests: 7 cf-ddns, 9 nextdns-link-ip; no network).

## Revision History

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-12-03 18:01 | New: `cf-ddns` v1.0.0 for router2.home.elikesbikes.com from nursfly-srv (owner: "own updater" after ddclient wrote 1.0.1.1). |
| 2 | 2026-12-07 19:33 | New: `nextdns-link-ip` v1.0.0 on hailmary (home profiles) and nursfly-srv (mom's profile) (owner: "go, home and mom", after mom's IP changed and only the CheckMK check noticed). |
| 3 | 2026-12-07 19:35 | `nextdns-link-ip` v1.0.1: logs through syslog only (every line reached Graylog twice). Tested live: started on hailmary and nursfly-srv, all profiles already linked; one Graylog copy per line. |
