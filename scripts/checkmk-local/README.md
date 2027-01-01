---
revision: 28
updated: 2027-01-01
---

# CheckMK local checks

Small scripts that add services to CheckMK through a host's agent. Each prints lines in CheckMK's local-check format
(`<state> "<service>" <metrics|-> <text>`; 0 OK, 1 WARN, 2 CRIT, 3 UNKNOWN).

| Script | Runs on | Service(s) | How it is run |
|---|---|---|---|
| `tailscale_peers` (+ `tailscale-hosts.conf`) | hailmary | `Tailscale` on every host of the list | agent `local/` folder (root-owned copy) |
| `docker_containers` (+ `docker-expected.<host>.conf`) | endurance; hailmary | `Docker daemon` + `Docker container <name>`, one per listed container, + `Docker unlisted containers` | agent `local/` folder; the list as `/etc/check_mk/docker-expected.conf` |
| `gitlab_runner` | endurance | `GitLab runner` | agent `local/` folder |
| `honcho_queue` | endurance | `Honcho API` | agent `local/` folder |
| `ollama_reachable` | endurance | Ollama | agent `local/` folder |
| `blueiris_video` (+ `blueiris-monitor-cache`, `.service`) | hailmary; nursfly-srv | `Blue Iris Video` on nvr-prod-2 (from hailmary) and nursfly-nvr (from nursfly-srv) | agent `local/` folder (root-owned copy) |
| `windows/blueiris.ps1` | nvr-prod-2, nursfly-nvr (Windows) | `Blue Iris` (service, CPU, memory) | Windows agent `C:\ProgramData\checkmk\agent\local\` |
| `ha_zigbee` (+ `homeassistant-monitor-cache`, `.service`) | hailmary | `Zigbee` + `Zigbee <device>` on home-assistant | agent `local/` folder (root-owned copy) |
| `isp_ip` (+ `nextdns-monitor-cache`, `.service`) | hailmary; nursfly-srv | hailmary: `Public IP`, `NextDNS linked IP <profile>` (one per profile), `Cloudflare router.elikesbikes.com` on isp-home. nursfly-srv: `Public IP`, `NextDNS linked IP <profile>`, `Cloudflare router2.home.elikesbikes.com` on isp-mom | agent `local/` folder (root-owned copy) |
| `openldap_replica` | nursfly-srv | `OpenLDAP replica` | agent `local/` folder (root-owned copy) |
| `kipp_xcode` | hailmary | `Xcode` on kipp | agent `local/` folder (root-owned copy) |

## `docker_containers`: listed containers, their memory and CPU, and unlisted ones (v2.0.0)

| Service | WARN | CRIT |
|---|---|---|
| `Docker container <name>` | health check starting; 3 or more restarts by Docker in an hour; memory at 85% of its own limit, or 25% of the host when it has no limit | missing, not running, restarting, unhealthy; memory at 95% / 40% |
| `Docker unlisted containers` | a running container created over an hour ago is not in the list | |
| `Docker daemon` | | docker does not answer |

Memory (`mem_used`) and CPU (`util`, % of the whole host) are graphed per container; CPU never alerts. A new container
needs a line in `docker-expected.<host>.conf`, a reinstall and a service discovery; until then `Docker unlisted
containers` names it. A line `!pattern` in the list means known, not watched. Tests: `test_docker_containers.py` (13).

CheckMK's own `mk_docker.py` was tried on hailmary on 2026-12-30 and not used: every container becomes a CheckMK host
that must be created by hand in the Raw edition, new containers go unnoticed, and it took 10 s (this: 2.4 s).

A container that is stopped on a schedule goes CRIT like any other: on hailmary Home Assistant stops `nextcloud_app`,
`jellyfin-prod-1` and `immich_server` from 18:20 to 08:30, covered by a nightly downtime in CheckMK (tutorials#198).

Install (hailmary; same files with the other host's list elsewhere):

```bash
cd ~/scripts/checkmk-local
sudo install -m 644 docker-expected.hailmary.conf /etc/check_mk/docker-expected.conf
sudo install -m 755 docker_containers /usr/lib/check_mk_agent/local/
```

## `kipp_xcode`: can kipp still build iOS apps? (v1.0.0)

An Xcode update leaves kipp without simulators and without the Metal toolchain. The job `../xcode-finish-setup` on kipp
repairs that; this check tests the result itself, so it also notices when the job fails. Every 30 minutes (5 while
something is wrong) it logs in to kipp as `ecloaiza` and tests the first-launch setup, an iPhone simulator and Metal.
CRIT when something is still missing after an hour (until then OK with a note), UNKNOWN when kipp does not answer.
Tests: `test_kipp_xcode.py` (3).

```bash
sudo install -o root -g root -m 755 ~/devops/github/linux_dotfiles/scripts/checkmk-local/kipp_xcode /usr/lib/check_mk_agent/local/
```

Then a service discovery on kipp.

## `tailscale_peers`: Tailscale on every always-up host (v1.2.0)

One check for all hosts, run in one place. On hailmary it reads that host's own view of the tailnet
(`tailscale status --json`; no API key, no secret) and writes a service **Tailscale** for each host in
`tailscale-hosts.conf` as CheckMK piggyback data. Nothing is installed on the monitored hosts, so the check is the same
for a router, a NAS, a Windows PC and a Linux server, and an update on those hosts cannot remove it.

| State | When |
|---|---|
| CRIT | the host is offline in the tailnet (Tailscale stopped, logged out, uninstalled, or the host is down); its node key expired; it is no longer a machine in the tailnet |
| WARN | its node key expires within 14 days (CRIT within 3); **its Tailscale IP is not the one recorded** (`ip=` in `tailscale-hosts.conf`): the text gives the old and new IP, because DNS records and CheckMK host addresses that use the old 100.x IP need updating (since v1.2.0) |
| OK | online; the text shows the Tailscale IP and the key expiry |
| hailmary itself | CRIT when not logged in / stopped / `tailscaled` does not answer; WARN on a Tailscale health message; an "update available" notice is shown in the text but stays OK (since v1.2.1: a new Tailscale release is not a fault) |
| UNKNOWN | hailmary's own Tailscale is down, so it cannot see the others (one fault, one alert) |

**Add or remove a host:** edit `tailscale-hosts.conf` (one CheckMK host name per line; add the Tailscale machine name
as a second word when it differs, and `ip=<its 100.x IP>` to record its Tailscale IP), push, copy it to the agent folder again (second command below), then in CheckMK run a service discovery on that host and activate. Only hosts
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

**When the IP changes (WARN):** Tailscale keeps a machine's 100.x IP for life; it changes only when the machine is
removed and added again (a reinstall or a new node key). Then update every record that uses the old IP: UniFi DNS /
Cloudflare records (on 2026-12-03 `nursfly-nvr`, `lander` and `router2.home.elikesbikes.com` pointed at 100.x IPs),
CheckMK host addresses (`lander`, `nursfly-nvr`, `proxmox-prod-5s`, `router-prod-2`), and SSH configs; then put the new
IP in `tailscale-hosts.conf` and copy the file to the agent folder again (second command above). IPs recorded
2026-12-03 from hailmary's `tailscale status`.

**Tests:** `python -m pytest -q scripts/checkmk-local/test_tailscale_peers.py` (17 tests, pytest only; clean with
`-W error`). v1.2.0 run by hand on tars 2026-12-03: all 9 recorded IPs match; a changed IP is only tested with fixtures.

## `blueiris_video`: can a viewer get video out of Blue Iris? (v1.1.0)

**Mom's NVR (v1.1.0, owner 2026-12-05: monitor her Blue Iris the same way as home).** The same file runs on
**nursfly-srv** (VM at her house) and writes **Blue Iris Video** for the CheckMK host `nursfly-nvr`, signing in to
`http://192.168.5.8:81` over her LAN (no Tailscale port, no firewall change on her PC). `SITES` at the top of the file
picks the NVR by host name; any host not listed watches nvr-prod-2 as before. Her NVR gets its own Blue Iris user
`monitor` (not an administrator) with **the same password as home's** (owner choice 2026-12-05), so both hosts read the
one Proton Pass item `blueiris - monitor user` (`blueiris-monitor-cache` v1.1.1). A password change must be made on
both NVRs. Install on nursfly-srv: update its dotfiles checkout (not deployed by the
pipeline), then the same two commands as below (`sudo` is passwordless there), then discovery on `nursfly-nvr`.

