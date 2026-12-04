---
revision: 1
updated: 2026-12-03 17:55
---

# ddns: ddclient as a user, config in RAM

`ddclient-ram` keeps one Cloudflare A record at the public IP of the host's internet line. It runs ddclient as
`ecloaiza` (not root) and builds ddclient's config, including the Cloudflare token, in RAM only.

| Host | Record | Token (Proton Pass HOMELAB, field `password`) |
|---|---|---|
| nursfly-srv (mom's house, VM 102 on proxmox-prod-5s) | `router2.home.elikesbikes.com` | `cloudflare - nursfly-srv ddclient` (DNS Write + Zone Read on elikesbikes.com only) |

Home's `router.elikesbikes.com` is still kept by the system ddclient on hailmary (not this script).

## How it works

1. `ddclient-ram.service` (user service, linger) starts `ddclient-ram` at boot.
2. The script loads the token with `pass-secrets.sh` (the host's own PAT, sealed in its TPM; every load goes to
   syslog), writes `/dev/shm/ddclient/ddclient.conf` (mode 600) and starts ddclient in the foreground.
3. ddclient asks icanhazip for the public IP every 5 minutes and updates the record when it changed (TTL 300,
   DNS only). Behind double NAT this outside lookup is the only way to see the IP.
4. The CheckMK check `isp_ip` (on the same host) compares the record with the public IP: WARN for 15 min, then CRIT.

## Install (per host)

```bash
sudo apt-get install -y ddclient && sudo systemctl disable --now ddclient && sudo systemctl mask ddclient
install -D -m 644 ~/devops/github/linux_dotfiles/scripts/ddns/ddclient-ram.service ~/.config/systemd/user/ddclient-ram.service
systemctl --user daemon-reload && systemctl --user enable --now ddclient-ram
```

The record must exist once in Cloudflare (A, DNS only, TTL 300). A new host needs its record in the `case` at the top
of the script and its own `cloudflare - <host> ddclient` token.

## Tested

2026-12-03 on nursfly-srv: see the Revision History.

## Revision History

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-12-03 17:55 | New: `ddclient-ram` v1.0.0 + user service, for router2.home.elikesbikes.com from nursfly-srv. |
