# reviere-data-guard

A Claude Code hook that stops and asks the owner before a session touches the Reviere journal's data
(linux_dotfiles#53, reviere#44; owner's rule of 2026-12-06: no session reads the journal without a manual
approval in that turn). Code and docs stay free.

Version 1.0.0.

| File | What it is |
|---|---|
| `reviere-data-guard.py` | The hook. `PreToolUse` asks; with `--post` (`PostToolUse`) it logs that an asked call ran |
| `50-reviere-data-guard.json` | Its registration, a drop-in for Claude Code's managed settings |
| `install.sh` | Puts both under `/etc/claude-code`, owned by root |
| `test_reviere_data_guard.py` | Tests: `python3 -W error test_reviere_data_guard.py` |

## What asks

| Reason code | What touches it |
|---|---|
| `data-folder` | `…/projects/reviere/data` or `Old Data` on any host: a path in Read/Edit/Write/Grep/Glob, or in a shell command (also `data` alone when the command runs in the web repo's root) |
| `storage-file` | `storage.json` and its dated copies, `data/entries`, `data/photos`, `data/backups`, a `reviere-restore` folder |
| `storage-api` | `/api/storage` or `/api/photos` in a command, a web fetch or a browser script |
| `restic-restore` | `restic restore`, `dump`, `mount` or `cat` (listing snapshots is free) |
| `container` | `docker exec`, `cp`, `attach`, `export`, `commit` on the `reverie` container, a container that mounts its volumes, `docker compose exec` in the web repo (`inspect` and `logs` are free) |
| `whole-repo` | A tool that walks a whole tree (`grep -r`, `find`, `tar`, `rsync`, `scp`, `cp -r`, `rg --no-ignore`) pointed at the web repo's root |
| `journal-site` | A browser tool opening the journal site: the browser carries the owner's sign-in |

Free: everything else in both repos (`server/`, `tests/`, the iOS sources), the device routes, the site's status
code, snapshots lists, and text that only mentions the data (a `gacp_*` or `issue` message, a `cat`/`tee` heredoc).

A session that can't show a prompt (permission mode `bypassPermissions` or `dontAsk`) is refused instead of asked.

## Install

```bash
sudo ~/devops/github/linux_dotfiles/scripts/claude/reviere-data-guard/install.sh
sudo ~/devops/github/linux_dotfiles/scripts/claude/reviere-data-guard/install.sh --uninstall
```

It runs the tests, checks the settings file, then installs:

- `/etc/claude-code/hooks/reviere-data-guard.py` (root, 755)
- `/etc/claude-code/managed-settings.d/50-reviere-data-guard.json` (root, 644)

Why there: Claude Code reads `/etc/claude-code/managed-settings.json` and every `*.json` in `managed-settings.d/`
on Linux, managed hooks run in every project and in subagents, and `disableAllHooks` in a user's own settings
can't switch them off (Claude Code docs: managed-settings, hooks). A session runs as `ecloaiza` and `sudo` asks
for a password, so it can't change either file. Sessions already running keep the hooks they started with: the
guard applies to sessions started after the install. After a change to the hook, run `install.sh` again.

One install per host. A host without it has no guard.

## The log

Each ask and each approval is one line in the host's syslog and in Graylog (tag `claude-hook`):

```
REVIERE_DATA_ASKED: tool=Bash reasons=storage-file host=tars session=… mode=auto
REVIERE_DATA_APPROVED: tool=Bash reasons=storage-file host=tars session=… mode=auto
REVIERE_DATA_DENIED: tool=Read reasons=data-folder host=tars session=… mode=bypassPermissions
```

`ASKED` with no `APPROVED` after it means the owner said no (or the call failed). The command text is never
logged: it may hold a token.

## Limits

- It reads the text of a call. It stops mistakes and honest sessions. A command made to hide what it reads (a
  path built in a variable, a script file that opens the data, a copy under another name) gets past it.
  Encryption at rest is the measure that holds against that; it is not done.
- The Grep tool (ripgrep) skips git-ignored folders, and both data folders are git-ignored, so a code search of
  the web repo is free. Checked 2026-12-07 with a scratch repo, also when searching from a parent folder.
- Claude Code's docs say a hook's "ask" still prompts in auto mode. They don't say what happens in
  `bypassPermissions`, `acceptEdits` or `claude -p`; the guard refuses in the first, and the other two are to be
  tried by hand (see Tested).
- It guards the session, not the Unix user: anything else running as `ecloaiza` reads the files as before.

## Tested

2026-12-07 on tars: 9 tests pass with `-W error` (paths, searches, 21 commands that ask, 21 that don't, text that
only mentions the data, browser and fetch calls, ask/deny/silence by permission mode, the log line carries no
command text); `bash -n install.sh`; the settings file parses. Not tested yet: the install itself (needs the
owner's sudo), a real prompt in a live session, and whether "ask" prompts in auto mode, `acceptEdits` and
`claude -p`.

## History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-07 | First version |