**The service check on the NVRs (`windows/blueiris.ps1`, v1.0.0).** Runs on each Windows NVR from the agent's local
folder and gives **Blue Iris**: CRIT when the service is missing or stopped, WARN/CRIT at 85/95 % whole-machine CPU;
metrics Blue Iris CPU (% of one core), memory, machine CPU. Install: copy it to
`C:\ProgramData\checkmk\agent\local\` (the agent picks it up, no restart), then discovery on the host. On nursfly-nvr
since 2026-12-05 (OK: 23 % of one core, 443 MB); on nvr-prod-2 since 2026-12-01 (only its first comment line differs).

On 2026-12-01 Blue Iris on nvr-prod-2 was up (service running, web page answering) but showed no video from any
camera until the service was restarted (adastra#165). The check on the NVR itself (`blueiris.ps1`) only sees the
service and its CPU, so nothing alerted. This check does what a person does, from hailmary, and writes the service
**Blue Iris Video** for the CheckMK host `nvr-prod-2` (piggyback):

1. signs in to `http://192.168.5.43:81` as the Blue Iris user `monitor` (not an administrator, view only);
2. reads the camera list: every enabled camera must be online, have signal and deliver at least 1 frame per second;
3. pulls a small picture from every camera and checks it is a JPEG;
4. pulls live video (MJPEG) from one camera, a different one each time, and wants 3 frames within 6 seconds.

