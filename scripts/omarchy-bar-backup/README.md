---
revision: 2
updated: 2026-12-06 15:45
---

# omarchy-bar-backup

Author: TARS (Emmanuel Loaiza)

## 1. What it does

Keeps the repo copy of the Omarchy bar config current. When the live bar file `~/.config/omarchy/shell.json` changes on tars, the script copies it to `.config/omarchy/shell.json` in linux_dotfiles and commits and pushes it. Every bar change then has a commit, so a bar that got moved or broken can be compared and put back.

Why not a symlink: omarchy-shell saves the file with `atomicWrites: true` (write a new file, swap it in), which replaces a link with a plain file at the first bar change. Tested 2026-12-06 (linux_dotfiles#52).

## 2. Files

| File | Purpose |
|---|---|
| `omarchy-bar-backup.sh` (v1.0.0) | Copy, check and commit. |
| `systemd/omarchy-bar-backup.path` | Watches the live file (`PathChanged`). |
| `systemd/omarchy-bar-backup.service` | Runs the script once per change. |

## 3. Install (tars only)

```bash
ln -s ~/scripts/omarchy-bar-backup/systemd/omarchy-bar-backup.path    ~/.config/systemd/user/
ln -s ~/scripts/omarchy-bar-backup/systemd/omarchy-bar-backup.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now omarchy-bar-backup.path
```

The repo copy is the tars bar, so the script exits on any other host (`HOST_ONLY=tars`).

## 4. Rules the script follows

- Waits 5 seconds first (`BAR_BACKUP_SETTLE`): dragging the bar saves several times.
- Copies only a file the shell would accept: valid JSON, `version: 1`, a `bar` object.
- Commits with `gacp_dotfiles` only when the bar file is the only change in the repo. If other files are uncommitted it copies and stops, so unfinished edits are never swept into a bar snapshot; the bar change goes out with the next dotfiles commit.
- Logs every run to syslog, tag `omarchy-bar-backup` (shipped to Graylog).

## 5. Use

- See the history: `git -C ~/devops/github/linux_dotfiles log --oneline -- .config/omarchy/shell.json`
- Put an old bar back: copy that version of the file over `~/.config/omarchy/shell.json` (the shell reloads it on save).
- Check the watcher: `systemctl --user status omarchy-bar-backup.path`; last run: `journalctl --user -t omarchy-bar-backup -n 5`.

## 6. Tested

2026-12-06 on tars: `omarchy bar set omarchy.clock lifeExpectancy 91`, then back to 90. Each save was picked up by the path unit and committed and pushed within about 25 s (commits 8e6ea52, 5cc82cd); the watcher stayed active after the file was swapped. A run with no difference logs "no changes". Not tested: dragging the bar, the "other uncommitted changes" branch, a failed push.

## Revision History

| Rev | Date | Commit | Change |
|---|---|---|---|
| 1 | 2026-12-06 15:36 | dab9721 | First version. |
| 2 | 2026-12-06 15:45 | (this revision) | Test results added. |
