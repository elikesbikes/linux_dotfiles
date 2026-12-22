#!/usr/bin/env bash
set -euo pipefail

# ==================================================
# Script: sync_brave.sh
# Version: 2.0.0
#
# Makes Brave on another desktop match Brave on tars (the source of truth).
#
#   sync_brave.sh <host>           set it up (safe to run again)
#   sync_brave.sh <host> --check   only list what differs
#   sync_brave.sh <host> --yes     do not ask before closing Brave on a host that is already set up
#
# Nothing to type or copy. A host that is not in the sync chain yet is new, so Brave is closed there without asking.
#
# Brave Sync does the bulk (bookmarks, extensions, history, open tabs). This adds what it leaves
# out: joining the chain, which data types sync, the settings listed in brave_prefs.py, the owner's own
# extensions (GitLab repo brave-extensions), and Brave as the default browser.
# Not copied, on purpose: cookies and site logins, wallet, rewards.
#
# The sync code opens everything in the chain, passwords included. brave_prefs.py unlocks it with tars's
# keyring, it goes through an ssh pipe, and is locked again with the host's own keyring: never a file in
# clear, an argument, the log or the screen.
#
# Part of onboarding every new desktop (tars-newhost skill, phase 8c); servers have no browser.
#
# 2.0.0 - fully automatic: the sync code is handed over through the keyrings, no clipboard, no pasting
# 1.1.0 - own extensions come from the brave-extensions repo and its install.sh, not a folder copy
# 1.0.0 - first version. On Omarchy it also installs Brave; elsewhere install Brave first.
# ==================================================

SOURCE_HOST=tars
EXTENSIONS_REPO=https://gitlab.home.elikesbikes.com/ecloaiza/brave-extensions.git
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
HELPER="$(cat "$HERE/brave_prefs.py")"

die() { echo "ERROR: $*" >&2; exit 1; }
say() { echo "==> $*"; }

TARGET=""; CHECK=false; YES=false
for arg in "$@"; do
  case "$arg" in
    --check) CHECK=true ;;
    --yes) YES=true ;;
    -*) die "unknown option $arg" ;;
    *) [[ -z "$TARGET" ]] || die "one host at a time"; TARGET="$arg" ;;
  esac
done
[[ -n "$TARGET" ]] || die "usage: $(basename "$0") <host> [--check|--yes]"
[[ "$(uname -n)" == "$SOURCE_HOST" ]] || die "run this on $SOURCE_HOST, the source of truth"
[[ "$TARGET" != "$SOURCE_HOST" && "$TARGET" != "$SOURCE_HOST".* ]] || die "$SOURCE_HOST is the source, not a target"

here()   { python3 -c "$HELPER" "$1"; }
there()  { ssh "$TARGET" "python3 -c $(printf %q "$HELPER") $1"; }
remote() { ssh -n "$TARGET" "$@"; }
# ssh sessions have no display: find the desktop's
DESKTOP='export WAYLAND_DISPLAY="$(cd "$XDG_RUNTIME_DIR" && ls | grep -m1 -E "^wayland-[0-9]+$")";'
MAIN_PID='p="$(readlink ~/.config/BraveSoftware/Brave-Browser/SingletonLock)"; p="${p##*-}"; grep -qs "^brave" "/proc/$p/comm" && echo "$p" || true'

remote true || die "cannot ssh to $TARGET"

if $CHECK; then
  remote 'test -f ~/.config/BraveSoftware/Brave-Browser/Default/Preferences' || die "no Brave profile on $TARGET"
  echo "$TARGET compared with $SOURCE_HOST:"
  rc=0; here export | there check || rc=1
  remote 'grep -qs "^--load-extension=.*/brave-extensions/" ~/.config/brave-flags.conf' || { echo "  differs: own extensions (brave-extensions) not installed"; rc=1; }
  exit $rc
fi

ask() { local a; $YES && return 0; [[ -t 0 ]] || die "Brave is open on $TARGET: run again with --yes to close it"; read -r -p "$1 [y/N] " a; [[ "$a" == [yY] ]]; }

open_brave() { # $1 = page, may be empty
  remote "$DESKTOP systemd-run --user --quiet --collect -E WAYLAND_DISPLAY=\"\$WAYLAND_DISPLAY\" \"\$(command -v brave || command -v brave-browser)\" $1"
}
close_brave() {
  local pid; pid="$(remote "$MAIN_PID")"
  [[ -n "$pid" ]] || return 0
  ! $JOINED || ask "Brave is open on $TARGET. Close it now? (it reopens after)" || die "stopped, nothing changed on $TARGET"
  # TERM to the main process only: Brave saves its session and exits. Never -9, that can lose the profile's last writes.
  remote "kill -TERM $pid; for i in \$(seq 40); do [ -d /proc/$pid ] || exit 0; sleep 0.5; done; exit 1" ||
    die "Brave on $TARGET did not close in 20 s: close it by hand and run this again"
}

# 1. Brave itself, and a profile
if ! remote 'command -v brave || command -v brave-browser' >/dev/null; then
  remote 'command -v omarchy-install-browser >/dev/null' || die "no Brave on $TARGET and it is not Omarchy: install Brave there first"
  say "Installing Brave on $TARGET (it will ask for the sudo password)"
  ssh -t "$TARGET" 'bash -lc "omarchy-install-browser brave"'
fi
PROFILE='test -f ~/.config/BraveSoftware/Brave-Browser/Default/Preferences'
if ! remote "$PROFILE" || ! there has-key </dev/null; then
  say "First start of Brave on $TARGET, to make its profile and keyring entry"
  open_brave ""
  for _ in $(seq 15); do sleep 2; if remote "$PROFILE" && there has-key </dev/null; then break; fi; done
  there has-key </dev/null || die "Brave made no keyring entry on $TARGET: is its desktop logged in?"
fi
JOINED=false; if there has-chain </dev/null; then JOINED=true; fi

# 2. The sync chain, with Brave closed
close_brave
if $JOINED; then
  say "$TARGET is already in the sync chain"
else
  say "Joining the Brave Sync chain"
  here code-out | there code-in
fi

# 3. The owner's own extensions and the settings
say "Installing the own extensions (brave-extensions)"
remote "d=~/devops/projects/brave-extensions; export GIT_TERMINAL_PROMPT=0
  if [ -d \$d/.git ]; then git -C \$d pull -q --ff-only; else git clone -q $EXTENSIONS_REPO \$d; fi && \$d/install.sh" ||
  echo "WARN: extensions not installed on $TARGET, see the brave-extensions README"
here export | there apply

# 4. Default browser, then open it and look at the result
remote "$DESKTOP"' if command -v omarchy-default-browser >/dev/null; then [ "$(omarchy-default-browser)" = brave ] || omarchy-default-browser brave
  else xdg-settings set default-web-browser brave-browser.desktop; fi' || echo "WARN: default browser not set on $TARGET, choose Brave in its settings"
# Brave can stall on the very first download after joining (trainerroad 2026-12-22: stuck until Brave was restarted),
# so wait for the bookmarks and extensions themselves, and restart it once if they do not come.
settled() { local i; for i in $(seq 18); do sleep 5; if here export | there check >/dev/null; then return 0; fi; done; return 1; }
open_brave ""
say "Waiting for the data to arrive"
if ! settled; then
  say "Not complete after 90 s, restarting Brave once"
  JOINED=false close_brave
  open_brave ""
  settled || true
fi
say "$TARGET compared with $SOURCE_HOST:"
here export | there check
