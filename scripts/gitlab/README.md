# scripts/gitlab

| Script | What it does |
|---|---|
| `issue` | Open, close, note and list GitLab issues the same way from every session and host |
| `mr` | Open, check or (owner only) merge the merge request for a branch (used by `gacp_worktree_done` / `gacp_worktree_merge`) |
| `gitlab-bar` | Feed and actions for the Omarchy bar widget `ecloaiza.gitlab` (pipelines, waiting jobs, merge requests) |
| `repos-bar` | Feed for the Omarchy bar widget `ecloaiza.repos` (this computer's favourite checkouts: in sync or not) |
| `refresh-gitlab-rocky.sh` | Refresh the GitLab dev replica on rocky from prod on hailmary (see the script header) |

## issue

Issues are kept in GitLab, in the repo that owns the work (owner rule 2026-11-18, in
`.claude/CLAUDE.md` "Issues and Backlog"). Two kinds: `finding` (a bug or broken thing) and `feature`
(the backlog). A bug fixed on the spot still gets an issue, opened and closed by the fix.

```bash
issue repos                                         # where things go
issue open mcc "title" --host hailmary --body "..." # a finding (add --feature for the backlog)
issue open adastra "title" --body - < notes.md      # body from stdin
issue fixed mcc "title" --commit de47fbd            # fixed at once: opened and closed together
issue close mcc 12 --note "fixed by abc1234"
issue note mcc 12 "more evidence"
issue list                                          # open issues in every repo
issue list cooper-ios --label feature --all
```

In a commit message, `Closes #12` closes the issue when the commit reaches `main` (proved with
mcc#2 and de47fbd, 2026-11-18).

- **Token:** the GitLab credential helper (`git credential fill`), the same one git uses; nothing is
  stored by the script.
- **Labels** (in every live project): `finding`, `feature`, `security`, `owner-action`, `migrated`,
  `host:tars|rocky|hailmary|kipp|endurance|gargantua`. `--host` refuses a name outside that list.
- **Audit:** every write logs one syslog line, tag `gitlab-issue`
  (`action=open repo=mcc iid=4 outcome=ok`), which the host ships to Graylog.
- **Privacy:** `linux_dotfiles` is public, so its issues are set to members only (checked
  2026-11-18: anonymous list returns `[]` while one issue exists). Never put a secret in a title or
  body.

**Tested on tars 2026-11-18:** `repos`, `list` (one repo, all repos, `--closed`), `open`, the unknown
`--host` refusal, the syslog line. **Not tested:** `fixed`, `close`, `note` (first real use will),
and running it on rocky, hailmary, kipp or endurance.

## mr

Used by `gacp_worktree_done` (v1.19.0), which pushes the worktree branch and then calls it. Run it
inside the checkout; the project comes from `origin`, which must be on this GitLab.

```bash
mr open wt/my-task "Short title"   # opens the MR into main, or refreshes the open one; prints the URL
mr status wt/my-task               # "merged <url>" (exit 0), or opened / closed / none (exit 1)
mr merge wt/my-task                # OWNER ONLY: merge the open MR (deploys); y/N on your terminal
```

The description lists the branch's commits and repeats every `Closes #N` / `Fixes #N` from their
messages, so the issues close when the MR is merged. Same token and audit as `issue` (syslog tag
`gitlab-mr`). The title is cut to its first line and 255 characters.

### Merging from the terminal (v1.20.0)

Only the owner merges, because a merge into main deploys (mcc: straight to rocky). Two ways, same
result: click **Merge** in GitLab, or, inside the worktree in your own shell:

```bash
gacp_worktree_merge     # mr merge for this worktree's branch, then gacp_worktree_done cleans up
```

`mr merge` refuses unless GitLab calls the MR mergeable (tests green, no conflicts, not a draft),
prints the title, link, pipeline and commits, and asks y/N. It needs a terminal, has no flag to skip
the question, and pins the merge to the commit it showed (a push in between makes GitLab refuse).
`gacp_worktree_merge` also refuses when the worktree has uncommitted edits or commits GitLab does not
have yet. Each merge is logged (`MR_MERGED`, tag `gitlab-mr`; `WORKTREE_MERGED`, tag `gacp`).

Claude sessions cannot run either: `~/.claude/hooks/block-owner-merge.sh` (registered in
`.claude/settings.json`) refuses any Bash command naming `gacp_worktree_merge`, `mr merge`,
`glab mr merge` or an API `merge_requests/<n>/merge` call. Tests:
`bash ~/.claude/hooks/test-block-owner-merge.sh`.

### Branch repos: iOS apps, reviere, groceries (v1.21.0, linux_dotfiles#29)

One session at a time, so a plain branch `br/<name>` in the normal checkout instead of a worktree:

```bash
gacp_branch fix-login            # switch to br/fix-login, made from the latest origin/main
gacp_branch_done "1.9.2: msg"    # commit, merge main in, push, open/refresh the MR (deploys nothing)
gacp_branch_merge                # mr merge --wait: waits for a green pipeline, merges, back to main, branch deleted
```

**Who merges.** Owner, 2026-11-22: in these repos a Claude session may merge its own MR. `mr merge`
without a terminal merges only the projects in its `SESSION_MERGE` allowlist (the 11 iOS repos,
`reviere`, `groceries`); everything else, mcc above all, still needs the owner on a terminal or the
Merge button. `block-owner-merge.sh` lets `gacp_branch_merge` and `mr merge [--wait] br/<name>` through
and still blocks `gacp_worktree_merge`, `mr merge` of any other branch, `glab mr merge` and API merges.
Each merge logs `MR_MERGED ... by=session|owner-terminal`.

**Guard.** `~/.claude/hooks/require-branch.sh` (Edit/Write/NotebookEdit) refuses a Claude edit while a
listed repo is on `main`; repos are added to its `REPOS` list as they move over, and their auto-commit
hook (which pushed `main`, i.e. TestFlight, on every edit) is removed from `.claude/settings.json` at
the same time (all 13 since 2026-11-23). Owner override: launch Claude with `GACP_ALLOW_MAIN=1`.

**iOS build numbers.** Apps with a committed build number (no `build-base` file) get `CURRENT_PROJECT_VERSION`
+1 from `gacp_branch_done`, once per MR, as a `build N` commit, when the branch still has main's exact version and
build lines. A branch that sets its own version or build is left alone; build-base apps (sshtars, ntfytars) are
CI's. Tested in a scratch repo: bump, no second bump on a rerun, hand-set version untouched, build-base untouched. Tests:
`bash ~/.claude/hooks/test-require-branch.sh`.

**Tested 2026-11-20:** `open` and `status` on mcc (pilot MR !1); a GitHub origin is refused with a
clear message. **Tested 2026-11-22:** hooks (30 + 5 cases); `mr merge` with no terminal refuses mcc
("owner-only") and reaches the MR lookup for sshtars-ios; `gacp_branch` and `gacp_branch_done` opened
reviere !1 and sshtars-ios !1. **Tested 2026-11-21:** the hook (21 cases: 11 blocked, 10 allowed); `mr merge`
refuses with no terminal. **Not tested yet:** a real merge with `gacp_worktree_merge` (the owner runs
the first one).

## gitlab-bar (v1.47.0, linux_dotfiles#81)

The helper behind the bar widget `ecloaiza.gitlab` (`.config/omarchy/plugins/ecloaiza.gitlab/`, see its README).

```bash
gitlab-bar once     # one JSON snapshot, read-only: running, waiting, mrs, recent
gitlab-bar watch    # what the widget runs: a JSON line per refresh, commands on stdin
```

- **running:** pipelines that are running or queued, in every project you are a member of.
- **waiting:** jobs waiting for a manual start in each project's newest pipeline on its default branch that a
  schedule did not start (older pipelines are superseded), up to 14 days old. `blocking` is false for an optional
  job (`allow_failure`), which the widget does not show since plugin 1.1.0.
- **recent (v1.51.0, linux_dotfiles#86):** for each project its newest pipeline that a schedule did not start, when
  it is finished; the 8 latest by `updated_at`, each with `status` as GitLab names it (`success`, `failed`...).
  Tested on tars 2026-12-29: `once` listed 8 projects, all `success`; the card on the live bar (screenshot). Not
  tested: a failed or canceled pipeline in the list (none existed).
- **mrs:** open merge requests; `mergeable` is GitLab's own verdict (tests green, no conflicts, not a draft).
- **Refresh:** every 120 s, every 20 s while a pipeline runs, and when the widget asks (card opened, right click).
- **Commands on stdin (the owner's clicks):** `refresh`, `play <project_id> <job_id>`,
  `merge <project_id> <mr_iid> <sha>`. `play` refuses a job that is no longer waiting. `merge` refuses unless the
  merge request is open, mergeable and still at `<sha>`, and removes the source branch the way `mr` does. The
  result is a desktop notification.
- **Token:** the credential helper, read once when `watch` starts and kept in memory (one Proton Pass read per
  shell start, not one per refresh).
- **Audit:** `JOB_PLAYED ... by=owner-bar` (tag `gitlab-bar`) and `MR_MERGED ... by=owner-bar` (tag `gitlab-mr`).
- **Claude sessions:** `block-owner-merge.sh` refuses a command that names `gitlab-bar` together with a
  `merge <number>` line. It does not cover `play`: starting a waiting job from a session is not blocked by a hook.

**Tested on tars 2026-12-29:** `once` against the live GitLab (22 projects, about 5 s including the token read);
`watch` under the Omarchy shell (the snapshot reached the widget); the hook tests.
**Not tested:** `play` and `merge` against GitLab (each would deploy for real; the owner's first click is the test),
a start with no token.
**Tested on trainerroad 2026-12-29:** `once` (its own token, about 7 s) and the widget with its card on the live bar
(screenshot, a brave-extensions pipeline shown as running).
**Tested on case 2026-12-29:** `once` (its own token; 6 waiting jobs, no merge requests) and the widget on the live
bar after `omarchy restart shell` (screenshot of the bar only; the card was not opened).

## repos-bar (v1.49.0, linux_dotfiles#82, #84)

The helper behind the bar widget `ecloaiza.repos` (`.config/omarchy/plugins/ecloaiza.repos/`, see its README).

```bash
repos-bar once     # one JSON snapshot, read-only: favorites (with their state) and all (checkouts to pick from)
repos-bar watch    # what the widget runs: a JSON line per refresh, commands on stdin
                   # (refresh, fav <path>, unfav <path>, pull <path>, push <path>)
```

- **Favourites are per computer:** `~/.config/repos-bar/favorites.json`, a list of checkout paths, in no repo.
  `fav` only accepts a checkout the helper found itself.
- **Checkouts offered:** every git checkout up to four folders deep under `~/devops` (worktrees are left out).
- **What it reports per favourite:** branch, `dirty` (changed or untracked files), `ahead` (commits not pushed),
  `behind` (commits on the server that are not here; `-1` = behind, count unknown) and a `state`:
  `ok`, `behind`, `ahead`, `diverged`, `dirty`, `local` (the branch is not on the server), `unknown`, `missing`.
- **Pull (v1.49.0):** `pull <path>` runs `git pull --ff-only <remote> <branch>` on a favourite that is behind with
  nothing unpushed (`can_pull`). Anything that is not a plain fast-forward is refused by git and changes nothing.
- **Push (v1.49.0), tars only:** `push <path>` runs `git push <remote> <branch>` on a favourite that has commits to
  push and is not behind (`can_push`, true only when the hostname is `PUSH_HOST` = tars, the source of truth). It
  sends the commits as they are: it commits nothing, and it runs none of the gacp extras (no sync to rocky and
  hailmary, no version tag, no merge request). **A push to `main` deploys wherever a pipeline deploys on push**
  (mcc to rocky, an iOS app to TestFlight); the repo rules about branches and merge requests still apply to you.
- Both re-check the checkout first, are logged to syslog (`REPO_PULLED` / `REPO_PUSHED ... by=owner-bar`, tag
  `repos-bar`) and answer with a desktop notification. Only a favourite can be pulled or pushed.
- **Reading never fetches and never changes the checkout.** The server's branch head comes from the GitLab API when the remote
  is on gitlab.home.elikesbikes.com (one token for all repos: the credential helper, read once and kept in memory),
  and from an anonymous `git ls-remote` for any other remote. So a GitHub repo shows "behind" without a count, and a
  private GitHub repo reads `unknown`.
- **Which remote:** the one the branch tracks, else `origin`, else `gitlab`.
- **Refresh:** every 5 minutes, and when the widget asks (card opened, right click).
- `REPOS_BAR_FAVORITES=<file>` points at another favourites file, for tests.

**Tested on tars 2026-12-29:** `once` on 8 favourites (in sync, ahead + uncommitted, behind on GitHub, a missing
path); a scratch clone set 3 commits back read `behind 3`, and with a local commit and a new file `diverged`
(ahead 1, behind 3, dirty 1); `fav`, `unfav` and a refused `fav /etc` through `watch`.
**Not tested:** a private GitHub repo, a checkout on a branch other than main, a force-pushed server branch.
**Tested on tars 2026-12-29 (v1.49.0):** `pull` on a scratch clone of brave-extensions set 3 commits back (a real
fast-forward from GitLab, it then read `ok`); `push` from a scratch clone to a scratch bare repo (the commit
arrived); `can_push` false with another `PUSH_HOST`; `push` of a checkout that is not ahead and `pull /etc` did
nothing; both syslog lines. **Not tested:** a push to a real server, a pull that git refuses (local changes in
the way), and the buttons clicked with the mouse.

**Overwrite (v1.50.0, linux_dotfiles#85):** `overwrite <path>` on a favourite that is behind and has changed tracked
files or unpushed commits: `git fetch <remote> <branch>`, `git stash push` (tracked files, message
`repos-bar overwrite <date>`), `git reset --hard FETCH_HEAD`. Syslog: `REPO_OVERWRITTEN ... old=<sha> new=<sha>
stashed=yes|no outcome=ok|failed by=owner-bar`. Allowed on every computer; no session hook blocks it.
**Tested on tars 2026-12-29:** a scratch clone 2 commits behind a scratch bare repo, with 1 local commit, 1 edited
file and 1 untracked file: after `overwrite` its head was the server's, the edit was in the stash, the untracked
file was still there, the old commit was still in the object store, the syslog line was written; `overwrite /etc`
and a second `overwrite` did nothing; behind with only an untracked file reads `can_overwrite` false.
**Not tested:** a fetch that fails (offline, private GitHub repo), a real repo, the button clicked with the mouse.

**Replace (v1.52.0, linux_dotfiles#88):** the widget calls the button **Replace** and asks in the card before it
sends `overwrite`. `can_overwrite` is now true for any favourite whose branch is on the server and that has
changed tracked files or unpushed commits, behind or not; `changed` is the number of tracked files changed.
**Tested on tars 2026-12-29:** `overwrite` on a scratch clone that was not behind and had 1 edited file: the edit
went to the stash, the untracked file stayed; the Replace button on the live card (screenshot).
**Not tested:** the question itself on screen and its two buttons (no way to click from a session).

**Frozen helper fix (v1.60.2, linux_dotfiles#94):** on tars 2027-01-01 the helper hung at 18:31 inside an NFS mount
below `~/devops/docker` (process state D, `rpc_wait_bit_killable`) and the widget kept the old state. Now the
search for checkouts (`repos-bar discover`) skips every mount point listed in `/proc/self/mountinfo`, runs in its
own process with a 20 s limit, and its list is reused for 10 minutes, so a new checkout can take that long to show
in Pick repos. The widget's service ends a helper that has been silent for 12 minutes (SIGKILL) and starts a new
one. **Tested on tars:** a folder named as a mount point is left out; a search that hangs is stopped after its
limit and the last list is kept; `once` and `discover` (26 checkouts, 0.1 s); the watchdog with a paused helper
(see the vault note for the result). **Not tested:** a real dead NFS mount.

**On case 2026-12-29:** `once` runs (`host` case, no favourites picked yet) and the widget is on the live bar; the
card was not opened there.