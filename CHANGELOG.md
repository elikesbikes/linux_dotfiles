# Changelog

All notable changes to this repository will be documented in this file.

This project follows a pragmatic versioning model inspired by
[Semantic Versioning](https://semver.org/).

---

## [v1.43.0] - 2026-12-14

### Added
- `scripts/unifi/`: two read-only MCP servers for Claude Code, plain `python3` with no installs.
  `mcp-start.sh unifi` runs `unifi_mcp.py` (`get_connected_clients`, `get_error_logs`, `get_high_tx_retries`,
  `get_channel_conflicts`, `get_dfs_events`); `mcp-start.sh graylog-wifi` runs `graylog_wifi_mcp.py`
  (`get_wifi_errors`, `search_wifi_logs`). The wrapper loads the UniFi API key or the Graylog login from Proton
  Pass at start, so no secret is on disk. New over the old tools: an `ap` / `device` filter, the access point
  and band of each client, and real argument schemas. See `scripts/unifi/README.md`.

### Changed
- `.claude/settings.json`: `unifi` and `graylog-wifi` now start the local servers instead of pointing at the
  n8n MCP endpoints.

### Fixed
- The `mcp__unifi__*` tools failed with "access to env vars denied" and `mcp__graylog-wifi__*` with "query is
  not defined" (adastra#9, adastra#13). They were n8n Code Tool nodes reading `$env`, which n8n 2.0 blocks by
  default, and the secrets were no longer in the n8n container. `get_error_logs` and `get_dfs_events` also
  used `stat/alarm` and `stat/event`, which this UniFi Network version no longer serves; they now read the
  system log.

Tested on tars through `mcp-start.sh` with an MCP stdio test client: every tool with live data, the filters,
bad input and unknown tools. Not tested: a real DFS event and an offline UniFi device (none existed).

## [v1.42.0] - 2026-12-13

### Added
- `.config/hypr/monitors.lua`: case now gets the same fixed workspace numbers as tars. The laptop panel (eDP-1) has
  1-8 and workspace 9 belongs to whichever external monitor is plugged in (not tied to one model, so it works on
  any screen). When an external monitor connects, or at login with one attached, 9 is moved to it and shown there,
  and is opened there even when it is empty. With no external monitor, 9 is an ordinary workspace on the panel.

### Changed
- `.config/hypr/monitors.lua` is shared by tars and case (`~/.config/hypr` links into this repo on both), so each
  host's screens are now under `if host == "tars"` / `elseif host == "case"` (hostname from `/etc/hostname`).
  Before, case loaded the tars rules, which name monitors it does not have, so its external monitor had no
  workspace 9. The tars rules and layout are the same as before; the "return 9" handler is shared by both hosts.

### Fixed
- `.config/hypr/monitors.lua` "return 9" handler (linux_dotfiles#25): the step that shows 9 on its monitor never
  worked. `monitor:set_workspace({ workspace = name })` is rejected by Hyprland 0.57.2 ("expected a workspace
  object or selector"); it now passes the workspace object. Before, 9 went back to its monitor but that monitor
  kept showing another workspace. This fixes tars as well.

Tested on case (Omarchy 4.6.1, Hyprland 0.57.2, panel + Dell P2722HE on DP-2), with a headless output created to
fire a real "monitor added" event: (1) no workspace 9 and the external monitor on an empty workspace: 9 opened
there; (2) 9 parked on the panel behind workspace 3: back on DP-2 and showing after about half a second, focus
stayed on the window that had it. `hyprctl reload` gives no config errors on tars and case; tars still has rules
1-8 on the ultrawide, 9 on the Dell, same layout. The window that was on the external monitor's old workspace 15
was moved to 9 by hand. Not tested: a real unplug and replug of the monitor, a login with it attached, a monitor
other than the Dell, pressing Super + 9 (simulated keys do not trigger Hyprland binds), and the handler on tars
with a real monitor power-cycle. The bar on both hosts uses the stock `omarchy.workspaces` widget, not the clone
`ecloaiza.workspaces`; what it shows on the second screen was not checked (linux_dotfiles issue).

## [v1.41.3] - 2026-12-13

### Fixed
- `scripts/checkmk-local/tailscale_peers` v1.2.1: Tailscale's "An update from version X to Y is available" health
  notice no longer turns the Tailscale service WARN; the text says "Tailscale update available (not a fault)". Other
  health messages still WARN. This is the one script behind every host's Tailscale service, and only hailmary's own
  status carries health messages, so the fix covers all hosts. Tests: 19 pass (2 new); the live status from hailmary
  gives OK. Reaches CheckMK after the root copy in `/usr/lib/check_mk_agent/local/` is replaced (README).

## [v1.41.2] - 2026-12-11

### Added
- `.gitlab-ci.yml` `deploy-endurance`: endurance now gets every push to main like rocky, hailmary and murph
  (runner endurance-shell, id 11, now assigned to linux_dotfiles and adastra as well as tutorials; still locked
  to protected refs). Its checkout's origin is GitHub, so the job fetches GitLab with the job token.
- adastra's deploy jobs (rocky, hailmary, murph, endurance) now run `relink_skills` after the reset, so new or
  renamed skills are linked in `~/.claude/skills` without a manual step.

## [v1.41.1] - 2026-12-11

### Changed
- `relink_skills` comment: the per-skill `~/.claude/skills` folder is now the layout on every host, not only
  Omarchy ones. rocky, hailmary, murph, endurance and case were converted on 2026-12-11 (no broken links; case
  also runs Omarchy's `omarchy-agent-skills-link`, exit 0). After adding or renaming a skill, run it on each host.

## [v1.41.0] - 2026-12-11

### Added
- `.bash/functions.sh` `relink_skills`: on Omarchy hosts `~/.claude/skills` becomes a real folder with one link per
  adastra skill (`AI/skills/<name>`) instead of one symlink to the whole folder. Omarchy's
  `omarchy-agent-skills-link` (run by the 2026-12-11 update migrations) does `ln -sfn -t ~/.claude/skills`, and
  `-n` refuses a symlinked folder ("Not a directory"), which failed the update. Omarchy's own `omarchy*` links now
  live next to ours and are left to Omarchy. Run it after adding a skill; safe to re-run. Tested on tars: 65 adastra
  links + 7 Omarchy links, no broken links, `omarchy-agent-skills-link` exits 0, skills load in Claude Code.
  Not tested on case.

## [v1.40.1] - 2026-12-07

### Fixed
- `scripts/ddns/nextdns-link-ip` v1.0.1: each log line reached Graylog twice (stdout and syslog both forwarded);
  it now logs through syslog only.

## [v1.40.0] - 2026-12-07

### Added
- `scripts/ddns/nextdns-link-ip` v1.0.0 (+ `nextdns-link-ip.service`, 9 tests): keeps each NextDNS profile's linked IP
  at the line's public IPv4, the NextDNS counterpart of cf-ddns. Runs as a user service on hailmary (home profiles)
  and nursfly-srv (mom's profile), with the API key already in RAM from `nextdns-monitor-cache`; calls the profile's
  link-IP address over IPv4 only when the IP changed, then verifies through the API. Before, the CheckMK check
  `isp_ip` only detected a stale linked IP (it went CRIT at mom's on 2026-12-07); it stays as the safety net.

## [v1.39.1] - 2026-12-07

### Fixed
- `scripts/proxmox/hailmary-backup-report`: the forced-command wrapper installed on proxmox-prod-1
  (`/usr/local/sbin/`). hailmary's own SSH key is now accepted by root there, locked to the two read-only
  commands `proxmox-backup-ntfy-remote.sh` runs; the weekly backup report had failed since October because
  that key was never accepted. README documents the key, the wrapper and the test (adastra#195).

## [v1.39.0] - 2026-12-07

### Added
- `scripts/claude/reviere-data-guard` v1.0.0: a Claude Code hook that asks the owner before a session touches the
  Reviere journal's data (the data folders on any host, storage.json, the storage and photo API, restic restores,
  the server's container, the journal site in a browser); code and docs stay free. Installed root-owned under
  `/etc/claude-code` through managed settings by `install.sh`, so a session can't edit it; each ask and approval
  is logged to syslog and Graylog (linux_dotfiles#53, reviere#44).

## [v1.38.0] - 2026-12-06

### Added
- `scripts/omarchy-bar-backup` v1.0.0: a systemd user path unit on tars watches `~/.config/omarchy/shell.json` and, on
  a change, copies it to `.config/omarchy/shell.json` and commits it, so every bar change has a history
  (linux_dotfiles#52; a symlink does not survive omarchy-shell's saves).

## [v1.37.1] - 2026-12-06

### Changed
- `.config/omarchy/shell.json`: refreshed from the live bar on tars (bar on top, `background: none`, voxtype settings
  plugin, current widget order). The live file cannot stay a symlink: omarchy-shell saves with `atomicWrites`, which
  replaces the link with a plain file at the first bar change (tested 2026-12-06, linux_dotfiles#52). So this copy is a
  snapshot, not a live link.

## [v1.37.0] - 2026-12-06

### Added
- `.hermes/plugins/herdr-app-status` v1.2.0: Hermes shows in herdr-app as soon as it opens (status `idle` at launch),
  not only from the first message. The chat client writes it when it loads the plugin; other `hermes` commands stay silent.

## [v1.36.2] - 2026-12-06

### Fixed
- `.hermes/plugins/herdr-app-status` v1.1.0: Hermes shows in herdr-app again on Hermes v0.23 (hermes-config#2). Chats
  now run in the background gateway, which has no terminal, so `/dev/tty` failed silently and the tab read "Python".
  The plugin now reads the session's own `HC_TERMINAL_ID` (needs `terminal.client_env_passthrough: [HC_TERMINAL_ID]` in
  `~/.hermes/config.yaml`), finds that terminal's pty with `hc get`, and writes the status there.

## [v1.36.1] - 2026-12-05

### Changed
- `scripts/checkmk-local/blueiris-monitor-cache` v1.1.1: back to one Proton Pass item, `blueiris - monitor user`, on
  every host: mom's NVR gets a `monitor` user with the same password as home's (owner choice), so a second item would
  only be a copy. The `... mom` item from v1.36.0 was never created.

## [v1.36.0] - 2026-12-05

### Added
- `scripts/checkmk-local/blueiris_video` v1.1.0: also watches mom's Blue Iris. `SITES`, picked by host name, sets the
  NVR: hailmary -> nvr-prod-2 (as before), nursfly-srv -> nursfly-nvr (`192.168.5.8:81`, on her network; nothing on her
  PC changes). 5 new tests (20 in all).
- `scripts/checkmk-local/blueiris-monitor-cache` v1.1.0: one Proton Pass item per NVR, by host name (nursfly-srv reads
  `blueiris - monitor user mom`).
- `scripts/checkmk-local/windows/blueiris.ps1` v1.0.0: the Windows service check (`Blue Iris`) now kept in the repo; it
  was only on nvr-prod-2. Installed on nursfly-nvr 2026-12-05, live in CheckMK.

## [v1.35.0] - 2026-12-05

### Added
- `gacp_tutorials_wcopy <project> "msg" nursfly-srv`: deploys to mom's site VM through the new `deploy:nursfly-srv`
  job (runner `nursfly-srv-shell`). Only `socket-proxy` and `authelia` are accepted; anything else is refused before
  the push, like endurance.

## [v1.34.1] - 2026-12-05

### Fixed
- `scripts/checkmk-local/ha_zigbee` v1.0.1: Home Assistant 2026.12 sub-devices (each outlet of a dual plug, named only
  "Left"/"Right") now get the parent device's name in front, so CheckMK no longer offers `Zigbee Left`/`Zigbee Right`
  and two dual plugs cannot collide (linux_dotfiles#45). 13 tests.

## [v1.34.0] - 2026-12-03

### Added
- `scripts/ddns/cf-ddns` v1.0.0 (+ `cf-ddns-start`, user service, 7 tests): keeps a Cloudflare A record at the
  line's public IP, writes only when two services agree on one global IPv4. First use: router2.home.elikesbikes.com
  from nursfly-srv (mom's house). Replaces ddclient there, which wrote 1.0.1.1 on its first run (cause not known).
- `scripts/checkmk-local/isp_ip` v1.7.0: Cloudflare comparison for mom's line; texts name each line's updater. 30 tests.

## [v1.33.0] - 2026-12-03

### Added
- `scripts/checkmk-local/isp_ip` v1.6.0: NextDNS linked-IP check for mom's line too (isp-mom on nursfly-srv); texts
  name the line ("mom's line") instead of "home". 29 tests.
- `scripts/checkmk-local/nextdns-monitor-cache` v1.1.0: reads the profile from field `profile-mom` on nursfly-srv,
  `profile` elsewhere.

## [v1.32.1] - 2026-12-03

### Fixed
- `scripts/checkmk-local/isp_ip` v1.5.1: the isp-mom profile is for **nursfly-srv** (VM 102 at mom's house), not the
  Proxmox host proxmox-prod-5s (owner: nothing runs on Proxmox hosts).
- `scripts/checkmk-local/tailscale-hosts.conf`: + nursfly-srv.

## [v1.32.0] - 2026-12-03

### Added
- `scripts/checkmk-local/isp_ip` v1.5.0: per-machine profiles (`SITES`, by host name). On proxmox-prod-5s it reports
  mom's line to the CheckMK host `isp-mom`, `Public IP` only (double NAT: no router comparison; no NextDNS or
  Cloudflare). hailmary unchanged. 28 tests.

## [v1.31.0] - 2026-12-03

### Added
- `scripts/checkmk-local/isp_ip` v1.4.0: several NextDNS profiles (comma-separated in the Proton Pass `profile`
  field), one service `NextDNS linked IP <profile>` each. 26 tests.

## [v1.30.0] - 2026-12-03

### Added
- `scripts/checkmk-local/isp_ip` v1.3.0: service **Cloudflare router.elikesbikes.com** on `isp-home`: the record as
  public DNS answers it (DoH to 1.1.1.1, no token) compared with the home IP; WARN for 15 min, then CRIT. 25 tests.

## [v1.29.0] - 2026-12-03

### Added
- `scripts/checkmk-local/isp_ip` v1.2.0: second service **NextDNS linked IP** on `isp-home`: CRIT when the NextDNS
  profile's linked IP is not the home IP. With `nextdns-monitor-cache` + `nextdns-monitor-cache.service` (API key and
  profile name from Proton Pass into RAM). 20 tests.

## [v1.28.0] - 2026-12-03

### Added
- `scripts/checkmk-local/isp_ip` v1.1.0: the router's own WAN address (CheckMK's `UniFi Device` service on
  router-prod-1b, via livestatus) is a third source; WARN when it is public but differs from what the internet sees.
  A private WAN address (double NAT, like mom's site) is not compared. 14 tests.

## [v1.27.0] - 2026-12-03

### Added
- `scripts/checkmk-local/isp_ip` v1.0.0: CheckMK local check (hailmary) for the home internet line's public IP:
  service **Public IP** on the new CheckMK host `isp-home`, WARN for 24 h when the IP changes, CRIT when it cannot
  be read. The IP is kept only on hailmary, never in this public repository. 8 tests.

## [v1.26.0] - 2026-12-03

### Added
- `scripts/checkmk-local/tailscale_peers` v1.2.0: the **Tailscale** service goes WARN when a host's Tailscale IP is no
  longer the one recorded in `tailscale-hosts.conf` (new `ip=` field, filled for all 9 hosts), naming old and new IP so
  DNS records and CheckMK addresses can be updated. 4 new tests (17).

## [v1.25.2] - 2026-12-03

### Changed
- `scripts/checkmk-local/tailscale-hosts.conf`: `router-prod-2` (mom's router) now gets a **Tailscale** service.

## [v1.25.1] - 2026-12-02

### Changed
- Docs only: `scripts/checkmk-local/README.md` rev 7, `ha_zigbee` is live on hailmary (60 Zigbee devices OK) and how
  its Home Assistant token is made and rotated.

## [v1.25.0] - 2026-12-02

### Added
- `scripts/checkmk-local/ha_zigbee` v1.0.0: CheckMK local check (hailmary) that asks Home Assistant which Zigbee (ZHA)
  devices have every entity unavailable and writes one service per device (`Zigbee <device>`, CRIT when offline) plus a
  `Zigbee` summary to the new CheckMK host `home-assistant`. With `homeassistant-monitor-cache` +
  `homeassistant-monitor-cache.service` (token from Proton Pass into RAM) and 11 tests. See
  `scripts/checkmk-local/README.md`.

## [v1.24.1] - 2026-12-01

### Fixed
- `scripts/checkmk-local/blueiris-monitor-cache` v1.0.1: reads the login through `pass-secrets.sh` (`pp_load`). The
  bare `pass-cli item view` of v1.0.0 failed on hailmary, where no Proton Pass session is open.

## [v1.24.0] - 2026-12-01

### Added
- `scripts/checkmk-local/blueiris_video` v1.0.0: CheckMK local check (hailmary, service **Blue Iris Video** on
  nvr-prod-2) that signs in to Blue Iris as a viewer, checks every camera (online, signal, frame rate), pulls a picture
  from each and live video from one. Reason: Blue Iris was up but showed no video until restarted (adastra#165).
  With `blueiris-monitor-cache` + `blueiris-monitor-cache.service`, which put the monitoring login from Proton Pass in
  RAM for the root-run agent, and 15 tests. See `scripts/checkmk-local/README.md`.

## [v1.23.2] - 2026-12-01

### Changed
- Docs only: the certbot, Proxmox backup report and TrueNAS replication scripts are no longer scheduled by
  hailmary's crontab. n8n workflows call the MCC runner, which runs the same scripts (mcc !38). Updated
  `scripts/proxmox/README.md`, `scripts/truenas/replication-monitor/README.md` and the header comment of
  `scripts/certbot/certbot-renew.sh`. No behaviour change in any script.

## [v1.23.1] - 2026-12-01

### Changed
- Host rename `router-prodmx-5` -> `nursfly-nvr` (owner: rename everywhere): sample Tailscale machine name in
  `scripts/checkmk-local/test_tailscale_peers.py` is now `nursfly-nvr-1`, and the 2026-11-09 test record in
  `scripts/proton-pass/README.md` names the host as it is called today. No behaviour change. Tested: 13 tests.

---

## [v1.23.0] - 2026-11-28

### Changed
- `scripts/checkmk-local/tailscale_peers` v1.1.0 (`README.md` rev 3): the check is run by the CheckMK agent itself, from
  a root-owned copy in `/usr/lib/check_mk_agent/local/` on hailmary, instead of n8n → MCC runner → spool file. Owner
  rule 2026-11-28: n8n orchestrates jobs, it is not a monitoring solution. The output now ends with a
  `<<<local:sep(0)>>>` header so a local check run after it is still read as hailmary's. `--spool` still works until
  the n8n feeder is removed in mcc. Tested: 13 tests.

---

## [v1.22.1] - 2026-11-28

### Changed
- `scripts/checkmk-local/tailscale_peers` v1.0.1 and its `README.md` (rev 2): the every-minute schedule is no longer a
  crontab line on hailmary. n8n workflow "MCC — Tailscale Check" calls the MCC runner (`/run/tailscale-check`), which
  runs the script with `--spool` (mcc#252, mcc#253; owner rule: no cron jobs, n8n orchestrates every scheduled job).
  Docs and docstring only; the check's code and output are unchanged. Verified on hailmary 2026-11-28: crontab line
  removed, spool file still rewritten every minute by n8n-triggered runs.

---

## [v1.22.0] - 2026-11-28

### Added
- `scripts/checkmk-local/tailscale_peers` v1.0.0 (+ `tailscale-hosts.conf`, `README.md`): one CheckMK service
  "Tailscale" for every always-up host, produced on hailmary from its own `tailscale status --json` and delivered as
  piggyback data through the agent's spool folder (ecloaiza's cron, every minute; no root, no API key, nothing installed
  on the monitored hosts). CRIT when a host is offline in the tailnet, its node key expired or it left the tailnet;
  WARN when the key expires within 14 days; hailmary itself is CRIT when logged out or stopped, and then the others
  are UNKNOWN. Hosts: hailmary, router-prod-1b, homenas, endurance, lander, proxmox-prod-5s, nursfly-nvr, nvr-prod-2.
  The router had been without Tailscale since the UniFi OS 6 upgrade and nothing alerted (adastra#150). Tested: 12
  tests (1 mutation caught).

---

## [v1.21.2] - 2026-11-25

### Security
- `docker-rocky.toml`: runner 6 (`rocky-docker`, mcc) no longer mounts `/var/run/docker.sock` into job containers, which
  was root on rocky for any mcc `main` job. Its jobs are only mcc pytest, standards and registry-validation in
  `python:3.12-slim` (no docker CLI; no test skips itself without Docker); jobs that need Docker are tagged
  `[shell, rocky]`. Live after `systemctl --user restart gitlab-runner-docker-proton` on rocky. adastra#123.

---

## [v1.21.1] - 2026-11-24

### Added
- `pass-secrets.sh`: `pp_registry_pull <registry> <user> <token> <command...>`. The registry token reaches the pull through a
  credential helper in a RAM-only `DOCKER_CONFIG` (`credHelpers`, answers `get` only, refuses `store`), so it is never
  written to a `config.json` and Docker's "Your credentials are stored unencrypted" warning is gone from deploy logs.
  The folder is removed however the command ends; tokens outside `[A-Za-z0-9._:-]` are refused. Tested on tars (fake
  token: get, store refused, exit code passed through, folder removed) and rocky (registry refuses an anonymous pull,
  `pp_registry_pull` pulls `reviere:node24`, nothing left in `/dev/shm`). First users: reviere#8, groceries#3.

### Security
- GitLab runner templates: runner 1 (`docker-hailmary.toml`, instance runner) no longer mounts the Proton SSH agent
  socket into job containers; runner 6 (`docker-rocky.toml`) no longer mounts the agent socket or `~/.ssh`. No job used
  them (last 1000 runner-1 / 647 runner-6 jobs: tests and validations only; no CI file references them). Live after
  `systemctl --user restart gitlab-runner-docker-proton` on hailmary and rocky (config read back from the container).
  mcc#62, adastra#120. Runner 6 still mounts `docker.sock`: adastra#123.

---

## [v1.21.0] - 2026-11-22

### Added
- `gacp_branch` / `gacp_branch_done` / `gacp_branch_merge`: merge requests for the one-session repos
  (iOS apps, reviere, groceries) with a plain `br/<name>` branch, no worktree (#29).
- `scripts/gitlab/mr merge --wait`; without a terminal `mr merge` now merges the `SESSION_MERGE`
  allowlist (owner 2026-11-22: a session may merge in those repos). mcc and anything unlisted stay
  owner-only. Merge log line says `by=session|owner-terminal`.
- `.claude/hooks/require-branch.sh` (+ tests): no Claude edits while a listed repo is on `main`.
  Pilots sshtars-ios and reviere (2026-11-22), then all 13 (2026-11-23: the other 10 iOS apps and groceries).
- `gacp_branch_done` bumps a committed-build iOS app's `CURRENT_PROJECT_VERSION` +1 once per MR (a `build N`
  commit) when the branch still has main's version and build. The old `gacp_<app>` push did this; without it the
  merge would have reached TestFlight as a duplicate build and been skipped. build-base apps are left to CI.

### Changed
- `block-owner-merge.sh` allows `gacp_branch_merge` and `mr merge [--wait] br/<name>`; still blocks
  mcc's `gacp_worktree_merge`, any other `mr merge`, `glab mr merge` and API merges (30 cases).
- `.claude/settings.json`: the iOS auto-commit hooks are removed (sshtars 2026-11-22; cooper, gittars,
  proxmoxtars, checkmktars, rsstars, openldap, ntfytars 2026-11-23): they pushed `main`, so TestFlight, on every
  edit. `require-branch.sh` registered.

---

## [v1.20.0] - 2026-11-21

### Added
- `scripts/gitlab/mr merge <branch>`: the owner merges an MR from the terminal. Refuses unless GitLab
  calls it mergeable (tests green, no conflicts), shows title/link/pipeline/commits, asks y/N on a
  terminal (no skip flag), pins the merge to the shown commit, deletes the source branch, logs
  `MR_MERGED`.
- `gacp_worktree_merge` (`.bash/functions.sh`): run in a worktree; refuses on uncommitted or unpushed
  work, runs `mr merge` for its branch, then `gacp_worktree_done` cleans up. Three commands now:
  `gacp_worktree` (create), `gacp_worktree_done` (open the MR; a session may run it),
  `gacp_worktree_merge` (merge + close; owner only).
- `.claude/hooks/block-owner-merge.sh`, registered for every Claude session: refuses Bash commands that
  name `gacp_worktree_merge`, `mr merge`, `glab mr merge` or an API merge call. Tests in
  `.claude/hooks/test-block-owner-merge.sh` (21 cases pass).

### Fixed
- `gacp_worktree_done` cleanup after a merged MR left the local `wt/<name>` branch behind ("not fully merged
  to origin/wt/<name>"): GitLab deletes the source branch, the stale local origin copy stayed. It now prunes
  first. Reproduced and verified in a scratch repo; first seen cleaning up pilot MR !1.

---

## [v1.19.2] - 2026-11-20

### Added
- `scripts/gitlab-runner/docker-rocky.toml`: second runner `rocky-docker-branches` (GitLab runner 13, mcc only,
  not protected, untagged jobs) so merge-request branches get their tests run. Every other runner stays
  protected-only (security audit run 4). Clean on purpose: its job containers get no `docker.sock`, no `~/.ssh` and
  no Proton SSH agent (runner 6 has all three). Token: Proton HOMELAB "gitlab-runner token - rocky-docker-branches".
- `scripts/gitlab-runner/gitlab-runner-docker-proton.sh`: a template may hold several runners; `@TOKEN_<NAME>@` is
  filled from "gitlab-runner token - <host>-docker-<name>". hailmary's one-runner template works as before.

### Fixed
- `scripts/gitlab/mr open` on an MR that is already open keeps its title and only rewrites the description (a
  second `gacp_worktree_done "message"` renamed pilot MR !1 after its newest commit).

---

## [v1.19.1] - 2026-11-20

### Fixed
- Hyprland on tars: workspace 9 goes back to the Dell by itself after the screens reconnect (issue #25, seen
  2026-11-11, 11-17, 11-19 and 11-20). Since v1.12.0 switched off Omarchy's re-sorting, nothing returned 9 once
  it landed on the ultrawide: the Dell came back showing an empty workspace 10 or 11.
  - `.config/hypr/monitors.lua`: a `monitor.added` handler waits 500 ms, then moves workspace 9 to the Dell if it
    is elsewhere, shows it there, and gives the focus back to the window that had it. It does nothing when 9 is
    already showing on the Dell, or when 9 has no windows.
  - A move made by hand (`SUPER + SHIFT + ALT + arrows`) is not undone until the next reconnect.

Tested live on tars (Hyprland 0.56.2), 2026-11-20:
- `hyprctl reload`, then `hyprctl configerrors`: empty.
- Workspace 9 moved to the ultrawide by command (Dell on an empty 10), left for 2 s: nothing changed. A temporary
  headless output was then added to fire a real `monitor.added`: Hyprland moved 9 back to the Dell at once but
  left the Dell showing 10; the handler switched the Dell to 9 half a second later. Focus stayed on the same
  window. The headless output was removed.
- Dell switched off and on with a runtime monitor rule: 9 was back on the Dell and showing. Hyprland does this
  case by itself, so it does not prove the handler.

Not tested: both screens power-cycling together, which is the case that broke it (it would mean switching off the
last screen on a desktop in use). In that case the handler's own "move 9" step runs; that step uses the same
`hl.dsp.workspace.move` call that was run by hand in the test above. A Hyprland restart was not tested either.

---

## [v1.19.0] - 2026-11-20

### Added
- `scripts/gitlab/mr`: open or refresh a GitLab merge request for a branch (`mr open <branch> "title"`) and check it
  (`mr status <branch>`). The description lists the branch's commits and repeats each `Closes #N`, so issues close
  on merge. Writes log to syslog, tag `gitlab-mr`.

### Changed
- `gacp_worktree_done` lands through a merge request (owner decision 2026-11-20): it commits, merges `origin/main`
  in, pushes `wt/<name>` and opens the MR, then stops. Nothing reaches `main` until the owner clicks Merge. Run it
  again after the merge to fast-forward the main checkout and remove the worktree (`--keep` keeps it). A Claude
  session may run this form. `--direct` keeps the old push to `main` with its y/N prompt, for hotfixes.
  MR title is the first line of the message (a multi-line message made the first pilot run fail with HTTP 400).
- `.claude/CLAUDE.md` Git section: worktree repos land through merge requests.

---

## [v1.18.2] - 2026-11-19

### Changed
- `scripts/sshtars-hook/sshtars-hook` 1.7.4 (sshtars-ios 8a59b37, issues #90 to #102). Approvals: a prompt is its
  question, its options and the command or diff, so Approve cannot land on a later prompt; only the live dialog at
  the bottom of the screen counts; a dialog whose command cannot be read, or one with other wording, is a notice.
  `prompt` refuses an ended session or a reused terminal. Events carry their own id (used for retries once MCC
  honours it). State files are 0600 and pruned at SessionEnd. (1.7.2 and 1.7.3 came in with bb3be9b and before,
  without an entry here.)
- `scripts/sshtars/refresh-permitopen`, `catalog.py`, `broker` (sshtars-ios #103, #104, #105):
  `refresh-permitopen` handles every device line whatever its option order, replaces every `permitopen`, adds
  `permitlisten="no-listen.invalid:1"` (remote forwards were open), stops with exit 2 on a line it cannot read,
  and has `--check` (dry run). `catalog.py` checks field types. `broker`: header comment only.

---

## [v1.18.1] - 2026-11-18

### Changed
- `.claude/CLAUDE.md`: new section **Issues and Backlog — GitLab** (owner rule 2026-11-18). Findings and the
  feature backlog are GitLab issues in the owning repo; a bug fixed at once still gets an issue. The scope rule and
  Definition-of-Done item 4 point there instead of the vault Findings Backlog, which is closed to new rows
  (vault rev 340) and overridden in project CLAUDE.md files that still name it (reviere#1, sshtars-ios#14,
  ntfytars-ios#1 track updating those with each repo's next release).

---

## [v1.18.0] - 2026-11-18

### Added
- `scripts/gitlab/issue`: open, close, note and list GitLab issues the same way from every session
  (owner decision 2026-11-18: issues live in GitLab, in the repo that owns the work). Token from the
  git credential helper; every write logs a `gitlab-issue` syslog line. Docs in
  `scripts/gitlab/README.md`.

### Changed
- GitLab: `linux_dotfiles` issues are members only (the repo is public); the same labels exist in
  every live project; new issues-only project `home-assistant`.

### Tested
- On tars: `repos`, `list`, `open` (linux_dotfiles#1), the unknown `--host` refusal, the syslog line;
  anonymous issue list empty while linux_dotfiles#1 exists. Not tested: `fixed`, `close`, `note`, other hosts.

---

## [v1.15.2] - 2026-11-11
## [v1.17.0] - 2026-11-12

### Fixed
### Changed
- `scripts/gitlab-runner/gitlab-runner-proton.sh` and `gitlab-runner-proton-macos.sh` started the runner with the `umask 077` they set for the RAM config. The runner passes its umask to every job, so since 2026-11-08 every file a shell-runner job wrote (deploy `git reset --hard`, builds) was owner-only on murph, rocky, hailmary, tars, endurance and kipp. Visible break: the Hermes vault gate (user `hermes-vault` on hailmary) failed every read with `PermissionError`, because it imports MCC's `shared/auth_policy.py`, which a deploy had written as `600`. Both launchers now set `umask 022` just before `exec`; the config stays private inside its `700` RAM folder.
- All SSH keys are back in the Proton **HOMELAB** vault, folder `SSH` (owner decision: no per-host vaults). The nine

  vaults `SSH <host>` / `SSH <device>` from v1.14.0 and v1.15.0 were emptied into it and deleted; the keys themselves
Repair of files already written owner-only (only files from the repos, changed since 2026-11-08; state, data and secrets untouched): git checkouts on murph 106, rocky 328, hailmary 333 (mcc, adastra, tutorials, dotfiles); deployed `~/devops/docker` copies on rocky 27 and hailmary 29 (ntfytars-relay, watchyourlan, gitlab-runner / gitlab) and endurance 11 files + 4 folders (hermes, `data/` left at 700). All six runners restarted 13:02-13:04 (no job running); Linux runner processes show `Umask: 0022`.
  did not change (same fingerprints, no `authorized_keys` edits).

- `scripts/proton-pass/ssh-agent-start.sh`: the agent serves HOMELAB (override file still honoured). Device mode
Tested: the Hermes container on endurance (as user `hermes`) lists and reads Homelab notes through the gate again (`outcome=ok`, 106 notes); affected containers healthy. Not tested: a new deploy writing a file (next pipeline will show it); kipp's runner umask (macOS has no /proc; next iOS job).
  (`--device <name>`) serves HOMELAB on `~/.ssh/sshtars-<name>.sock`. pass-cli 2.7.0's agent cannot filter by item, so

  **every agent holds every HOMELAB SSH key**; each host still signs only as itself through the `Host *` pin
---
  (`IdentityFile ~/.ssh/identity.pub`, `IdentitiesOnly yes`), which all hosts already have.

- SSHTars: device keys renamed `SSHTars <device> identity` so they stay distinct in one vault; `scripts/sshtars/broker`
  runs `catalog.py --device <device>`, which prints the catalog's shared name `SSHTars device identity` as that title
  (sshtars-ios 1.5.3).
- `setup-ssh-key.sh` help text, `scripts/proton-pass/README.md`, onboarding READMEs: new key location and how to add a
  host.

### Tested
- Proton: a temporary agent on HOMELAB loads a key inside a folder (throwaway key, deleted).
- `catalog.py` with a fixture note: no device, `--device`, bad names, `--permitopen`; the broker's `catalog` request.
- Rollout per host (key move, agent restart, logins) is recorded in the vault note `projects/SSH Identity Keys.md`.

---

## [v1.16.2] - 2026-11-12

### Fixed
- `scripts/hermes-diag/README.md` section 3a, setup step 1: the Proton Pass app cannot grant a token a single item. It now gives the `pass-cli personal-access-token access` commands (owner's own login in a temporary session; revoke a vault grant first, because an item grant inside a granted vault is refused with `NotAllowed`). Docs only.

Tested: the hermes-diag own MCC key is live on hailmary; from the Hermes container on endurance `hdiag hailmary status`, `fit readiness` and `container-logs mcc-n8n` all answer.

---

## [v1.16.1] - 2026-11-12

### Fixed
- `scripts/hermes-diag/diag.py` (v1.16.0, not yet installed anywhere): the pass-cli home and session folder came from `$HOME`, which `sudo -u` or a caller could point elsewhere. They now come from the account's password-database entry; `enable-mcc-key.sh` runs its self-test with `sudo -H`. New test. 144 tests on Python 3.12 and 3.9.

---

## [v1.16.0] - 2026-11-12

### Added
- `scripts/hermes-diag`: the hermes-diag account's **own MCC runner key**. Since MCC security audit run 4 (2026-11-12) the runner wants a key from every local caller, so `status`, `component` and `fit` returned 401. `diag.py` now reads `MCC - MCC_TOKEN_HERMES_DIAG` with the account's own Proton Pass PAT (TPM handle `0x81010003`, root-only `unseal-pat` through one exact sudo rule, kept pass-cli session so a call costs no Proton login) and sends it as `Authorization: Bearer`. New `enable-mcc-key.sh` sets it up on hailmary (asks for the PAT hidden, seals it, proves the account cannot unseal `0x81010001`/`0x81010002`, ends with a real `status` and `fit readiness`). The generated `sudoers/sudoers.d/60-hermes-diag` gains the one unseal rule. README section 3a.

### Fixed
- `scripts/hermes-diag/diag.py`: `handle()` bound `_api_fetch`/`_fit_fetch` as default arguments, so the `main()` test's replacement was never used and the test called the live runner on the build host. They are looked up at call time now (new test proves no network is reached).
- Found: hailmary's installed gate (`/usr/local/lib/hermes-diag/diag.py`, 10-29) still lists the pre-rename containers (`tars-mcc-bot`, `case-mcc-bot`, `tars-n8n`), while the deployed sudoers names the new ones, so `container-logs` has failed there since the 11-09 rename. `enable-mcc-key.sh` installs the current gate.

### Changed (recorded late)
- bdf888a (2026-11-12, no version at the time): `scripts/sshtars-hook` 1.7.1 talks to MCC over HTTPS through hailmary's Traefik.

Tested: 143 gate tests on Python 3.12 and 3.9; generated sudoers validated with `visudo -cf` on hailmary and in sync with `diag.py`. Not tested yet: the real setup on hailmary (needs the owner's PAT) and a call from Hermes on endurance.

---

## [v1.15.2] - 2026-11-11

### Fixed
- `scripts/gitlab-runner/gitlab-runner-proton.sh` and `gitlab-runner-proton-macos.sh` started the runner with the `umask 077` they set for the RAM config. The runner passes its umask to every job, so since 2026-11-08 every file a shell-runner job wrote (deploy `git reset --hard`, builds) was owner-only on murph, rocky, hailmary, tars, endurance and kipp. Visible break: the Hermes vault gate (user `hermes-vault` on hailmary) failed every read with `PermissionError`, because it imports MCC's `shared/auth_policy.py`, which a deploy had written as `600`. Both launchers now set `umask 022` just before `exec`; the config stays private inside its `700` RAM folder.

Repair of files already written owner-only (only files from the repos, changed since 2026-11-08; state, data and secrets untouched): git checkouts on murph 106, rocky 328, hailmary 333 (mcc, adastra, tutorials, dotfiles); deployed `~/devops/docker` copies on rocky 27 and hailmary 29 (ntfytars-relay, watchyourlan, gitlab-runner / gitlab) and endurance 11 files + 4 folders (hermes, `data/` left at 700). All six runners restarted 13:02-13:04 (no job running); Linux runner processes show `Umask: 0022`.

Tested: the Hermes container on endurance (as user `hermes`) lists and reads Homelab notes through the gate again (`outcome=ok`, 106 notes); affected containers healthy. Not tested: a new deploy writing a file (next pipeline will show it); kipp's runner umask (macOS has no /proc; next iOS job).

---

## [v1.15.1] - 2026-11-09

### Fixed
- `scripts/onboarding/scripts/security/setup-ssh-key.sh` followed the old key model: it looked up a `<target> SSH Key` in the agent, saved it as `~/.ssh/pubkeys/<target>.pub` and pinned it per target, which is the "key named after the host you log in to" pattern the v1.14.0 identity model replaced. It now installs the running host's own `~/.ssh/identity.pub` (checked against the agent, setup steps printed when missing) and adds only a `HostName`/`User` alias; user, sudo, OS and Windows handling are unchanged. Onboarding READMEs updated.

Tested: the identity path and the no-identity error against an unreachable test address (no side effects: `known_hosts` and `~/.ssh/config` unchanged). Not tested end to end against a fresh host.

---

## [v1.15.0] - 2026-11-09

### Added
- SSHTars devices sign only as themselves. `scripts/proton-pass/ssh-agent-start.sh --device <name>` serves the Proton vault `SSH <name>` (one key titled `SSHTars device identity`) on `~/.ssh/sshtars-<name>.sock`; the user unit `scripts/proton-pass/systemd/proton-pass-ssh-agent-device@.service` runs one per device on hailmary (`tars-iphone2`, `tars-ipad`). No HOMELAB fallback in device mode.

### Changed
- `scripts/sshtars/broker`: the `agent` request now pipes to the device's own socket (`~/.ssh/sshtars-<device>.sock`) instead of hailmary's HOMELAB agent, refuses a device name outside `a-z 0-9 -`, and logs an error when that device's agent is not running. Before this, every device signed with the one shared `tars-iphone` key from HOMELAB. Same change in the sshtars-ios repo `tools/broker/`.
- `scripts/sshtars/catalog.py`: docstring for the new key naming (the catalog's `key:` is now `SSHTars device identity`).
- `scripts/certbot/certbot-renew.sh` (canary) and `hooks/deploy_to_unifi.sh`: pin `~/.ssh/identity.pub` (hailmary's own Proton identity key) instead of `~/.ssh/id_ed25519.pub`, for hailmary's switch to its own vault.

Tested, 2026-11-09: both device agents list exactly one key; each device key logs in to all 9 reachable catalog hosts (tars, rocky, hailmary, kipp, endurance, trainerroad, router, proxmox-prod-6s, nvr-prod-2) through the device's socket. Not tested: the app on the devices (needs a catalog sync by the owner); gargantua (offline).

---

## [v1.14.0] - 2026-11-09

### Changed
- `scripts/proton-pass/ssh-agent-start.sh`: the SSH agent now serves **only the host's own key**, from the Proton vault `SSH <short hostname>` (one key, `<host> SSH identity`), instead of all ~21 keys in HOMELAB. Owner rule (2026-10-09): each host signs only as itself; before this, any host could sign as any other, and some did (endurance and murph pinned other hosts' keys).
  - Vault choice: per-host override `~/.config/proton-pass/ssh-agent-vault`, else `SSH <host>`, else HOMELAB with a syslog warning (case and gargantua until they are migrated).
  - Each host's PAT has viewer access to its own SSH vault only.
  - hailmary keeps HOMELAB through the override until the SSHTars iPhone/iPad keys get their own agents.
- Each host's `~/.ssh/config` (not in this repo) now pins only `~/.ssh/identity.pub` under `Host *`; every per-target `IdentityFile` was removed.

### Added
- `scripts/proton-pass/README.md`: the identity model, how the agent picks its vault, how to add a host.

Tested, 2026-11-09:
- Temporary agent per host on its own vault, logins pinned to the new key: full mesh of tars, hailmary, rocky, endurance, murph, kipp, trainerroad (42/42); tars to 15 infra and mesh targets (router, Proxmox 1s/4s/6s, PDM, Home Assistant, three Windows hosts); hailmary to the router (certbot).
- After the switch, through the real agent and config: tars 15/15; rocky, murph, endurance, kipp, trainerroad 6/6 each; `ssh-add -l` shows one key on each.

Not tested: case and gargantua (offline); hailmary (override until the SSHTars change).

---

## [v1.13.0] - 2026-11-09

### Added
- `scripts/hermes-vault`: Hermes on endurance can now **read** the owner's homelab docs in the Obsidian vault (`IT/github/adastra/Homelab/`), read-only (owner's choice, 2026-11-09). Before this, Hermes in Open WebUI could not see them and suggested mounting or cloning the vault, which doesn't fit (the vault lives in CouchDB on hailmary).
  - `vaultgate.py`: `IT/github/adastra/Homelab/` added to the read roots (`list`, `get`), up to 12 path parts deep (the deepest note has 10). Writing is still only allowed under `Career/Courses/`, create-only.
  - `update-gate.sh` (new): on hailmary, `sudo ~/scripts/hermes-vault/update-gate.sh` installs only the gate program, keeps the old one as `vaultgate.py.prev`, and self-tests (a Homelab write must be refused; a real Homelab `list`).
  - The Hermes skill that uses it, `devops/homelab-notes`, lives in the hermes-config repo.

Tested: 51 gate tests pass (13 new), and all 296 real Homelab note paths pass the gate's path rules. The note sizes fit the gate's 512 KiB output cap (the Findings Backlog is 255 KiB).

Live, 2026-11-09:
- The owner ran `update-gate.sh` on hailmary. The self-test refused a Homelab write and listed `Homelab/infra/`.
- From Hermes' container, `list` and `get` work; the Findings Backlog came back whole (260,622 bytes). A Homelab `create` and a `Finances/` read were refused.
- A real Hermes chat ("what revision is my Honcho note?") picked the skill without being told and answered rev 10 / 2026-11-08 12:25, which matches the vault. The test chat was then deleted from Hermes and from Honcho.

Not tested: Discord, and Open WebUI after this change. Both use the same Hermes and skills.

## [v1.12.0] - 2026-11-09

### Changed
- Hyprland on tars: back to one global workspace numbering, as before Omarchy 4.5.0 (owner's choice). The ultrawide has 1-8, the Dell has 9, and numbers no longer change when a monitor turns off. Omarchy 4.5.0's per-monitor workspaces gave the Dell 11-20 and renumbered a monitor's workspaces onto the other screen while it was off, putting them back when it returned. This replaces the v1.11.2 "Super + 9 = Dell" keys.
  - `.config/hypr/monitors.lua`: `o.workspaces.reconcile` is a no-op, which switches off Omarchy's re-sorting on Hyprland start, config reload and monitor add/remove. The rule "workspace 9 on the Dell, default" is back.
  - `.config/hypr/bindings.lua`: `SUPER (+ SHIFT / + SHIFT + ALT) + 1-0` go to the plain workspaces 1-10 again, and `SUPER + SHIFT + ALT + arrows` move a workspace to another monitor without renumbering it (`o.workspace_to_monitor`).
  - `.config/omarchy/plugins/ecloaiza.workspaces/`: a clone of the bar's `omarchy.workspaces` widget (`omarchy plugin clone`, and the bar in `~/.config/omarchy/shell.json` switched to it). Every bar shows the same global numbers and a click goes to the plain workspace.
  - After every Omarchy update, check that `/usr/share/omarchy/default/hypr/monitor-workspaces.lua` still exposes `o.workspaces.reconcile`, and that the stock widget hasn't gained fixes worth copying.

Tested: `hyprctl reload` with no config errors, and each workspace key is bound once. The Dell stayed on workspace 9 through a config reload, which it would not have done with Omarchy's re-sorting on. After a shell restart both bars show `1 2 3 4 5 7 9`. Not tested: pressing the keys (simulated key presses with `wtype` don't trigger Hyprland key binds), turning the monitors off and on, and a fresh login. The shell log warning "Handler was registered but will not be used ... target omarchy.workspaces" (one per extra screen) also comes from the stock widget; it is not from this change.

## [v1.11.2] - 2026-11-09

### Fixed
- Hyprland on tars: the Dell U2719DX was no longer "workspace 9". Omarchy 4.5.0 (installed 2026-11-08) gave every monitor its own workspaces 1-10 (`/usr/share/omarchy/default/hypr/monitor-workspaces.lua`, no switch to turn it off): the ultrawide keeps ids 1-10, the Dell gets 11-20 and its bar shows them as 1-10. It re-applies that at every Hyprland start, config reload and monitor change, so a reboot doesn't undo it.
  - `.config/hypr/bindings.lua`: `SUPER + 9` focuses the Dell, `SUPER + SHIFT + 9` sends the active window to the workspace the Dell shows (and follows), `SUPER + SHIFT + ALT + 9` does the same without following. The Dell is found by make/model/serial, not by connector.
  - `.config/hypr/monitors.lua`: removed the old rule pinning workspace 9 to the Dell as its default (it fought Omarchy's per-monitor model); workspaces 1-8 stay pinned to the ultrawide.

Tested: `hyprctl reload` with no config errors; the three binds are registered; `hyprctl dispatch 'o.dell_focus()'` moved focus to the Dell. Not tested: the two move-window keys (they would have moved one of the owner's windows), and a fresh login.

## [v1.11.1] - 2026-11-08

### Fixed
- `scripts/checkmk-local/gitlab_runner` (endurance): the CheckMK service "GitLab runner" went WARN ("config mode ?") after v1.11.0, because it still read `~/.gitlab-runner/config.toml`, which no longer exists. It now checks the RAM config `/run/user/<uid>/gitlab-runner/config.toml` (must be mode 600) and warns if a token file shows up on disk again.

Tested: run by hand on endurance after installing it to `/usr/lib/check_mk_agent/local/`: `0 "GitLab runner" ... RAM config mode 600`. Not tested: the WARN paths (no config, token file on disk).

## [v1.11.0] - 2026-11-08

### Changed
- Every other GitLab runner now keeps its token only in Proton Pass, like the deploy runners since v1.10.0. Each token was reset through the GitLab API straight into its Proton item (never printed); the old on-disk configs were shredded.
  - **tars (10) and endurance (11)** use `gitlab-runner-proton.service`; tars's old `gitlab-runner-tars.service` is disabled.
  - **kipp (3)** gets the macOS twin `scripts/gitlab-runner/gitlab-runner-proton-macos.sh` and the LaunchAgent `com.elikesbikes.gitlab-runner-proton.plist`: the PAT comes from kipp's no-TPM file and the config sits on an 8 MB RAM disk at `~/.gitlab-runner-ram/mnt`. The token is not passed through the environment, because shell jobs inherit it.
  - **Docker runners rocky-docker (6) and hailmary's homelab-docker-runner (1)**: new `scripts/gitlab-runner/gitlab-runner-docker-proton.sh` / `.service` pipe the config (templates `docker-rocky.toml`, `docker-hailmary.toml`, placeholder `@TOKEN@`) into the container's tmpfs `/etc/gitlab-runner` through `docker exec`, again after every container start (`docker events`). The compose files (tutorials `gitlab-runner`, `gitlab`) mount the tmpfs instead of a volume or `./runner-config`.
- `PIPELINE.md` (new section "The other homelab runners") and README: no runner token on disk anywhere.

Tested: tars, endurance, kipp and rocky-docker online in GitLab with no token in any file; hailmary's runner 1 checked after this push (result in the vault GitLab note). Not tested: a real job on kipp (iOS build), on tars, or on either Docker runner.

## [v1.10.1] - 2026-11-08

### Fixed
- `scripts/checkmk-local/honcho_queue` (endurance): the CheckMK check "Honcho API" was CRIT ("not answering (ERR HTTPError)") since Honcho's login was turned on (2026-11-08 ~07:50), because it read the queue without a key (401), and it added about two "No access token" errors a minute to Honcho's log. It now makes a 60-second workspace key inside the `honcho-api` container with Honcho's own `create_jwt` and the container's `AUTH_JWT_SECRET`; the secret never leaves the container and no key is stored.

Tested: shell syntax; run by hand on endurance it prints `0 "Honcho memory queue" pending=6 ... completed=11` instead of the CRIT line; installed copy runs the same. Not tested: the next CheckMK service discovery/check cycle on the CheckMK server (owner can watch the service turn OK).

Tag note: the `v1.10.1` tag was created later (2026-11-08 ~12:40, owner's choice), on the commit that finalises this note, so it also contains the gitlab-runner Proton work committed in between (`1ea0b7d`..`a4d03f6`, `scripts/gitlab-runner/`). That work is not described here; it gets its own entry when it is released.

## [v1.10.0] - 2026-11-08

### Changed
- rocky and hailmary runners (`rocky-shell` 8, `hailmary-shell` 9) now start like murph's: `gitlab-runner-proton.service` reads the token from Proton Pass (`gitlab-runner token - rocky` / `- hailmary`) and keeps `config.toml` in RAM. Both tokens were reset through the GitLab API straight into Proton (never printed), so the old on-disk tokens no longer work; the old `~/.gitlab-runner/config.toml` files were shredded. On rocky this also ends the double runner (`gitlab-runner.service` + `gitlab-runner-shell.service` on one config); both old units are disabled.
- `PIPELINE.md`, README and the script header: no runner token on disk on any deploy host.

Tested: both runners online in GitLab with their config only in `/run/user/1000/gitlab-runner/`; no `glrt-` token in any `.toml` under `~` on either host. This push's pipeline is the end-to-end check on all three hosts.

---

## [v1.9.3] - 2026-11-08

### Changed
- `PIPELINE.md`: murph's runner now also serves adastra (adastra `.gitlab-ci.yml` gained `deploy-murph`, commit `6da0e73`).

Tested: adastra pipeline 2174 green on rocky, hailmary and murph; all three checkouts at `6da0e73` and clean.

---

## [v1.9.2] - 2026-11-08

### Changed
- murph's runner (`murph-shell`, id 12) is locked to this project and runs protected branches only. `PIPELINE.md` documents this and adds it to the new-host steps.

Tested: this push's `deploy-murph` job is the check that the locked, protected-only runner still picks up `main`.

---

## [v1.9.1] - 2026-11-08

### Fixed
- `scripts/gitlab-runner/gitlab-runner-proton.service`: stops the runner with SIGQUIT (graceful: a running job may finish, up to 5 min) instead of SIGTERM, which made the runner log "forceful shutdown" warnings. The runner config also sets `request_concurrency = 2`, which removes the "long polling issues" warning at start.

Tested: on murph, a service restart now does a graceful shutdown (no "forceful shutdown" line) and logs no long-polling warning. The runner still prints its own WARNING-level lines for any stop ("received stop signal", "Starting graceful shutdown") and for user mode ("Running in user-mode"), which rocky also logs (its runner is a user service too).

---

## [v1.9.0] - 2026-11-08

### Added
- Pipeline: `deploy-murph` job. murph (sandbox) now gets every push to `main` like rocky and hailmary, run by its own runner `murph-shell` (id 12, tags `shell,murph`).
- `scripts/gitlab-runner/gitlab-runner-proton.sh` + `.service`: a GitLab Runner for hosts that may keep no secret on disk. At start it unseals the host's TPM PAT, reads the runner token from Proton Pass (`gitlab-runner token - <host>`), writes `config.toml` to `$XDG_RUNTIME_DIR` (RAM), logs pass-cli out and starts the runner.

### Changed
- `PIPELINE.md` and README §5 rewritten to match the real pipeline (a runner on each deploy host, no SSH). The old text described an SSH deploy key and retired hosts.

Tested: CI lint valid. On murph the runner comes online with no token in any file on disk, and job 7097 passed. The first run (job 7096) had failed because `~/.bash_logout` runs `clear_console`; murph's copy now has the same interactive-only guard as rocky. The v1.9.0 push itself is the end-to-end test (see the vault note `infra/murph`).

---

## [v1.8.0] - 2026-11-08

### Added
- `scripts/hermes-secrets/hermes-secrets.sh`: helper that Hermes (v0.23+) runs at start through its `command` secret source (`secrets.command` in `~/.hermes/config.yaml`). It fetches `HONCHO_API_KEY` from Proton Pass item `honcho - API key - <host>` with the host's own TPM-sealed PAT (`pp_load`) and prints it as `KEY=VALUE` on stdout; its log lines go to stderr, which Hermes discards. No key in any file. First host: case (Hermes sync stage C3). README in the folder.

Tested on case (2026-11-08): the helper exits 0 in 1.8 s and prints one line, `HONCHO_API_KEY=` plus a 136-character value (checked by name and length only); `hermes memory status` reports `Command helper: applied 1 secret`; a one-shot chat opened a Honcho session on endurance and `honcho_search` returned shared memory; from endurance the session showed 2 messages (peers emmanuel, hermes) and was deleted. Not tested: tars (later stage), a start away from home (Proton unreachable: the 7-day cache applies; Honcho unreachable: 5 s timeout in `honcho.json`).

## [v1.7.1] - 2026-11-08

### Changed
- `.bash/aliases.sh` now holds only aliases. The functions that lived there (`claude`, `cc`, `claudepower`, `claudepowerlocal`, `codexpower`, `hermescli`) moved unchanged to `.bash/functions.sh`, under "Claude / Codex / Hermes launchers".
- `upgraderustdesk` is now a function instead of an alias. It stops with an error when apt is missing (it is for Ubuntu/Debian hosts) or when GitHub returns no .deb link. It downloads to a `mktemp` file instead of a fixed `/tmp/rustdesk.deb` and deletes the file afterwards.

Tested: shell syntax. In a clean shell, `declare -f` of the six moved functions is identical before and after, and all of them plus `upgraderustdesk` and `gpull_force` load from `~/.bashrc`. On tars, `upgraderustdesk` stops with the apt error. Not tested: a real RustDesk install on an Ubuntu host.

---

## [v1.7.0] - 2026-11-08

### Changed
- `.bash/functions.sh`: new `gpull_force` function, an easier-to-remember name next to `gpull`. It makes the current branch match origin exactly (`git fetch --all`, `git reset --hard origin/<branch>`, `git pull`), so local commits and uncommitted changes to tracked files are lost; untracked files stay. It refuses to run outside a git repo or on a detached HEAD.
- `.bash/aliases.sh`: removed the `repopullforce` alias (replaced by `gpull_force`).

Tested: shell syntax; on a throwaway repo, `gpull_force` dropped a local commit and an uncommitted edit, kept an untracked file, and refused outside a repo and on a detached HEAD.

---

## [v1.6.0] - 2026-11-08

### Added
- `scripts/proton-pass/git-credential-protonpass`: per-host git tokens, opt-in with `git config --global protonpass.hostItems true`. The helper then reads `<item> - <short hostname>` first (for example `gitlab.home.elikesbikes.com - git credential - murph`) and falls back to the shared item with a syslog warning (tag `git-credential-protonpass`) if the host item is missing. Hosts without the setting are unchanged (no extra Proton lookup). First user: murph.

Tested: shell syntax; tars unchanged (setting absent). murph: see the vault note for the GitLab push/fetch test.

---

## [v1.5.0] - 2026-11-08

### Added
- `scripts/claude/claude-proton`: starts Claude Code with the host's own `CLAUDE_CODE_OAUTH_TOKEN` from Proton Pass (item `claude - CLAUDE_CODE_OAUTH_TOKEN - <host>`, PAT from the TPM), so no Claude login is stored on disk. For no-secrets hosts such as the murph sandbox; enabled per host by linking it into `~/.local/bin`.
- `.bash/aliases.sh`: `claude()` function that uses `~/.local/bin/claude-proton` when the host has it and plain `claude` otherwise (no change on other hosts; `cc` and `claudepower` go through it too).

Tested: shell syntax; on tars `claude` still resolves to the normal binary. Not tested before release: a full murph start with the Proton token (the token item does not exist yet).

---

## [v1.4.0] - 2026-11-07

### Added
- `.hermes/plugins/herdr-app-status`: Hermes plugin that reports Hermes's turn status to herdr-app (OSC 7501) so Hermes shows in its Agents list; linked by `create-managed-symlinks.sh`.

---

## [v1.3.1] - 2026-11-07

### Fixed
- Hermes Light launcher: `--password-store=gnome-libsecret` so the sign-in token is saved in gnome-keyring on Hyprland (Electron did not detect it); desktop entry window class and category.

---

## [v1.3.0] - 2026-11-07

### Added
- `scripts/hermes-light/install-hermes-light.sh`: builds Hermes Light (the remote-only Hermes Desktop, no local agent) from source in a throwaway container and installs it under `$HOME` with a launcher and menu entry; turns on keyring encryption for the sign-in token before the first launch. See `scripts/hermes-light/README.md`.

---

## [v1.0.0] - 2025-12-20

### 🎉 Initial stable release

First production-ready release of the Linux Dotfiles Onboarding system.

### Added
- One-line bootstrap script for new hosts
- Idempotent dotfiles deployment using GNU Stow
- Interactive onboarding menu powered by `gum`
- Category-based installs:
  - `core` (apt baseline, Flatpak, SSH)
  - `cli` (Neovim, Starship, shell tooling)
  - `desktop` (Flatpak-first GUI apps)
  - `security` (Proton tooling)
- Verification scripts per category
- Uninstall support per category
- Dry-run support
- Per-category human-readable README files
- State tracking under `~/.local/state/onboarding`

### Changed
- Adopted Omakub-style installation patterns for Neovim and gum
- Standardized repository handling using modern `signed-by` keyrings
- Moved onboarding master logic into a dedicated `master` component
- Centralized destructive operations into bootstrap only

### Removed
- Legacy `apt-key` usage
- Implicit repository modifications outside of `core`
- Datto APT repository management (packages left intact intentionally)

### Fixed
- Path resolution issues when running via symlinks
- gum installation failures on brand-new Ubuntu systems
- Stow conflicts caused by pre-existing shell configuration
- Silent menu failures caused by unselected options

---

## Future releases

Planned areas for future versions (not yet implemented):
- Host profiles (laptop / server)
- CI / non-interactive mode
- Zsh parity
- Repository audit tooling
- Version pinning

