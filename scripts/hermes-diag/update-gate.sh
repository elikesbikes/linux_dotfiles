#!/usr/bin/env bash
# Put this repo's gate on a host that already has hermes-diag (run as root: sudo ./update-gate.sh). hailmary only:
# installs diag.py (old one kept as diag.py.prev), the CheckMK and Wazuh helpers and the repo's sudoers file, then tests through
# the real gate. Keys, sshd settings and the TPM are not touched. If the self-test fails, the old files come back.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "must run as root: sudo $0" >&2; exit 1; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ACCOUNT=hermes-diag; LIB=/usr/local/lib/hermes-diag; SUDOERS=/etc/sudoers.d/60-hermes-diag
REPO_SUDOERS="$(cd "$HERE/../.." && pwd)/sudoers/sudoers.d/60-hermes-diag"
die() { echo "ERROR: $*" >&2; exit 1; }
gate() { sudo -H -u "$ACCOUNT" env SSH_CLIENT="127.0.0.1 1 22" SSH_ORIGINAL_COMMAND="$1" /usr/bin/python3 "$LIB/diag.py"; }

# Validate first; nothing has changed yet.
[[ "$(hostname -s)" == hailmary ]] || die "hailmary only"
id "$ACCOUNT" >/dev/null && [[ -f "$LIB/diag.py" && -f "$SUDOERS" ]] || die "hermes-diag is not installed here (install.sh first)"
python3 -c "compile(open('$HERE/diag.py').read(), 'diag.py', 'exec')"
sh -n "$HERE/checkmk-read"
sh -n "$HERE/wazuh-vuln-read"
python3 -B "$HERE/gen-sudoers.py" --check "$REPO_SUDOERS" || die "repo sudoers file is out of date with diag.py"
visudo -cf "$REPO_SUDOERS" >/dev/null || die "repo sudoers file failed validation"

OLD="$(mktemp -d)"; cp -p "$LIB/diag.py" "$OLD/diag.py"; cp -p "$SUDOERS" "$OLD/sudoers"
rollback() {
  install -m 0755 -o root -g root "$OLD/diag.py" "$LIB/diag.py"
  install -m 0440 -o root -g root "$OLD/sudoers" "$SUDOERS"
  rm -rf "$OLD"; echo "FAILED: the previous gate and sudoers file are back" >&2
}
trap rollback ERR

install -m 0755 -o root -g root "$LIB/diag.py" "$LIB/diag.py.prev"
install -m 0755 -o root -g root "$HERE/diag.py" "$LIB/diag.py"
install -m 0755 -o root -g root "$HERE/checkmk-read" "$LIB/checkmk-read"
install -m 0755 -o root -g root "$HERE/wazuh-vuln-read" "$LIB/wazuh-vuln-read"
install -m 0440 -o root -g root "$REPO_SUDOERS" "$SUDOERS"
visudo -c >/dev/null

gate os >/dev/null
out="$(gate monitoring)"; head -1 <<<"$out"; grep -q '^CheckMK: [1-9]' <<<"$out"
out="$(gate vulnerabilities)"; head -1 <<<"$out"; grep -q '^Wazuh: [1-9]' <<<"$out"
trap - ERR
rm -rf "$OLD"
echo "DONE. From Hermes: hdiag hailmary monitoring, hdiag hailmary vulnerabilities"