| State | When |
|---|---|
| CRIT | Blue Iris does not answer; the sign-in is refused; the camera list is empty; any camera is offline, without signal, below 1 frame/s or gives no picture; the live video gives fewer than 3 frames. The text names each camera and why |
| UNKNOWN | the login is not in RAM on hailmary (see below); the text gives the command |
| OK | text: how many cameras, and which one the live video came from. Metrics: `cameras`, `cameras_bad`, `stream_frames`, `probe_s` |

**How often:** the agent runs the script every minute, but the real test runs at most every 170 seconds while the
last result was OK (the saved result in `/var/lib/check_mk_agent/cache/blueiris_video.json` is printed in between) and
on every run while it is not OK. One test takes about 2 seconds and writes one Login and one Logout line for `monitor`
to the Blue Iris log.

**The login, never in plain text on disk.** The agent runs as root and cannot open Proton Pass. The user service
`blueiris-monitor-cache.service` (ecloaiza, once at boot; not a timer) runs `blueiris-monitor-cache`, which reads the
Proton Pass item `blueiris - monitor user` (HOMELAB) with the standard loader (`pass-secrets.sh`: the host's own PAT
from the TPM, its TPM-sealed cache, a syslog line per load) and writes user and password to `/dev/shm/blueiris-monitor/cred`
(RAM, mode 600, gone at reboot). After a password change: `systemctl --user restart blueiris-monitor-cache`.

**Install or update (on hailmary).** The service, as ecloaiza:

```bash
systemctl --user enable --now ~/devops/github/linux_dotfiles/scripts/checkmk-local/blueiris-monitor-cache.service
```

The check, as root (so the owner runs it; a root-owned copy, not a link, same reason as `tailscale_peers`):

```bash
sudo install -o root -g root -m 755 ~/devops/github/linux_dotfiles/scripts/checkmk-local/blueiris_video /usr/lib/check_mk_agent/local/blueiris_video
```

