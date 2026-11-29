---
revision: 1
updated: 2026-11-28
---

# CheckMK local checks

Small scripts that add services to CheckMK through a host's agent. Each prints lines in CheckMK's local-check format
(`<state> "<service>" <metrics|-> <text>`; 0 OK, 1 WARN, 2 CRIT, 3 UNKNOWN).

| Script | Runs on | Service(s) | How it is run |
|---|---|---|---|
| `tailscale_peers` (+ `tailscale-hosts.conf`) | hailmary | `Tailscale` on every host of the list | ecloaiza's cron, every minute, `--spool` |
| `docker_containers` (+ `docker-expected.<host>.conf`) | endurance | expected containers | agent `local/` folder |
| `gitlab_runner` | endurance | `GitLab runner` | agent `local/` folder |
| `honcho_queue` | endurance | `Honcho API` | agent `local/` folder |
| `ollama_reachable` | endurance | Ollama | agent `local/` folder |

## `tailscale_peers`: Tailscale on every always-up host (v1.0.0)

One check for all hosts, run in one place. On hailmary it reads that host's own view of the tailnet
(`tailscale status --json`; no API key, no secret) and writes a service **Tailscale** for each host in
`tailscale-hosts.conf` as CheckMK piggyback data. Nothing is installed on the monitored hosts, so the check is the same
for a router, a NAS, a Windows PC and a Linux server, and an update on those hosts cannot remove it.

| State | When |
|---|---|
| CRIT | the host is offline in the tailnet (Tailscale stopped, logged out, uninstalled, or the host is down); its node key expired; it is no longer a machine in the tailnet |
| WARN | its node key expires within 14 days (CRIT within 3) |
| OK | online; the text shows the Tailscale IP and the key expiry |
| hailmary itself | CRIT when not logged in / stopped / `tailscaled` does not answer; WARN on a Tailscale health message |
| UNKNOWN | hailmary's own Tailscale is down, so it cannot see the others (one fault, one alert) |

**Add or remove a host:** edit `tailscale-hosts.conf` (one CheckMK host name per line; add the Tailscale machine name
as a second word when it differs), push, then in CheckMK run a service discovery on that host and activate. Only hosts
that are meant to be up all the time belong there; a host with a nightly shutdown needs its CheckMK downtime (homenas
has one).

**Install (once, on hailmary, as ecloaiza; no root):** the agent's spool folder is world-writable, like for the
GitLab pipeline check.

```cron
* * * * * /home/ecloaiza/devops/github/linux_dotfiles/scripts/checkmk-local/tailscale_peers --spool
```

It writes `/var/lib/check_mk_agent/spool/300_tailscale` (valid 300 s: if cron stops, the services go stale instead
of staying green). Try it without writing anything: run the script with no argument.

**Tests:** `python -m pytest -q scripts/checkmk-local/test_tailscale_peers.py` (12 tests, pytest only).

## Revision history

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-28 | New: `tailscale_peers` v1.0.0 (owner: "add a check in checkmk when tailscale is not working, logged in, etc., for the hosts that are always up"), after the router lost Tailscale for two weeks unnoticed (adastra#150). |
