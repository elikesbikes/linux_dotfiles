#!/usr/bin/env bash
# Certbot deploy hook: install a renewed certificate on a Dell iDRAC 9 through its Redfish API.
#
# Certbot runs this after a successful renewal with RENEWED_LINEAGE set. The iDRAC it talks to is the
# lineage's own name (.../live/proxmox-prod-1i.home.elikesbikes.com -> https://proxmox-prod-1i.home...),
# so one hook serves any iDRAC that has a lineage and a Proton Pass login.
#
#   By hand:  RENEWED_LINEAGE=~/.secrets/certbot/config/live/<idrac fqdn> deploy_to_idrac.sh
#
# Login: Proton Pass HOMELAB item "idrac - <short host> svc-certbot" (Login; username + password),
# read at run time with pp_load, kept only in a curl config file on tmpfs that is shredded on exit.
#
# Steps: upload the private key, import the certificate (leaf + chain), restart the iDRAC so the web
# server loads it (the server itself is not touched), then check what the iDRAC serves.
set -euo pipefail

: "${RENEWED_LINEAGE:?RENEWED_LINEAGE is not set (certbot sets it; by hand: the lineage folder under live/)}"
FQDN="$(basename "$RENEWED_LINEAGE")"
SHORT="${FQDN%%.*}"
CERT="$RENEWED_LINEAGE/fullchain.pem"
KEY="$RENEWED_LINEAGE/privkey.pem"
BASE="https://$FQDN/redfish/v1"
SVC="$BASE/Managers/iDRAC.Embedded.1/Oem/Dell/DelliDRACCardService/Actions"

[ -f "$CERT" ] && [ -f "$KEY" ] || { echo "deploy_to_idrac: $CERT or $KEY is missing" >&2; exit 1; }

source "$HOME/scripts/proton-pass/pass-secrets.sh"
pp_load certbot "Installing the renewed certificate on $SHORT" \
    "IDRAC_USER|idrac - $SHORT svc-certbot|username" \
    "IDRAC_PASS|idrac - $SHORT svc-certbot|password"

umask 077
TMP="$(mktemp -d -p "/run/user/$(id -u)" idrac-cert.XXXXXX)"
trap 'find "$TMP" -type f -exec shred -u {} + 2>/dev/null; rm -rf "$TMP"' EXIT
printf 'user = "%s:%s"\n' "$IDRAC_USER" "$IDRAC_PASS" > "$TMP/auth"
unset IDRAC_PASS

# The certificate being replaced may already be expired (that is why we are here), so a failed
# verification falls back to an unverified connection, and says so.
TLS=()
if ! curl -s -m 15 -o /dev/null "$BASE"; then
    if ! curl -sk -m 15 -o /dev/null "$BASE"; then
        echo "deploy_to_idrac: no answer from $FQDN ($(getent hosts "$FQDN" | cut -d' ' -f1)) on port 443" >&2
        exit 1
    fi
    echo "deploy_to_idrac: $FQDN does not present a valid certificate, connecting without verification"
    TLS=(-k)
fi

call() {  # call <action> <json file>  -> prints the HTTP status, body in $TMP/out
    curl -s "${TLS[@]}" -m 60 -K "$TMP/auth" -X POST -H 'Content-Type: application/json' \
        -d @"$2" -o "$TMP/out" -w '%{http_code}' "$1"
}
fail() { echo "deploy_to_idrac: $1 (HTTP $2)" >&2; head -c 600 "$TMP/out" >&2 2>/dev/null; echo >&2; exit 1; }

echo "--- iDRAC certificate deploy: $FQDN ---"
python3 - "$KEY" "$CERT" "$TMP" <<'PY'
import json, sys
key, cert, tmp = sys.argv[1:4]
json.dump({"SSLKeyString": open(key).read()}, open(f"{tmp}/key.json", "w"))
json.dump({"CertificateType": "Server", "SSLCertificateFile": open(cert).read()}, open(f"{tmp}/cert.json", "w"))
json.dump({"ResetType": "GracefulRestart"}, open(f"{tmp}/reset.json", "w"))
PY

rc=$(call "$SVC/DelliDRACCardService.UploadSSLKey" "$TMP/key.json")
[[ "$rc" == 2* ]] || fail "key upload refused" "$rc"
echo "key uploaded"

rc=$(call "$SVC/DelliDRACCardService.ImportSSLCertificate" "$TMP/cert.json")
[[ "$rc" == 2* ]] || fail "certificate import refused" "$rc"
echo "certificate imported"

rc=$(call "$BASE/Managers/iDRAC.Embedded.1/Actions/Manager.Reset" "$TMP/reset.json")
[[ "$rc" == 2* ]] || fail "iDRAC restart refused" "$rc"
echo "iDRAC restarting (the server keeps running), waiting for it to come back"

WANT="$(openssl x509 -in "$RENEWED_LINEAGE/cert.pem" -noout -fingerprint -sha256 | cut -d= -f2)"
for _ in $(seq 1 40); do
    sleep 15
    GOT="$(echo | timeout 8 openssl s_client -connect "$FQDN:443" -servername "$FQDN" 2>/dev/null \
            | openssl x509 -noout -fingerprint -sha256 2>/dev/null | cut -d= -f2 || true)"
    if [ "$GOT" = "$WANT" ]; then
        echo "--- $FQDN serves the new certificate ---"
        exit 0
    fi
done
echo "deploy_to_idrac: $FQDN does not serve the new certificate after 10 minutes" >&2
exit 1
