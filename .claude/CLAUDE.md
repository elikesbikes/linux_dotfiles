# Global Rules

## Identity

Always operate as user `ecloaiza` on all systems (GitLab, SSH, APIs). Never use `root`. When creating PATs, registering runners, or performing API operations, target `ecloaiza` — never `root`.

## Research Before Assertions

Do not assume how software behaves. Verify claims with source code, documentation, or testing before stating them as fact. If you cannot verify, say "I'm not sure" rather than stating it confidently. This is especially important when the assumption would drive architectural decisions.

**Every statement or claim must be validated before you make it (hard rule, 2026-10-02).** That includes negative claims: "it can't be done" or "I found no way" are claims too, and a search that finds nothing is not proof. Before saying something is impossible or doesn't exist, look beyond the core repo (plugins, catalogs, extensions, docs for the specific feature). Cite the evidence (file, doc line, command output) with the claim, or say plainly that it is not verified.

## Working Style — Status and Scope (user rules 2026-10-21, 2026-10-22)

**End every message with a status block**, separate from the progress narrative:
- **Me:** what I am doing now, or "idle, nothing running".
- **Waiting on you:** the exact word or action that unblocks me, or "nothing".
- **Your action items:** numbered, one line each, written as concrete steps (where to go, what to type or tap, what you should see), even if mentioned before.

