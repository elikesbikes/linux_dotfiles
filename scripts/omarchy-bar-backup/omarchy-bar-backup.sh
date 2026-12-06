#!/usr/bin/env bash
# omarchy-bar-backup v1.0.0
# Copy the live Omarchy bar config (~/.config/omarchy/shell.json) into linux_dotfiles and commit it,
# so every bar change has a history. The live file cannot be a symlink to the repo: omarchy-shell
# saves with atomicWrites, which replaces a link with a plain file (linux_dotfiles#52).
# Started by omarchy-bar-backup.path (systemd user unit) when the live file changes. tars only:
# the repo copy is the tars bar.
set -u
TAG=omarchy-bar-backup
HOST_ONLY=tars
LIVE="$HOME/.config/omarchy/shell.json"
REPO="$HOME/devops/github/linux_dotfiles"
REL=".config/omarchy/shell.json"
log() { logger -t "$TAG" -- "$*"; echo "$*"; }

[ "$(hostname -s)" = "$HOST_ONLY" ] || { log "not $HOST_ONLY, nothing to do"; exit 0; }
sleep "${BAR_BACKUP_SETTLE:-5}"   # dragging the bar saves several times; wait for the last one
[ -f "$LIVE" ] && [ ! -L "$LIVE" ] || { log "live file missing or a symlink, skipped"; exit 0; }
# Only a config the shell itself would accept: valid JSON with version 1 and a bar section.
jq -e '.version == 1 and (.bar | type == "object")' "$LIVE" >/dev/null 2>&1 \
  || { log "live file is not a valid shell.json, skipped"; exit 1; }
if cmp -s "$LIVE" "$REPO/$REL"; then log "no changes"; exit 0; fi

others=$(git -C "$REPO" status --porcelain | grep -v " $REL\$" || true)
install -m 0644 "$LIVE" "$REPO/$REL" || { log "copy FAILED"; exit 1; }
summary=$(jq -r '"position=\(.bar.position // "top") background=\(.bar.background // "opaque")"' "$LIVE")
if [ -n "$others" ]; then
  # gacp commits the whole tree; never sweep someone's unfinished edits into a bar snapshot.
  log "copied ($summary); NOT committed: the repo has other uncommitted changes"
  exit 0
fi
# shellcheck disable=SC1091
source "$HOME/.bash/functions.sh" >/dev/null 2>&1 || { log "copied; functions.sh missing, NOT committed"; exit 1; }
if gacp_dotfiles "omarchy bar: snapshot $(date '+%Y-%m-%d %H:%M') ($summary)" >/dev/null 2>&1; then
  log "committed and pushed ($summary)"
else
  log "copied ($summary); commit/push FAILED"
  exit 1
fi