Then in CheckMK: service discovery on `nvr-prod-2`, accept **Blue Iris Video**, activate. Try it by hand without
root: `BLUEIRIS_RESULT=/dev/shm/bi-test.json ./blueiris_video` (it only prints).

**Tests:** `python -m pytest -q scripts/checkmk-local/test_blueiris_video.py` (20 tests since v1.1.0, 5 for `SITES`; not clean with `-W error`: the fake-server tests leave sockets open, linux_dotfiles issue; pytest only; the sign-in,
picture and video steps run against a small fake server). Tested by hand on 2026-12-01 against the real Blue Iris
(6.1.1.1): 10 cameras OK in 1.7 s; wrong password and wrong port give CRIT. **Not tested:** a real "no video" fault
(the 2026-12-01 error was not captured, so it is not proven that this check would have caught it), and whether a
camera that reconnects for a few seconds makes the service flap.

## `ha_zigbee`: is every Zigbee device still talking? (v1.0.1)

Owner, 2026-12-02: "add in checkmk monitoring for my zigbee devices when they go offline". Home Assistant's Zigbee
integration (ZHA) already decides when a device is gone: after 2 hours without contact for a plugged-in device and
about 6 hours for a battery device (ZHA defaults, changed in Settings → Devices & services → Zigbee → Configure), it
sets every entity of that device to `unavailable`. This check asks Home Assistant for that with one call to
`/api/template` per agent run (each minute) and writes, as piggyback data, to the CheckMK host **home-assistant**
(192.168.5.18, no agent, piggyback only; HA is its own host, so later HA checks go there too):