**Guard against scope creep.** Work to the agreed plan. When the plan is complete, say so plainly ("the plan is complete") and stop.
- Anything I do that was not in the plan, I label as **"Outside the plan:"** before doing it, and do it only if the user agrees.
- Bugs and broken things found along the way are reported, not fixed: open a GitLab issue for each (see [Issues and Backlog](#issues-and-backlog--gitlab-user-rule-2026-11-18)) with date, host, what is wrong and evidence.
- Exception: a **show-stopper** (data loss risk, a security hole being exploited, production down, or something that blocks the plan itself). Then stop, say it is a show-stopper and why, and fix it first.

## Issues and Backlog — GitLab (user rule 2026-11-18)

Issues are kept in GitLab (`gitlab.home.elikesbikes.com`), never in a vault note, a markdown file or GitHub. This replaces the vault `Findings Backlog.md` (closed to new rows 2026-11-18, kept as an archive) and overrides any project CLAUDE.md line that still sends findings there.

- **Where:** the repo that owns the work. Run `issue repos` for the table: MCC → `mcc`; each iOS app → its own `*-ios` repo; Docker services → `tutorials`; dotfiles/shell/Claude settings → `linux_dotfiles`; Hermes → `hermes-config`; Home Assistant → `home-assistant` (issues only); no repo (hosts, UniFi, NAS, vault docs, skills) → `adastra`.
- **Two kinds:** `finding` (a bug or broken thing) and `feature` (the owner's backlog of things to build).
- **Fixed right away:** still gets an issue, so there is a record. In a code commit write `Closes #N`; otherwise `issue fixed <repo> "title" --commit <sha>`.
- **Not fixed now:** stays open. Found along the way and not in the plan → open it, do not fix it (show-stoppers excepted, see above).
- **Each issue says:** date found, host, what is wrong or wanted, evidence. Labels: `host:<name>`, `security`, `owner-action` when only the owner can do the next step. **No secrets** in a title or body.
- **How:** `~/scripts/gitlab/issue` (`open`, `fixed`, `close`, `note`, `list`); it uses the git credential helper and logs each write to syslog. Docs: `linux_dotfiles/scripts/gitlab/README.md`.
- **Report:** name the issues opened or closed (`repo#N`) in the Close-out.

## Definition of Done — every change, every project (user rule 2026-11-07)

The owner called the work sloppy: docs, versions, the vault and clean-up were being skipped while the code shipped. A change is not done, and must not be reported as done, until each item below is handled (or is plainly not applicable, and the report says why). Check the list before committing and again before the final report. A project's CLAUDE.md can add specifics (the iOS apps' list is in each repo).

1. **Version.** Every push of an app or tool gets a new version, by change type (semver): new user-visible feature → minor; fixes only (bugs, warnings, docs, refactors) → patch. It goes in the same commit as the change, with whatever the project's build-number scheme needs (iOS: `build-base`).
2. **No warnings.** A clean build's full, unfiltered log has zero warnings, build-tool warnings included (Xcode's App Intents step, asset catalogs, linkers, bundlers): if the IDE shows it, it counts. Warnings are fixed, never muted or explained away.
3. **Repo docs in the same commit.** README and the project's docs describe what changed, how to use it, what was tested and what wasn't; CLAUDE.md when a rule or gotcha changed.
4. **Obsidian vault** (CouchDB only, see below): the project/service/infra doc gets the change (commit, version, tests). Bugs found or fixed are GitLab issues, not vault rows (see Issues and Backlog). Every host's note the change touches, not just one (a change on rocky and hailmary updates both `services/<name> (rocky).md`-style notes and both `infra/` notes). A secret created, rotated or deleted also updates `security/Proton Pass Secrets.md` and the service's `secrets_management` field. Docs with `revision:`/`updated:` frontmatter get both bumped and a history row (repo docs too).
5. **Clean up** everything the work created: test and demo servers, screenshots, scratch builds and DerivedData copies, test settings written into simulators or apps, temp files on hosts, analysis sessions. Anything deliberately left running is named in the report. Also (added 2026-11-07 after a session left all of these behind): the session scratchpad; `/tmp` and `/dev/shm` on every host touched; helper scripts copied to a host; rollback backups once the change is verified (shredded when they hold a secret); browser tabs Claude opened; a **superseded secret's old Proton Pass item is deleted**, not kept (no stale records).
6. **Memory** updated when something non-obvious was learned; stale memories corrected.
7. **Report** states the version, what was tested and what wasn't, and a **Close-out:** line naming each item above as done (where) or not applicable (why), then the status block. An item that can't be done yet (waiting on a deploy) stays in "Waiting on you"/"Your action items" until it is.

## Git — No Manual Commands

Never run `git add`, `git commit`, `git push`, or any manual git commands. Claude Code hooks handle commits and pushes automatically after file edits. For manual triggers, use the `gacp_*` shell functions:

- `gacp_adastra "message"` — commit + push adastra repo + sync to Obsidian
- `gacp_dotfiles "message"` — commit + push linux_dotfiles repo
- **Worktree repos (mcc) land through GitLab merge requests (owner rule 2026-11-20).** `gacp_worktree_done "message"` pushes the branch and opens an MR (a session may run it; it deploys nothing); only the owner merges (the **Merge** button, or `gacp_worktree_merge` / `mr merge` in their own shell), which deploys like a push to `main`. Never run either merge command for mcc; `block-owner-merge.sh` refuses them.
- **Branch repos (iOS apps, reviere, groceries; owner rule 2026-11-22).** One session, plain branch: `gacp_branch <name>` → edit → `gacp_branch_done "message"` (opens the MR) → `gacp_branch_merge` (waits for green, merges, back to main). **A session may merge in these repos** (the `mr` tool's `SESSION_MERGE` allowlist); the merge deploys (iOS: TestFlight; web: rocky). Never edit them on `main` (`require-branch.sh`, all 13 since 2026-11-23), never use their `gacp_<app>` direct push. `gacp_branch_done` bumps a committed iOS build number once per MR; a version change is still set by hand per the repo's rule.
- mcc's `gacp_worktree_done --direct` is the owner-only hotfix push. Repos whose hooks auto-push every edit (linux_dotfiles, hermes-config, adastra) keep pushing to `main`.

## Pipeline Workflow

Standard CI/CD flow for all projects:

- **Docker/web:** tars (edit) → rocky (dev, auto-deploy) → hailmary (prod, manual deploy)
- **iOS/Xcode:** tars (edit) → kipp (macOS build/test)

## Active Hosts

Live hosts: **tars** (desktop/sandbox), **rocky** (dev), **hailmary** (prod), **kipp** (macOS/iOS), **endurance** (Hermes agent host, VM on proxmox-prod-1 — back in service 2026-10-02; details in `IT/github/adastra/Homelab/infra/endurance.md`), **gargantua** (owner's test laptop, 192.168.5.109 — back in service 2026-10-09; details in `IT/github/adastra/Homelab/infra/gargantua.md`), and **case** (owner's ThinkPad X1 Yoga laptop on Omarchy, sandbox/personal, often remote over Tailscale; details in `IT/github/adastra/Homelab/infra/case.md`).

Retired hostnames: `ranger0`, `ranger1`, `docker-prod-1/2/3`, `proxmox-prod-2`/`proxmox-prod-2s`, `proxmox-prod-3`/`proxmox-prod-3i` (unracked 2026-12-08; proxmox-prod-1 is a standalone node). A live machine may reuse a retired hostname — do not assume a successful SSH means the original host is still in service. If a doc or skill references a retired host, treat it as stale. (The *old* physical `endurance` is retired; the name now belongs to the new Hermes VM.) (`gargantua`'s old dev role moved to rocky; the name now belongs to the owner's test laptop.) (The *old* `case` install is retired; the name now belongs to the owner's live ThinkPad.)

## Network Infrastructure

- **UniFi Router** — 192.168.5.1, SSH via RSA key in Proton Pass HOMELAB vault
- **Domain** — `home.elikesbikes.com` (internal DNS via UniFi)
- **GitLab** — `gitlab.home.elikesbikes.com` (self-hosted, user: ecloaiza)
- **GitHub** — user: elikesbikes

## Environment Tiers

| Tier | Host | Traefik Dashboard | Authelia | Purpose |
|------|------|-------------------|----------|---------|
| **Production** | hailmary | proxy-hailmary.home.elikesbikes.com | auth-hailmary.home.elikesbikes.com | Prod services, external-facing proxied hosts |
| **Development** | rocky | proxy-rocky.home.elikesbikes.com | auth-rocky.home.elikesbikes.com | Service development and testing |
| **Sandbox** | tars | — | — | Experimental Docker work, throwaway setups |

## Directory Layout

| Path | Purpose |
|------|---------|
| `~/devops/` | Main development workspace |
| `~/devops/docker/` | All Docker project directories (n8n, traefik, authelia, graylog, ansible, restic, etc.) |
| `~/devops/github/adastra/` | Homelab documentation repo (GitLab only) |
| `~/devops/github/linux_dotfiles/` | Dotfiles repo (GitHub + GitLab) |
| `~/devops/projects/` | Standalone project directories (domain-search, missioncontrol, reviere, etc.) |
| `~/scripts/<topic>/` | Custom scripts (certbot, proton-pass, etc.) |
| `~/.secrets/` | Secrets only (PAT, cloudflare.ini, etc.) |
| `~/.claude/skills` | Symlink → `~/devops/github/adastra/AI/skills/` |

## MCP Servers (Claude Code)

Registered in `~/.claude/settings.json` — check there for the current list and connection details.

## Obsidian Vault

- **Path:** `~/Documents/Obsidian/Loaiza/` — NEVER read or write locally
- **All access via CouchDB on hailmary:** `ssh hailmary "cd /home/ecloaiza/devops/projects/mcc && python3 tools/vault_fetch.py --get|--put|--list '<path>'"`
- **Sync:** Self-hosted LiveSync via CouchDB on hailmary
- **Homelab views:** `IT/github/adastra/Homelab/` — IPAM, services, projects, infra databases

## Adastra Repo — CouchDB Only

Never edit files in `~/devops/github/adastra/` directly. All changes to adastra content must go through CouchDB using `vault_fetch.py --put` on hailmary. The Obsidian vault is the source of truth; local edits bypass sync and cause conflicts.

**Documentation updates are mandatory.** When work changes infrastructure, services, or projects, update the corresponding markdown docs via CouchDB before considering the task complete. At minimum, keep these current:

- `IT/github/adastra/Homelab/services/` — one doc per service (Docker container, app, or platform)
- `IT/github/adastra/Homelab/projects/` — one doc per project (initiative, migration, buildout)
- `IT/github/adastra/Homelab/infra/` — one doc per host or infrastructure device

Read the existing doc first (`--get`) to match its frontmatter and structure, then `--put` the updated version. If no doc exists yet, create one following the conventions of its sibling files.

## Security / Secrets Management

**HARD RULE (2026-10-02): NEVER store credentials in `.env` files** (or compose env files, shell rc files, or any plaintext on disk). Secrets come from Proton Pass at runtime (`start.sh` pattern below). The only exception is the Proton Pass PAT itself, and even that must be sealed to the vTPM/TPM (handle `0x81010001`), with a plaintext `~/.secrets/proton-pass-pat` only as a last-resort fallback where no TPM exists. When touching any service, migrate existing `.env` secrets to Proton Pass.

**HARD RULE (2026-10-02): NEVER share a PAT between hosts. Every host gets its OWN PAT** (and its own per-user PAT where the host has multiple users), named for the host/user, so every Proton Pass access is traceable by host and, when available, by user. Never copy or reuse another host's PAT (including the TARS one) — create a new one and seal it to that host's vTPM.

**Logging requirement (2026-10-02): every host must ship full syslog to Graylog** (hailmary), so PAT use and all other activity is auditable by host. See the Graylog syslog setup.

### Proton Pass

- **Full documentation:** Obsidian vault at `IT/github/adastra/Homelab/Proton Pass Secrets.md`
- **Per-service status:** `secrets_management` field in each service doc at `IT/github/adastra/Homelab/services/`
- **Vaults:** Emmanuel Vault (personal), Family, Escuincles, Career, HOMELAB
- **SSH Agent:** systemd service, 7 keys in HOMELAB vault, socket at `~/.ssh/proton-pass-agent.sock`
- **PAT:** stored at `~/.secrets/proton-pass-pat` (or TPM-sealed at handle `0x81010001`)
- **Git credentials:** `~/scripts/proton-pass/git-credential-protonpass` handles github.com + gitlab.home.elikesbikes.com
- **Docker secrets:** `start.sh` per service — PAT login → `pass-cli item view` → export → docker compose

**Rule:** When migrating a service to Proton Pass, update BOTH:
1. The service's doc in the vault (`secrets_management` field) — this is the source of truth for what uses what
2. The Proton Pass Secrets doc in the vault (`IT/github/adastra/Homelab/Proton Pass Secrets.md`) — if the process/gotchas change

### TPM-Sealed PAT

All hosts use TPM handle `0x81010001` to seal the Proton Pass PAT.

### Certbot / TLS

- **Scripts:** `~/scripts/certbot/` (hooks only)
- **State (keys, ACME account, renewal conf):** `~/.secrets/certbot/config` — never in the public dotfiles repo (moved out 2026-10-09)
- **Cloudflare token:** `~/.secrets/certbot/cloudflare.ini`
- **Target:** `router.home.elikesbikes.com` (UniFi router), DNS-01 via Cloudflare
- **Deploy hook:** copies cert to router via SSH agent (not automated, manual renewal)

## Key Bash Functions & Aliases

Defined in `~/devops/github/linux_dotfiles/.bash/`:

- `gacp_adastra` — commit/push adastra + sync to Obsidian
- `gacp_dotfiles` — commit/push linux_dotfiles, optional `--tag`
- `syncn` — rsync + unison sync of `~/devops/github/` markdown to Obsidian
- `claudepower` — launches Claude in auto-mode from `~/devops/ubuntu`
- `claudedocker` / `claudemddocker` — symlinks CLAUDE.md for Docker projects

## Omarchy (Arch Desktop Shell)

- **Shell config:** `~/.config/omarchy/shell.json` (bar layout), `shell.toml` (sizing/theme)
- **Custom plugins:** `~/.config/omarchy/plugins/ecloaiza.*` — tray, pomodoro, proton-drive, zone, blueiris, gitlab (pipelines, waiting jobs, merge requests; helper `~/scripts/gitlab/gitlab-bar`), repos (favourite checkouts in sync or not, per computer; helper `~/scripts/gitlab/repos-bar`)
- **Plugin sync:** bidirectional rsync between tars and case
- **Plugin edits:** require full shell restart (`omarchy restart shell`)
- **Bar toggle:** `~/.local/state/omarchy/toggles/bar-off` hides bar (persists across reboots)

## App Theme — Interstellar (ALWAYS)

**Every app I build (iOS, web, watchOS, anything with a UI) uses my "Interstellar console" theme.** Don't invent a new look or ask which theme to use.

- **Canonical sources:** iOS `~/devops/projects/ios/cooper/Shared/ThemeColors.swift` + `Cooper/Theme.swift` (refined, wins on conflicts); web `~/devops/projects/mcc/runner/cooper/src/style.css` (`:root`); rules in `~/devops/projects/mcc/docs/UX.md`.
- **Colors:** bg `#06080b` · panel `#161a21` · raised `#212731` · border `#2b313b` · accent amber `#f0a23b` (dim `#b87723`) · data `#9fc4e8` · teal `#5fb3a1` · text `#e6e8ec` · muted `#8a909c` · ok `#5fb37a` · warn = accent · alert `#d9534f`.
- **Type:** Inter for prose; IBM Plex Mono (iOS `.monospaced`) uppercase + wide tracking for labels, data, tabs, badges; amber mono card titles and wordmark.
- **Rules:** dark only, amber tint; surface ladder bg → panel → raised (no 4th shade); faint fixed amber/blue radial glows on web body; translucent blurred sticky nav; loading, empty and failed states look different.
