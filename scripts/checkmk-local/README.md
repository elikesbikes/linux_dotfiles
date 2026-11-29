---
revision: 3
updated: 2026-11-28
---

# CheckMK local checks

Small scripts that add services to CheckMK through a host's agent. Each prints lines in CheckMK's local-check format
(`<state> "<service>" <metrics|-> <text>`; 0 OK, 1 WARN, 2 CRIT, 3 UNKNOWN).

| Script | Runs on | Service(s) | How it is run |
|---|---|---|---|
| `tailscale_peers` (+ `tailscale-hosts.conf`) | hailmary | `Tailscale` on every host of the list | agent `local/` folder (root-owned copy) |
| `docker_containers` (+ `docker-expected.<host>.conf`) | endurance | expected containers | agent `local/` folder |
| `gitlab_runner` | endurance | `GitLab runner` | agent `local/` folder |
| `honcho_queue` | endurance | `Honcho API` | agent `local/` folder |
| `ollama_reachable` | endurance | Ollama | agent `local/` folder |

## `tailscale_peers`: Tailscale on every always-up host (v1.1.0)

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
as a second word when it differs), push, copy it to the agent folder again (second command below), then in CheckMK run a service discovery on that host and activate. Only hosts
that are meant to be up all the time belong there; a host with a nightly shutdown needs its CheckMK downtime (homenas
has one).

**How it runs: CheckMK's own agent, nothing else.** A copy of the script and of the host list sits in the agent's
local-check folder on hailmary; the agent runs it each time CheckMK polls hailmary (every minute). No crontab line, no
n8n workflow, no MCC runner endpoint: n8n orchestrates the homelab's jobs, monitoring checks belong to CheckMK (owner
rule 2026-11-28). If the script stops, CheckMK itself shows the services as stale.

**Install or update (on hailmary; needs root, so the owner runs it).** The agent runs this folder as root, so the
copies are owned by root and are NOT links into the repository (a link would let anyone who can write the repository
run code as root):

```bash
sudo install -o root -g root -m 755 ~/devops/github/linux_dotfiles/scripts/checkmk-local/tailscale_peers /usr/lib/check_mk_agent/local/tailscale_peers
sudo install -o root -g root -m 644 ~/devops/github/linux_dotfiles/scripts/checkmk-local/tailscale-hosts.conf /usr/lib/check_mk_agent/local/tailscale-hosts.conf
```

The `.conf` file is not executable, so the agent does not try to run it. A change to the script or the host list in
this repository reaches CheckMK only after these commands are run again. Try the check by hand: run the script with
no argument (it only prints).

**Tests:** `python -m pytest -q scripts/checkmk-local/test_tailscale_peers.py` (13 tests, pytest only).

## Revision history

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-28 | New: `tailscale_peers` v1.0.0 (owner: "add a check in checkmk when tailscale is not working, logged in, etc., for the hosts that are always up"), after the router lost Tailscale for two weeks unnoticed (adastra#150). |
| 2 | 2026-11-28 21:30 | `tailscale_peers` v1.0.1: the schedule moved from a crontab line to n8n → MCC runner (mcc#252, mcc#253; owner rule: no cron jobs, n8n orchestrates). Docs only, the check itself is unchanged. |
| 3 | 2026-11-28 21:39 | `tailscale_peers` v1.1.0: run by the CheckMK agent from its `local/` folder instead of n8n → MCC runner (owner: "I dont want n8n to be a monitoring solution"). The output now ends with a local-section header. |