| Service | State | When |
|---|---|---|
| `Zigbee <device>` (one per device, named as in HA; a sub-device such as one outlet of a dual plug gets the parent's name in front, e.g. `Zigbee thirdreality-office-multiple Left`) | CRIT | every entity of the device is unavailable |
| | OK | otherwise; the text says when some (not all) entities are unavailable |
| `Zigbee` (summary) | OK | text: how many devices and which are offline (no second alert for them). Metrics `devices`, `offline` |
| | CRIT | Home Assistant does not answer, refuses the token, or lists no Zigbee devices |
| | UNKNOWN | the token is not in RAM on hailmary; the text gives the command |

When Home Assistant cannot be asked, the device services repeat their last state from
`/var/lib/check_mk_agent/cache/ha_zigbee.json`, marked with the time it was read, so one fault gives one alert.
Devices whose entities are all disabled are left out. **A new or renamed device** needs a service discovery on
`home-assistant` (the `Check_MK Discovery` service shows it as unmonitored); a removed one leaves a service that goes
UNKNOWN until the discovery removes it.

**The token, never in plain text on disk.** A Home Assistant long-lived token made for this check only (client name
`checkmk-hailmary`, owner's HA user, 10 years; rotate in HA under profile → Security), Proton Pass
item `homeassistant - checkmk monitor token` (HOMELAB, field password). Same pattern as `blueiris_video`: the user
service `homeassistant-monitor-cache.service` (ecloaiza, once at boot) runs `homeassistant-monitor-cache`, which loads
the token with `pass-secrets.sh` and writes it to `/dev/shm/homeassistant-monitor/token` (RAM, mode 600). After a new
token: `systemctl --user restart homeassistant-monitor-cache`.

**Install or update (on hailmary).** The service, as ecloaiza:

```bash
systemctl --user enable --now ~/devops/github/linux_dotfiles/scripts/checkmk-local/homeassistant-monitor-cache.service
```

The check, as root (so the owner runs it; a root-owned copy, not a link):

```bash
cd ~/devops/github/linux_dotfiles/scripts/checkmk-local
sudo install -m 755 ha_zigbee /usr/lib/check_mk_agent/local/
```

Then in CheckMK: service discovery on `home-assistant`, accept the `Zigbee` services, activate. Try it by hand without
root: `HA_ZIGBEE_RESULT=/dev/shm/hz-test.json ./ha_zigbee` (it only prints).

**Tests:** `python -m pytest -q scripts/checkmk-local/test_ha_zigbee.py` (13 tests, pytest only; the HA call runs
against a small fake server; clean with `-W error`). Tested by hand on 2026-12-02 from tars against the real Home
Assistant (with a different token): 60 devices, 0 offline; no token gives UNKNOWN, HA down gives one CRIT with the
device services repeated. Live on hailmary since 2026-12-02 20:56: 62 services on `home-assistant`, all OK. **Not tested:** a real
device going offline (none was offline).

**v1.0.1 (2026-12-05, linux_dotfiles#45):** Home Assistant 2026.12 lists each outlet of a multi-outlet plug as its own sub-device, named only `Left`/`Right`, so discovery offered `Zigbee Left` and `Zigbee Right`. The check now puts the parent device's name in front (as the HA UI does). Tested: 13 unit tests, and by hand from tars against the real HA (64 devices; the office dual plug's outlets came out as `Zigbee thirdreality-office-multiple Left`/`Right`). Not tested: nothing else changed.

## `isp_ip`: the home internet line's public IP (v1.7.0)

**Mom's line (v1.5.0):** the same file on **nursfly-srv** (VM 102 on proxmox-prod-5s at mom's house; owner rule: nothing runs on the Proxmox host itself) reports to the CheckMK host `isp-mom` (no IP, piggyback, parent router-prod-2) with `Public IP` and (since v1.6.0, owner: the same checks as home) `NextDNS linked IP <profile>`. The machine is picked by host name in `SITES` at the top of the file, so there is no config file. Her router's WAN is private (double NAT), so the router comparison is off. Her NextDNS profile name is in the Proton Pass field **profile-mom** of `nextdns - api key` (`nextdns-monitor-cache` v1.1.0 picks the field by host name; the user service runs on nursfly-srv too). Cloudflare (v1.7.0): `router2.home.elikesbikes.com`, kept by `cf-ddns` on nursfly-srv (`scripts/ddns`); texts name each line's updater. Install there with `sudo install -m 755 isp_ip /usr/lib/check_mk_agent/local/` from a copy of this folder.

Owner, 2026-12-03: monitor the ISP IP, then compare it with what NextDNS and Cloudflare have ("lets start small": this
is step 1). Each agent run on hailmary asks two outside services which address the request came from (Cloudflare's
`https://1.1.1.1/cdn-cgi/trace` and `https://ipv4.icanhazip.com`; nothing about the homelab is sent) and writes the
service **Public IP** for the CheckMK host **isp-home** (no IP address, no agent, piggyback only; the NextDNS and
Cloudflare checks will be added to the same host).

**Third source, the router (v1.1.0):** the WAN address router-prod-1b itself holds, read from CheckMK: the router's
`UniFi Device` service (UniFi special agent) shows `IP: <WAN address>`, queried with livestatus through
`docker exec ... checkmk-prod-1 lq` (no extra login). The outside lookup decides; the router only confirms. A router WAN
address in a private or carrier-NAT range (10/8, 172.16/12, 192.168/16, 100.64/10, 169.254/16) is **not compared**:
that router sits behind another NAT. **Mom's site is double NAT** (her UDM's WAN is 192.168.20.101 from the ISP
router), so there only an outside lookup made from a machine at her house can see her ISP IP; this check does not
cover her site. `ISP_IP_ROUTER_HOST=""` switches the router source off.

| State | When |
|---|---|
| OK | both services agree; text: the IP and since when it is unchanged. Metric `days_same` |
| WARN | the IP changed: `old -> new` and when; stays WARN for 24 h after the change, then OK with the new IP. Also when the two services give different IPs, or when the router's public WAN address is not the IP the internet sees |
| CRIT | neither service answers (internet down from hailmary) |

**Second service, `NextDNS linked IP` (v1.2.0, step 2):** reads the linked IP of one NextDNS profile with the
NextDNS API (`GET /profiles`, `GET /profiles/<id>` → `setup.linkedIp.ip`; read only, at most every 10 minutes) and
compares it with the IP above.

| State | When |
|---|---|
| OK | the profile is linked to the home IP |
| CRIT | it is linked to another IP, or to none: NextDNS no longer matches queries from home to the profile. Fix in NextDNS → Setup → Linked IP |
| UNKNOWN | no key or profile name in RAM, the key is refused, the API cannot be read, or the profile name is not found |

Key and profile name come from the Proton Pass item `nextdns - api key` (HOMELAB): field **API key**, and field
**Fixed automatically since 2026-12-07:** `scripts/ddns/nextdns-link-ip` (user service on hailmary and nursfly-srv, same key from RAM) re-links each profile when the line's IP changes. This check stays as the safety net: CRIT here means the updater did not manage it (see its log: `journalctl --user -u nextdns-link-ip`).

**profile** with the profile name, or several separated by commas: one service `NextDNS linked IP <profile>` each (since v1.4.0; kept out of this public repository). The user service
`nextdns-monitor-cache.service` (ecloaiza, once at boot) runs `nextdns-monitor-cache`, which writes both to
`/dev/shm/nextdns-monitor/key` (RAM, mode 600). Install it as ecloaiza:
`systemctl --user enable --now ~/devops/github/linux_dotfiles/scripts/checkmk-local/nextdns-monitor-cache.service`.

**Third service, `Cloudflare router.elikesbikes.com` (v1.3.0, step 3):** looks the record up in public DNS (DNS
over HTTPS to `1.1.1.1`; no Cloudflare token, the record is DNS only, not proxied) and compares it with the home IP.
`cf-ddns` on hailmary keeps it current (user service, every 5 min; it replaced ddclient on 2026-12-30).

| State | When |
|---|---|
| OK | the record points at the home IP |
| WARN | it points elsewhere (or has no A record) for less than 15 min: cf-ddns's interval plus the 5-min DNS cache |
| CRIT | still wrong after 15 min: cf-ddns is not updating it |
| UNKNOWN | DNS cannot be asked, or the name does not exist |

More records: add them to `CF_RECORDS` in the script (one service each).

**No IP in this repository.** linux_dotfiles is public on GitHub, so the last IP is kept only on hailmary in
`/var/lib/check_mk_agent/cache/isp_ip.json` (first run records it). Delete that file to start over.

**Install or update (on hailmary; root, so the owner runs it):**

```bash
cd ~/devops/github/linux_dotfiles/scripts/checkmk-local
sudo install -m 755 isp_ip /usr/lib/check_mk_agent/local/
```

Then in CheckMK: service discovery on `isp-home`, activate. Try by hand: `ISP_IP_STATE=/dev/shm/isp-test.json ./isp_ip`.

**Tests:** `python -m pytest -q scripts/checkmk-local/test_isp_ip.py` (30 tests, no network; clean with `-W error`). v1.5.0 run by hand 2026-12-03 on proxmox-prod-5s (isp-mom, Public IP only, OK; then removed from that host); v1.5.1 live on nursfly-srv and hailmary (isp-home, unchanged, all OK). v1.4.0 run on hailmary 2026-12-03 with two profiles: both OK. v1.3.0 run on hailmary 2026-12-03: all three services OK. v1.2.0 run by hand on tars 2026-12-03 with the real key: "profile … is linked to … the home IP". v1.1.0 run on hailmary 2026-12-03: "router router-prod-1b WAN agrees".
Run by hand on tars 2026-12-03: both services gave the same IP, which matches the router's WAN address (`eth4` on
router-prod-1b holds the public IP directly). **Not tested:** a real IP change. Mom's site (double NAT behind her ISP
router) is not covered yet.

