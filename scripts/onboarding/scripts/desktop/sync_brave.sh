#!/usr/bin/env bash
set -euo pipefail

# ==================================================
# Script: sync_brave.sh
# Version: 1.1.0
#
# Makes Brave on another desktop match Brave on tars (the source of truth).
#
#   sync_brave.sh <host>           set it up (safe to run again)
#   sync_brave.sh <host> --check   only list what differs
#
# Brave Sync does the bulk (bookmarks, extensions, history, open tabs). This adds what it leaves
# out: joining the chain, which data types sync, the settings listed in brave_prefs.py, the owner's own
# extensions (GitLab repo brave-extensions), and Brave as the default browser.
# Not copied, on purpose: cookies and site logins, wallet, rewards.
#
# The 25-word sync code opens everything in the chain, so it goes clipboard to clipboard over ssh:
# never a file, an argument, the log or the screen.
#
# Part of onboarding every new desktop (tars-newhost skill, phase 8c); servers have no browser.
#
# 1.1.0 - own extensions come from the brave-extensions repo and its install.sh, not a folder copy
# 1.0.0 - first version. On Omarchy it also installs Brave; elsewhere install Brave first.
# ==================================================

SOURCE_HOST=tars
EXTENSIONS_REPO=https://gitlab.home.elikesbikes.com/ecloaiza/brave-extensions.git
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
HELPER="$(cat "$HERE/brave_prefs.py")"

die() { echo "ERROR: $*" >&2; exit 1; }
say() { echo "==> $*"; }

TARGET=""; CHECK=false
for arg in "$@"; do
  case "$arg" in
    --check) CHECK=true ;;
    -*) die "unknown option $arg" ;;
    *) [[ -z "$TARGET" ]] || die "one host at a time"; TARGET="$arg" ;;
  esac
done
[[ -n "$TARGET" ]] || die "usage: $(basename "$0") <host> [--check]"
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

[[ -t 0 ]] || die "needs a terminal: it asks before closing Brave"
ask() { local a; read -r -p "$1 [y/N] " a; [[ "$a" == [yY] ]]; }

open_brave() { # $1 = page, may be empty
  remote "$DESKTOP systemd-run --user --quiet --collect -E WAYLAND_DISPLAY=\"\$WAYLAND_DISPLAY\" \"\$(command -v brave || command -v brave-browser)\" $1"
}
close_brave() {
  local pid; pid="$(remote "$MAIN_PID")"
  [[ -n "$pid" ]] || return 0
  ask "Brave is open on $TARGET. Close it now?" || die "stopped, nothing more changed on $TARGET"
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
remote 'test -f ~/.config/BraveSoftware/Brave-Browser/Default/Preferences' || die "open Brave once on $TARGET, then run this again"

# 2. The sync chain
if there has-chain </dev/null; then
  say "$TARGET is already in the sync chain"
else
  clear_clipboards() { wl-copy --clear || true; remote "$DESKTOP wl-copy --clear" || true; }
  remote 'command -v wl-copy >/dev/null' || die "$TARGET needs wl-clipboard for the sync code"
  say "Joining the Brave Sync chain"
  echo "  On $SOURCE_HOST: brave://settings/braveSync > add a new device > computer > copy the 25-word code."
  read -r -p "  Press Enter once it is copied: "
  trap clear_clipboards EXIT
  wl-paste --no-newline | tr -s '[:space:]' ' ' | grep -qE '^ ?([a-z]+ ){24}[a-z]+ ?$' || die "the clipboard does not hold a 25-word code"
  wl-paste --list-types | grep -qx x-kde-passwordManagerHint ||
    echo "  NOTE: Brave's copy was not marked as secret: delete the code from $SOURCE_HOST's clipboard history afterwards."
  wl-paste --no-newline | ssh "$TARGET" "$DESKTOP wl-copy --sensitive >/dev/null 2>&1"
  open_brave brave://settings/braveSync/setup
  echo "  On $TARGET: 'I have a sync code' > Ctrl+V > confirm. The code is already in its clipboard."
  read -r -p "  Press Enter once $TARGET says it joined: "
  clear_clipboards; trap - EXIT
  joined=false
  for _ in $(seq 15); do # Brave writes its settings file a few seconds late
    if there has-chain </dev/null; then joined=true; break; fi
    sleep 2
  done
  $joined || die "$TARGET is not in the chain yet: run this again"
fi

# 3. The owner's own extensions and the settings, with Brave closed
close_brave
say "Installing the own extensions (brave-extensions)"
remote "d=~/devops/projects/brave-extensions; export GIT_TERMINAL_PROMPT=0
  if [ -d \$d/.git ]; then git -C \$d pull -q --ff-only; else git clone -q $EXTENSIONS_REPO \$d; fi && \$d/install.sh" ||
  echo "WARN: extensions not installed on $TARGET, see the brave-extensions README"
here export | there apply

# 4. Default browser, then open it and look at the result
remote "$DESKTOP"' if command -v omarchy-default-browser >/dev/null; then [ "$(omarchy-default-browser)" = brave ] || omarchy-default-browser brave
  else xdg-settings set default-web-browser brave-browser.desktop; fi' || echo "WARN: default browser not set on $TARGET, choose Brave in its settings"
open_brave ""
sleep 10
say "$TARGET compared with $SOURCE_HOST:"
here export | there check
