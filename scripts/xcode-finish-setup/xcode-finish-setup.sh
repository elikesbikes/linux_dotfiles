#!/bin/bash
# xcode-finish-setup.sh v1.0.0: finish what an Xcode update leaves undone on a build Mac (kipp).
#
# Why: the App Store updates Xcode by itself. Afterwards the simulators are gone until somebody runs
# `sudo xcodebuild -runFirstLaunch`, and the Metal toolchain is missing, so every iOS pipeline fails
# (adastra#215, sshtars-ios#141, cooper-ios#84, sshtars-ios#152).
#
# Run as root by the LaunchDaemon com.elikesbikes.xcode-finish-setup: when Xcode's version file changes, every
# 15 minutes and at boot. Does nothing when all is well. It tries at most 3 times a day per Xcode build.
# NOTE: -runFirstLaunch also accepts Apple's Xcode licence.
#
#   xcode-finish-setup.sh --check    only report, change nothing (no root needed); exit 0 = all good
set -u
TAG=xcode-finish-setup
BUILD_USER=ecloaiza
XCODE=/Applications/Xcode.app
STATE=/var/db/xcode-finish-setup
SETTLE=120        # seconds the version must stay the same before acting
MAX_TRIES=3
MIN_FREE_GB=5
# The tests replace these; never honoured as root.
if [ "$(id -u)" -ne 0 ]; then
  XCODE=${T_XCODE:-$XCODE}; STATE=${T_STATE:-$STATE}; SETTLE=${T_SETTLE:-$SETTLE}
fi
XB=$XCODE/Contents/Developer/usr/bin/xcodebuild
export DEVELOPER_DIR=$XCODE/Contents/Developer
SYS=/usr/bin:/bin:/usr/sbin:/sbin
if [ "$(id -u)" -eq 0 ]; then export PATH=$SYS; else export PATH=${T_PATH:+$T_PATH:}$SYS; fi

log() { logger -t "$TAG" "$*" 2>/dev/null; echo "$(date '+%Y-%m-%d %H:%M:%S') $*"; }
as_user() { if [ "$(id -u)" -eq 0 ]; then sudo -H -u "$BUILD_USER" DEVELOPER_DIR="$DEVELOPER_DIR" "$@"; else "$@"; fi; }
build() { plutil -extract ProductBuildVersion raw -o - "$XCODE/Contents/version.plist" 2>/dev/null; }
launch_ok() { "$XB" -checkFirstLaunchStatus >/dev/null 2>&1; }
metal_ok() { as_user xcrun metal --version >/dev/null 2>&1; }
sims_ok() { as_user xcrun simctl list devices available 2>/dev/null | grep -q iPhone; }
free_gb() { df -k /System/Volumes/Data 2>/dev/null | awk 'NR==2 { print int($4 / 1048576) }'; }

problems() {
  local p=""
  launch_ok || p="$p setup-not-finished"
  metal_ok || p="$p metal-missing"
  # without the first-launch packages simctl cannot answer, so it is not a second problem
  case $p in *setup*) ;; *) sims_ok || p="$p no-iphone-simulator" ;; esac
  echo "${p# }"
}

B=$(build)
[ -n "$B" ] || { log "no Xcode version at $XCODE (an update may be running); nothing done"; exit 0; }
P=$(problems)
if [ -z "$P" ]; then [ "${1:-}" = --check ] && echo "Xcode $B: setup, Metal and simulators OK"; exit 0; fi
if [ "${1:-}" = --check ]; then echo "Xcode $B: $P"; exit 1; fi

# Let an update finish, and never work under a running build.
sleep "$SETTLE"
[ "$(build)" = "$B" ] || { log "Xcode is still changing; next run"; exit 0; }
if pgrep -x xcodebuild >/dev/null; then log "xcodebuild is running; next run"; exit 0; fi
# Root only runs Apple's own xcodebuild.
codesign -v -R='anchor apple' "$XB" 2>/dev/null || { log "ERROR: $XB is not signed by Apple; nothing done"; exit 1; }

mkdir -p "$STATE"
STAMP="$STATE/tries-$B-$(date +%Y%m%d)"
N=$(cat "$STAMP" 2>/dev/null || echo 0)
if [ "$N" -ge "$MAX_TRIES" ]; then exit 1; fi
find "$STATE" -name 'tries-*' ! -name "${STAMP##*/}" -type f -delete
echo $((N + 1)) > "$STAMP"
log "Xcode $B needs work: $P (try $((N + 1)) of $MAX_TRIES today)"

if ! launch_ok; then
  "$XB" -runFirstLaunch 2>&1 | tail -3
  launch_ok && log "first-launch setup finished" || log "ERROR: -runFirstLaunch did not finish the setup"
fi
if ! metal_ok; then
  F=$(free_gb)
  if [ "${F:-0}" -lt "$MIN_FREE_GB" ]; then log "ERROR: ${F:-?} GB free, Metal toolchain not downloaded"
  else
    as_user "$XB" -downloadComponent MetalToolchain 2>&1 | tail -1
    metal_ok && log "Metal toolchain installed" || log "ERROR: Metal toolchain still missing after the download"
  fi
fi
P=$(problems)
if [ -z "$P" ]; then rm -f "$STAMP"; log "Xcode $B is ready: setup, Metal and simulators OK"; exit 0; fi
log "ERROR: Xcode $B still has: $P"
exit 1