## `openldap_replica`: is mom's OpenLDAP replica connected to home? (v1.0.0)

nursfly-srv runs a read-only OpenLDAP replica (container `openldap`, `~/devops/docker/openldap`, 2026-12-05) of the home
server. It is a syncrepl consumer in refreshAndPersist mode: while replication works it keeps one TCP connection open to
`ldaps://ldap.home.elikesbikes.com:636`. The check needs no secret: as root it reads the container's state, its TCP
table (`/proc/net/tcp*` inside the container) and its database with `slapcat`.

| State | When |
|---|---|
| OK | container running and a connection to port 636 is ESTABLISHED |
| WARN | as OK, but Docker restarted the container (restart count > 0) |
| CRIT | container missing or not running; or running with no connection to the provider (replication stopped: old data is served, changes made at home do not arrive) |

Metric `entries`; the text also gives the newest change the replica holds (its `contextCSN`).

Install (nursfly-srv): `sudo install -o root -g root -m 755 openldap_replica /usr/lib/check_mk_agent/local/`, then a
discovery (mode `new`) on host `nursfly-srv`. Tests: `test_openldap_replica.py` (parsers, no Docker).
Tested 2026-12-05: OK live (22 entries); CRIT with the container stopped; CRIT text with the port changed to 637. A real
loss of the link was not produced (an iptables REJECT in DOCKER-USER did not stop it: Tailscale's forward rules come first).

## Revision history

| Rev | Date | Change |
|---|---|---|
| 1 | 2026-11-28 | New: `tailscale_peers` v1.0.0 (owner: "add a check in checkmk when tailscale is not working, logged in, etc., for the hosts that are always up"), after the router lost Tailscale for two weeks unnoticed (adastra#150). |
| 2 | 2026-11-28 21:30 | `tailscale_peers` v1.0.1: the schedule moved from a crontab line to n8n → MCC runner (mcc#252, mcc#253; owner rule: no cron jobs, n8n orchestrates). Docs only, the check itself is unchanged. |
| 3 | 2026-11-28 21:39 | `tailscale_peers` v1.1.0: run by the CheckMK agent from its `local/` folder instead of n8n → MCC runner (owner: "I dont want n8n to be a monitoring solution"). The output now ends with a local-section header. |
| 4 | 2026-12-01 20:16 | New: `blueiris_video` v1.0.0 with `blueiris-monitor-cache` and its user service (owner: "we need a better way to monitor blue iris", adastra#165): signs in as a viewer, checks every camera and pulls a picture and live video. |
| 5 | 2026-12-01 20:20 | `blueiris-monitor-cache` v1.0.1: reads Proton Pass through `pass-secrets.sh` (`pp_load`) instead of a bare `pass-cli` call, which failed on hailmary ("requires an authenticated client": no open session there). |
| 6 | 2026-12-02 20:40 | New: `ha_zigbee` v1.0.0 with `homeassistant-monitor-cache` and its user service (owner: "add in checkmk monitoring for my zigbee devices when they go offline"): one CheckMK service per Zigbee device on the new host `home-assistant`, CRIT when Home Assistant marks it unavailable. |
| 7 | 2026-12-02 20:58 | `ha_zigbee` live on hailmary: token item created, check installed, 62 services on `home-assistant` all OK. Docs only. |
| 8 | 2026-12-03 10:50 | `tailscale-hosts.conf`: added `router-prod-2` (mom's UDM, new CheckMK host the same day; owner: "my moms router was never added to checkmk"). |
| 9 | 2026-12-03 12:23 | `tailscale_peers` v1.2.0: records each host's Tailscale IP (`ip=` in `tailscale-hosts.conf`, filled 2026-12-03) and goes WARN when it changes, naming old and new IP so DNS records and CheckMK addresses get updated (owner: "record existing IP vs if the IP changes because DNS might need updating"). |
| 10 | 2026-12-03 12:45 | New: `isp_ip` v1.0.0 (owner: "monitor the ISP ip", step 1 before NextDNS and Cloudflare): service `Public IP` on the new CheckMK host `isp-home`, WARN for 24 h when the IP changes. |
| 11 | 2026-12-03 12:59 | `isp_ip` v1.1.0: the router's own WAN address (from CheckMK's UniFi data) as a third source; private WAN addresses (double NAT, mom's site) are not compared (owner: "add router as a another source"). |
| 12 | 2026-12-03 13:04 | `isp_ip` v1.2.0: service `NextDNS linked IP` (step 2; owner created the NextDNS API key), with `nextdns-monitor-cache` + its user service. |
| 13 | 2026-12-03 14:27 | `isp_ip` v1.3.0: service `Cloudflare router.elikesbikes.com` (step 3), public DNS compared with the home IP, WARN then CRIT after 15 min. |
| 14 | 2026-12-03 15:02 | `isp_ip` v1.4.0: one `NextDNS linked IP <profile>` service per profile in the comma-separated `profile` field (owner: watch the kids profile too). |
| 15 | 2026-12-03 15:43 | `isp_ip` v1.5.0: per-machine `SITES`; proxmox-prod-5s reports mom's line to `isp-mom`, Public IP only (owner: "yes isp-mom"). |
| 16 | 2026-12-03 17:32 | `isp_ip` v1.5.1: isp-mom runs on **nursfly-srv** (new VM at mom's), not on the Proxmox host (owner rule). `tailscale-hosts.conf`: + nursfly-srv. |
| 17 | 2026-12-03 17:40 | `isp_ip` v1.6.0 + `nextdns-monitor-cache` v1.1.0: NextDNS comparison for mom's line (field `profile-mom`), wording per line. |
| 18 | 2026-12-03 18:01 | `isp_ip` v1.7.0: Cloudflare comparison for mom's line (`router2.home.elikesbikes.com`, updated by cf-ddns on nursfly-srv); texts name each line's updater. |
| 19 | 2026-12-05 | `blueiris_video` v1.1.0 + `blueiris-monitor-cache` v1.1.0: mom's NVR (nursfly-nvr, from nursfly-srv), per-host `SITES` and Proton item; `windows/blueiris.ps1` v1.0.0 added to the repo and installed on nursfly-nvr (owner: monitor mom's Blue Iris the same way). |
| 20 | 2026-12-05 | `blueiris-monitor-cache` v1.1.1: one Proton item for both NVRs (same `monitor` password on both, owner choice); no `... mom` item. |
| 21 | 2026-12-05 | New: `openldap_replica` v1.0.0 on nursfly-srv (OpenLDAP replica phase 4): service `OpenLDAP replica`, CRIT when the container is down or not connected to the home provider. |
| 22 | 2026-12-13 | `tailscale_peers` v1.2.1: Tailscale's "update available" health notice no longer turns hailmary's Tailscale service WARN (it was WARN for 47 h over 1.106.4 → 1.106.5); real health problems still WARN. 2 new tests (19 pass); checked against hailmary's live status (OK). |
| 23 | 2026-12-30 | `isp_ip` v1.7.1: texts name cf-ddns as home's updater (ddclient turned off, linux_dotfiles#91). Installed on hailmary. |
| 24 | 2026-12-30 | `docker_containers` on hailmary: new list `docker-expected.hailmary.conf`, all 64 containers (tutorials#196). Run there as the normal user: 65 services OK in 3.6 s. Installed by the owner and added in CheckMK the same day, all OK. |
| 25 | 2026-12-30 | `docker_containers` v2.0.0 (rewritten in Python): memory and CPU per container, restart loops, unlisted containers. Tested: 13 tests, a read-only run on hailmary (66 services OK, 2.4 s), real faults with throwaway containers on tars. endurance's list gained the two Arcane helpers. Root install pending on hailmary and endurance (owner). |
| 26 | 2026-12-30 | v2.0.0 installed on hailmary by the owner and added in CheckMK: memory and CPU graphs present. Known: three containers that Home Assistant stops every night alert at 16:21 (tutorials#198). endurance still runs v1. |
| 27 | 2026-12-30 | Those three containers have a nightly CheckMK downtime, 16:15 to 09:25 (site cron, not in this repo). |
| 28 | 2027-01-01 | New: `kipp_xcode` v1.0.0 (service `Xcode` on kipp). Container stop times corrected: 18:20 to 08:30, CheckMK downtime 18:15 to 08:40 (moved 2026-12-31). |
