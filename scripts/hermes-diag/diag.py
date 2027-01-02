#!/usr/bin/env python3
"""Read-only diagnostics gate for the Hermes agent (forced command of the `hermes-diag` SSH user).

Hermes (an AI agent in a container on endurance) connects here over SSH. sshd ignores whatever it asks to run and
starts THIS script; the requested text arrives only as data in $SSH_ORIGINAL_COMMAND. The script is the security
boundary, so it is deliberately small and strict:

  * a fixed list of subcommands, each READ-ONLY;
  * every character of the request is checked against a tiny alphabet BEFORE it is parsed;
  * arguments must equal an entry of a hard-coded allowlist (never a pattern, never a path);
  * no shell is ever used: external programs run from fixed argv lists (shell=False), with absolute paths picked
    from a fixed candidate list (PATH is never searched);
  * output is size-capped and redacted (it is sent on to the AI provider, so it leaves the homelab);
  * every request, accepted or rejected, is written to syslog (-> Graylog) with the client address.

The same script runs on every target. What a host allows is decided by its PROFILE (keyed by short hostname) plus
its OS (Linux or macOS):

  generic (every host, no privileges):  hostinfo os disk memory load processes network listening
                                        failed-units (Linux/systemd only)
  profile-specific (hailmary today):    status, component <name>      the MCC runner's own /api/status
                                        container-logs <name>         allowlisted containers
                                        service-journal <unit>        allowlisted units
                                        fit <name> [n]                the owner's fitness/health/labs data: fixed
                                                                      GETs on the MCC runner's local /api/life API
                                                                      (owner OK 2026-10-29, incl. anxiety + labs)
                                        monitoring                    CheckMK: what is not OK on any monitored host
                                        monitoring-host <name>        CheckMK: every check of one monitored host
                                        vulnerabilities               Wazuh: known vulnerabilities per host, by severity
                                        vulnerabilities-host <name>   Wazuh: one host's worst Critical/High packages
Python 3.9 compatible on purpose (macOS ships 3.9).
"""

import json
import os
import pwd
import re
import socket
import subprocess
import sys
import syslog
import time
import urllib.error
import urllib.request

MAX_BYTES = 64 * 1024
TIMEOUT_S = 15
MCC_API = "http://127.0.0.1:5679/api/status"
LIFE_API = "http://127.0.0.1:5679/api/life/"

# The MCC runner wants a key from every local caller (MCC security audit run 4, 2026-11-12). This account has its
# OWN read-only key, `MCC - MCC_TOKEN_HERMES_DIAG` (GET /api/status and the /api/life/ reads above, loopback only),
# read with its OWN Proton Pass PAT (owner's rule: one PAT per host and user). The PAT is sealed in the TPM at
# PAT_HANDLE and reached only through the root-owned helper UNSEAL via one exact sudo rule with no arguments; the
# account is not in `tss`, so it can never unseal the owner's PAT at 0x81010001. The pass-cli session is kept in
# ~/.pp-session (mode 700) so a call does not cost a Proton login (Proton rate-limits logins). Same pattern as
# scripts/hermes-vault. Installed by enable-mcc-key.sh (hailmary only).
LIB = "/usr/local/lib/hermes-diag"
UNSEAL = LIB + "/unseal-pat"
PASS_CLI = LIB + "/pass-cli"
# CheckMK state (hailmary only). Livestatus can also take COMMANDs, so the account never gets `lq`: the root-owned
# helper runs two constant GET queries and takes no arguments (one exact sudo rule, as UNSEAL).
CHECKMK_READ = LIB + "/checkmk-read"
# Wazuh vulnerability state (hailmary only). The root-owned helper runs two constant _search requests inside the
# indexer container with the admin certificate that already lives there, and takes no arguments (one exact sudo rule).
WAZUH_VULN_READ = LIB + "/wazuh-vuln-read"
PAT_HANDLE = "0x81010003"
MCC_KEY_TITLE = "MCC - MCC_TOKEN_HERMES_DIAG"

# `fit <name> [n]`: name -> (path under LIFE_API, query with {n}, default n, max n). n=None: takes no number.
# Every URL is built from these constants plus a validated integer: no caller text ever reaches the URL.
# Only GET routes that read MCC's local data files (no Garmin/TrainerRoad call, no writes). Not offered:
# activity streams (fetches from Garmin), anything that POSTs.
FIT = {
    "activities":         ("fitness/activities", "days={n}&limit=2000", 28, 120),
    "rides":              ("fitness/activities", "days={n}&limit=2000", 28, 365),
    "activity-compare":   ("fitness/activity/{n}/compare", "", None, None),   # n = Garmin activity id
    "tss-weekly":         ("fitness/tss-weekly", "weeks={n}", 12, 104),
    "zones-weekly":       ("fitness/zones-weekly", "weeks={n}", 12, 52),
    "pmc":                ("fitness/pmc", "days={n}", 90, 365),
    "readiness":          ("fitness/readiness", "", None, None),
    "training-readiness": ("fitness/training-readiness", "days={n}", 30, 365),
    "training-status":    ("fitness/training-status", "days={n}", 30, 365),
    "insights":           ("fitness/insights", "days={n}", 120, 365),
    "ef-trend":           ("fitness/ef-trend", "days={n}&category=all", 180, 365),
    "power-profile":      ("fitness/power-profile", "ranges=all,ytd,d90&category=all", None, None),
    "power-records":      ("fitness/power-records", "category=all", None, None),
    "power-prs":          ("fitness/power-prs", "limit=8&category=all", None, None),
    "prs":                ("fitness/prs", "days={n}", 42, 365),
    "coach-report":       ("fitness/coach-report", "", None, None),
    "fitness-age":        ("fitness/fitness-age", "days={n}", 365, 730),
    "vo2max":             ("fitness/vo2max", "days={n}", 365, 730),
    "endurance":          ("fitness/endurance", "days={n}", 365, 730),
    "ftp":                ("health/ftp", "months={n}", 12, 36),
    "health-flags":       ("health/flags", "", None, None),
    "hrv":                ("health/hrv", "days={n}", 14, 365),
    "rhr":                ("health/rhr", "days={n}", 30, 365),
    "respiration":        ("health/respiration", "days={n}", 56, 365),
    "body-battery":       ("health/body-battery", "days={n}", 30, 365),
    "stress":             ("health/stress", "days={n}", 30, 365),
    "sleep":              ("health/sleep", "days={n}", 7, 30),
    "sleep-trend":        ("health/sleep-trend", "days={n}", 30, 365),
    "apple-sleep":        ("health/apple-sleep", "days={n}", 14, 365),
    "apple-sleep-score":  ("health/apple-sleep-score", "days={n}", 30, 365),
    "apple-hrv":          ("health/apple-hrv", "days={n}", 14, 365),
    "apple-sleep-rhr":    ("health/apple-sleep-rhr", "days={n}", 14, 365),
    "weight":             ("health/weight", "days={n}", 90, 730),
    "blood-pressure":     ("health/blood-pressure", "days={n}", 90, 730),
    "anxiety":            ("health/anxiety", "", None, None),
    "labs":               ("medical/labs", "", None, None),
}
FIT_ID_RE = re.compile(r"[0-9]{6,15}")      # Garmin activity id (fullmatch)
FIT_N_RE = re.compile(r"[0-9]{1,4}")        # day/week/month count (fullmatch)
# Columns of the `activities`/`rides` table (the raw rows carry ~50 fields + a power curve: 76 KB for 4 weeks).
ACTIVITY_COLS = ("id", "date", "start_time", "type", "name", "duration", "distance_km", "elevation_gain_m",
                 "avg_power", "norm_power", "max_power", "max20min_power", "intensity_factor", "tss", "avg_hr",
                 "max_hr", "avg_cadence", "aerobic_te", "anaerobic_te", "training_effect_label",
                 "activity_training_load", "work_kj", "hr_zones", "power_zones")

# --------------------------------------------------------------------------------------------------------
# Per-host profiles. Exact names only. Adding a container/unit here ALSO needs the matching exact line in
# sudoers/sudoers.d/60-hermes-diag (generated from this file by gen-sudoers.py).
PROFILES = {
    "hailmary": {
        "mcc": True,
        "fitness": True,
        "checkmk": True,
        "wazuh": True,
        "containers": ("tesseract-mcc-bot", "lazarus-mcc-bot", "mcc-n8n"),
        "units": ("mcc-runner.service",),
    },
}
DEFAULT_PROFILE = {"mcc": False, "fitness": False, "checkmk": False, "wazuh": False, "containers": (), "units": ()}

# Names kept for the sudoers generator and existing callers (hailmary's lists).
CONTAINERS = PROFILES["hailmary"]["containers"]
UNITS = PROFILES["hailmary"]["units"]

DOCKER = "/usr/bin/docker"
JOURNALCTL = "/usr/bin/journalctl"

# Absolute-path candidates per program; the first that exists is used. PATH is never searched.
BIN = {
    "uname": ["/usr/bin/uname", "/bin/uname"],
    "lscpu": ["/usr/bin/lscpu"],
    "free": ["/usr/bin/free"],
    "lsblk": ["/usr/bin/lsblk", "/bin/lsblk"],
    "uptime": ["/usr/bin/uptime"],
    "df": ["/usr/bin/df", "/bin/df"],
    "ps": ["/usr/bin/ps", "/bin/ps"],
    "ip": ["/usr/sbin/ip", "/usr/bin/ip", "/sbin/ip"],
    "ss": ["/usr/bin/ss", "/usr/sbin/ss"],
    "systemctl": ["/usr/bin/systemctl", "/bin/systemctl"],
    "sw_vers": ["/usr/bin/sw_vers"],
    "system_profiler": ["/usr/sbin/system_profiler"],
    "vm_stat": ["/usr/bin/vm_stat"],
    "sysctl": ["/usr/sbin/sysctl"],
    "ifconfig": ["/sbin/ifconfig"],
}

# Generic read-only commands. A step is (program, [fixed args], post-filter-or-None); ("osrelease",) reads a file.
GENERIC = {
    "hostinfo": {
        "linux": [("uname", ["-srm"], None), ("lscpu", [], None), ("free", ["-h"], None),
                  ("lsblk", ["-o", "NAME,SIZE,TYPE,MOUNTPOINT"], None), ("uptime", [], None)],
        "darwin": [("sw_vers", [], None), ("system_profiler", ["SPHardwareDataType"], "hwscrub"), ("uptime", [], None)],
    },
    "os": {
        "linux": [("osrelease",), ("uname", ["-sr"], None)],
        "darwin": [("sw_vers", [], None)],
    },
    "disk": {
        "linux": [("df", ["-h", "-x", "tmpfs", "-x", "devtmpfs", "-x", "squashfs", "-x", "overlay"], None)],
        "darwin": [("df", ["-h"], None)],
    },
    "memory": {
        "linux": [("free", ["-h"], None)],
        "darwin": [("vm_stat", [], None), ("sysctl", ["hw.memsize"], None)],
    },
    "load": {
        "linux": [("uptime", [], None)],
        "darwin": [("uptime", [], None)],
    },
    "processes": {   # names only (comm), never full command lines, which can contain secrets
        "linux": [("ps", ["-eo", "pid,user,pcpu,pmem,etime,comm", "--sort=-pcpu"], "head16")],
        "darwin": [("ps", ["-Ao", "pid,user,pcpu,pmem,etime,comm", "-r"], "head16")],
    },
    "network": {
        "linux": [("ip", ["-br", "addr"], None)],
        "darwin": [("ifconfig", ["-a"], None)],
    },
    "listening": {
        "linux": [("ss", ["-ltn"], None)],
    },
    "failed-units": {
        "linux": [("systemctl", ["--failed", "--no-legend", "--no-pager"], None)],
    },
}
OSRELEASE_KEYS = ("PRETTY_NAME", "NAME", "VERSION", "VERSION_ID", "ID")
# system_profiler's hardware overview includes identifiers that do not belong in a chat with an AI provider.
HW_DROP = re.compile(r"serial number|hardware uuid|provisioning udid|activation lock|system firmware version", re.I)

# The whole request may only use these characters. No quotes, ;, |, &, $, `, <, >, \, newline, /.
REQUEST_RE = re.compile(r"[A-Za-z0-9._ -]{1,120}")   # used with fullmatch: "$" would accept a trailing newline
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")   # used with fullmatch

REDACTIONS = [
    (re.compile(r"pst_[0-9a-f]{16,}(::[A-Za-z0-9_-]+)?"), "<redacted:proton-pat>"),
    (re.compile(r"\b[A-Za-z0-9_-]{23,28}\.[A-Za-z0-9_-]{6,7}\.[A-Za-z0-9_-]{27,}\b"), "<redacted:discord-token>"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), "<redacted:jwt>"),
    (re.compile(r"\b(sk-ant-|glpat-|ghp_|gho_|xox[bap]-|AKIA)[A-Za-z0-9_-]{8,}"), "<redacted:key>"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 <redacted>"),
    (re.compile(r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization|cookie|private[_-]?key)\b(\s*[=:]\s*|\"\s*:\s*\")[^\s\",;]+"),
     r"\1\2<redacted>"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S), "<redacted:private-key>"),
    (re.compile(r"(?<![A-Za-z0-9+/_-])(?=[A-Za-z0-9+/_-]*[A-Za-z])(?=[A-Za-z0-9+/_-]*\d)[A-Za-z0-9+/_-]{48,}={0,2}"),
     "<redacted:long-token>"),
]


class Rejected(Exception):
    """The request is not allowed (the message is safe to show to the caller)."""


def redact(text):
    for rx, repl in REDACTIONS:
        text = rx.sub(repl, text)
    return text


def cap(text):
    raw = text.encode("utf-8", "replace")
    if len(raw) <= MAX_BYTES:
        return text
    return raw[:MAX_BYTES].decode("utf-8", "ignore") + "\n[output truncated at %d bytes]\n" % MAX_BYTES


def detect_os():
    return "darwin" if sys.platform == "darwin" else "linux"


def detect_profile():
    short = socket.gethostname().split(".")[0].lower()
    return PROFILES.get(short, DEFAULT_PROFILE)


def available_commands(profile, osname):
    cmds = ["help"] + [c for c, per_os in GENERIC.items() if osname in per_os]
    if profile.get("mcc"):
        cmds += ["status", "component <name>"]
    if profile.get("checkmk"):
        cmds += ["monitoring", "monitoring-host <name>"]
    if profile.get("wazuh"):
        cmds += ["vulnerabilities", "vulnerabilities-host <name>"]
    if profile.get("containers"):
        cmds.append("container-logs <name>")
    if profile.get("units"):
        cmds.append("service-journal <unit>")
    if profile.get("fitness"):
        cmds += ["fit <name> [n]   names: " + ", ".join(sorted(FIT)),
                 "                 n = days/weeks/months (activity-compare: a Garmin activity id)"]
    return cmds


NO_ARG = set(["help", "status", "monitoring", "vulnerabilities"]) | set(GENERIC)
ONE_ARG = set(["component", "monitoring-host", "vulnerabilities-host", "container-logs", "service-journal"])


def parse(request):
    """Return (subcommand, [args]) or raise Rejected. Nothing is executed here."""
    if request is None or request.strip() == "":
        return "help", []
    if not REQUEST_RE.fullmatch(request):
        raise Rejected("request contains characters that are not allowed")
    parts = request.split()
    cmd, args = parts[0], parts[1:]
    if cmd in NO_ARG:
        if args:
            raise Rejected("%s takes no arguments" % cmd)
        return cmd, []
    if cmd == "fit":
        if not 1 <= len(args) <= 2:
            raise Rejected("usage: fit <name> [n]")
        if args[0] not in FIT:
            raise Rejected("unknown fit name (try: help)")
        path, query, default, most = FIT[args[0]]
        if args[0] == "activity-compare":
            if len(args) != 2 or not FIT_ID_RE.fullmatch(args[1]):
                raise Rejected("usage: fit activity-compare <garmin activity id>")
            return cmd, args
        if len(args) == 2:
            if default is None:
                raise Rejected("fit %s takes no number" % args[0])
            if not FIT_N_RE.fullmatch(args[1]) or not 1 <= int(args[1]) <= most:
                raise Rejected("n must be 1..%d for fit %s" % (most, args[0]))
        return cmd, args
    if cmd in ONE_ARG:
        if len(args) != 1:
            raise Rejected("%s takes exactly one argument" % cmd)
        if not NAME_RE.fullmatch(args[0]):
            raise Rejected("argument is not a valid name")
        return cmd, args
    raise Rejected("unknown subcommand (try: help)")


class KeyUnavailable(Exception):
    """This account's MCC key could not be read (the message is safe to show: it never holds a secret)."""


class Unavailable(Exception):
    """A data source did not answer (the message is safe to show)."""


def _home():
    """This account's home from the password database, never $HOME (sudo -u or a caller could point it elsewhere)."""
    return pwd.getpwuid(os.getuid()).pw_dir


def _pp(args, extra_env=None, home=None):
    home = home or _home()
    env = {"PATH": "/usr/bin:/bin", "HOME": home, "LANG": "C.UTF-8",
           "PROTON_PASS_SESSION_DIR": os.path.join(home, ".pp-session"), "PROTON_PASS_KEY_PROVIDER": "fs",
           "PROTON_PASS_NO_UPDATE_CHECK": "1", "PROTON_PASS_DISABLE_TELEMETRY": "1", "NO_COLOR": "1",
           "PROTON_PASS_AGENT_REASON": "hermes-diag: read its own MCC runner key"}
    env.update(extra_env or {})
    return subprocess.run([PASS_CLI] + list(args), env=env, capture_output=True, timeout=30)


def _view_key(pp):
    # The PAT is granted the single ITEM, not the vault: it sees no vault by name, the item is its own share. So:
    # share id by title from `share list`, then view by share id (as scripts/hermes-vault, verified 2026-10-28).
    r = pp(["share", "list", "--only-items", "true", "--output", "json"])
    if r.returncode != 0:
        return ""
    try:
        shares = {s["name"]: s["id"] for s in json.loads(r.stdout)["shares"]}
    except (ValueError, KeyError, TypeError):
        return ""
    if MCC_KEY_TITLE not in shares:
        return ""
    r = pp(["item", "view", "--share-id", shares[MCC_KEY_TITLE], "--item-title", MCC_KEY_TITLE, "--field", "note"])
    return r.stdout.decode().strip() if r.returncode == 0 else ""


def mcc_key(pp=_pp, unseal=None, reset_session=None):
    """This account's MCC runner key: from the kept pass-cli session, one PAT login only when the session is gone."""
    if pp is _pp and not (os.path.exists(PASS_CLI) and os.path.exists(UNSEAL)):
        raise KeyUnavailable("this host has no MCC key set up for hermes-diag (enable-mcc-key.sh not run)")
    key = _view_key(pp)
    if key:
        return key
    if reset_session is None:
        session = os.path.join(_home(), ".pp-session")
        subprocess.run(["/bin/rm", "-rf", session], check=False)
        os.mkdir(session, 0o700)
    else:
        reset_session()
    pat = (unseal or (lambda: subprocess.run(["/usr/bin/sudo", "-n", UNSEAL], capture_output=True, timeout=15)))()
    if pat.returncode != 0 or not pat.stdout.strip():
        raise KeyUnavailable("could not read this account's Proton Pass PAT from the TPM")
    r = pp(["login"], {"PROTON_PASS_PERSONAL_ACCESS_TOKEN": pat.stdout.decode().strip()})
    if r.returncode != 0:
        raise KeyUnavailable("Proton Pass login failed (rate limit? wait about 5 minutes and retry)")
    key = _view_key(pp)
    if not key:
        raise KeyUnavailable("logged in to Proton Pass, but the MCC key item could not be read")
    return key


def _get_json(url, key_source=None):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + (key_source or mcc_key)()})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        raise KeyUnavailable("the MCC runner refused the request (HTTP %d)" % e.code) if e.code in (401, 403) \
            else e


def _api_fetch():
    return _get_json(MCC_API)


def _fit_fetch(url):
    return _get_json(url)


def fit_url(name, arg=None):
    """URL for a parsed `fit` request: constants + a validated integer only."""
    path, query, default, most = FIT[name]
    if name == "activity-compare":
        return LIFE_API + path.format(n=int(arg))
    n = int(arg) if arg is not None else default
    return LIFE_API + path + ("?" + query.format(n=n) if query else "")


def _cell(v):
    if isinstance(v, dict):   # zones: {"z1": 91.0, ...} -> 91/42/0/0/0 (z1..zN, seconds)
        return "/".join("" if v[k] is None else ("%g" % v[k] if isinstance(v[k], (int, float)) else str(v[k]))
                        for k in sorted(v))
    if v is None:
        return ""
    return " ".join(str(v).split())   # no tabs/newlines inside a cell


def _is_ride(row):
    t = str(row.get("type", ""))
    return "cycling" in t or "biking" in t or t == "virtual_ride"


def _fit_format(name, data):
    if name in ("activities", "rides") and isinstance(data, dict):
        rows = [r for r in data.get("activities", []) if name == "activities" or _is_ride(r)]
        out = ["%d %s in the last %s days (newest first). hr_zones/power_zones = SECONDS in z1/z2/... "
               "(HR z1-z5, power z1-z7)" % (len(rows), name, data.get("days")), "\t".join(ACTIVITY_COLS)]
        out += ["\t".join(_cell(r.get(c)) for c in ACTIVITY_COLS) for r in rows]
        return "\n".join(out) + "\n"
    if name == "labs" and isinstance(data, dict):   # latest value per analyte; full point history is 106 KB
        data = {"summary": data.get("summary"),
                "analytes": [{k: v for k, v in a.items() if k != "points"} for a in data.get("analytes", [])],
                "qualitative": [{k: v for k, v in a.items() if k != "values"} for a in data.get("qualitative", [])]}
    return json.dumps(data, separators=(",", ":"), sort_keys=True, default=str) + "\n"


def _run(argv):
    """Run a FIXED argv (no shell). Returns merged stdout+stderr text."""
    p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=TIMEOUT_S, shell=False, check=False)
    return p.stdout.decode("utf-8", "replace")


HOST_STATE = {0: "UP", 1: "DOWN", 2: "UNREACHABLE"}
SERVICE_STATE = {0: "OK", 1: "WARN", 2: "CRIT", 3: "UNKNOWN"}


def _checkmk(run):
    """(hosts, services) as lists of dicts, from the helper's two JSON lines."""
    lines = run(["sudo", "-n", CHECKMK_READ]).splitlines()
    try:
        hosts, services = json.loads(lines[0]), json.loads(lines[1])
    except (ValueError, IndexError):
        raise Unavailable("CheckMK did not answer")
    hosts = [dict(zip(("name", "state", "since", "ack", "downtime"), h)) for h in hosts]
    services = [dict(zip(("host", "name", "state", "since", "ack", "downtime", "host_downtime", "output"), s))
                for s in services]
    return hosts, services


def _since(ts):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "never"


def _notes(row):
    notes = ["acknowledged"] if row["ack"] else []
    if row["downtime"] or row.get("host_downtime"):
        notes.append("planned downtime")
    return " (%s)" % ", ".join(notes) if notes else ""


def _service_line(s):
    return "- %s: %s since %s%s: %s" % (s["name"], SERVICE_STATE.get(s["state"], s["state"]), _since(s["since"]),
                                        _notes(s), " ".join(str(s["output"]).split())[:300])


def _monitoring(hosts, services):
    down = [h for h in hosts if h["state"]]
    bad = [s for s in services if s["state"]]
    out = ["CheckMK: %d hosts, %d not up; %d checks, %d not OK" % (len(hosts), len(down), len(services), len(bad))]
    out += ["HOST %s: %s since %s%s" % (h["name"], HOST_STATE.get(h["state"], h["state"]), _since(h["since"]), _notes(h))
            for h in sorted(down, key=lambda h: h["name"])]
    for host in sorted(set(s["host"] for s in bad)):
        out.append("%s:" % host)
        rows = [s for s in bad if s["host"] == host]
        out += [_service_line(s) for s in sorted(rows, key=lambda s: ({2: 0, 1: 1}.get(s["state"], 2), s["name"]))]
    out.append("All monitored hosts: " + ", ".join(sorted(h["name"] for h in hosts)))
    return "\n".join(out) + "\n"


def _monitoring_host(name, hosts, services):
    host = {h["name"]: h for h in hosts}.get(name)
    if host is None:
        raise Rejected("no such monitored host. Hosts: " + ", ".join(sorted(h["name"] for h in hosts)))
    rows = [s for s in services if s["host"] == name]
    bad = [s for s in rows if s["state"]]
    out = ["%s: %s since %s%s; %d checks, %d not OK" % (name, HOST_STATE.get(host["state"], host["state"]),
                                                       _since(host["since"]), _notes(host), len(rows), len(bad))]
    out += [_service_line(s) for s in sorted(rows, key=lambda s: (not s["state"], s["name"]))]
    return "\n".join(out) + "\n"


SEVERITIES = ("Critical", "High", "Medium", "Low")
_VULN_TEXT = re.compile(r"[^A-Za-z0-9._+:~-]")


def _vt(value, most=60):
    """A package name, version or CVE id from the index, safe to print on one line."""
    return _VULN_TEXT.sub("", str(value))[:most]


def _wazuh(run):
    """(total, {host: {severity: count}}, {host: [package rows]}) from the helper's two JSON lines."""
    lines = run(["sudo", "-n", WAZUH_VULN_READ]).splitlines()
    try:
        counts, worst = json.loads(lines[0]), json.loads(lines[1])
        total = int(counts["hits"]["total"]["value"])
        per_host = dict((_vt(b["key"]), dict((str(s["key"]), int(s["doc_count"])) for s in b["s"]["buckets"]))
                        for b in counts["aggregations"]["h"]["buckets"])
        packages = dict((_vt(b["key"]), b["p"]["buckets"]) for b in worst.get("aggregations", {}).get("h", {})
                        .get("buckets", []))
    except (ValueError, IndexError, KeyError, TypeError, AttributeError):
        raise Unavailable("Wazuh did not answer")
    return total, per_host, packages


def _sev_counts(sev):
    other = sum(n for k, n in sev.items() if k not in SEVERITIES)
    return ", ".join("%d %s" % (sev.get(k, 0), k.lower()) for k in SEVERITIES) + (", %d unrated" % other if other else "")


def _vulnerabilities(total, per_host):
    fleet = {}
    for sev in per_host.values():
        for k, n in sev.items():
            fleet[k] = fleet.get(k, 0) + n
    out = ["Wazuh: %d known vulnerabilities on %d hosts: %s" % (total, len(per_host), _sev_counts(fleet)),
           "(packages installed on the hosts; container images are not included)"]
    order = sorted(per_host, key=lambda h: (-per_host[h].get("Critical", 0), -per_host[h].get("High", 0), h))
    out += ["- %s: %s" % (h, _sev_counts(per_host[h])) for h in order]
    return "\n".join(out) + "\n"


def _vulnerabilities_host(name, per_host, packages):
    if name not in per_host:
        raise Rejected("no such host in Wazuh. Hosts: " + ", ".join(sorted(per_host)))
    rows = packages.get(name, [])
    out = ["%s: %s" % (name, _sev_counts(per_host[name])),
           "Worst %d packages by score (Critical and High only):" % len(rows)]
    for r in rows:
        try:
            sev = dict((str(s["key"]), int(s["doc_count"])) for s in r["s"]["buckets"])
            version = r["v"]["buckets"][0]["key"] if r["v"]["buckets"] else "?"
            cves = [_vt(c["key"], 24) for c in r["c"]["buckets"]]
            more = int(r["doc_count"]) - len(cves)
            score = r["m"]["value"]
            out.append("- %s %s: %d critical, %d high, worst score %s: %s%s" % (
                _vt(r["key"]), _vt(version, 40), sev.get("Critical", 0), sev.get("High", 0),
                "%.1f" % score if isinstance(score, (int, float)) else "?", ", ".join(cves),
                " and %d more" % more if more > 0 else ""))
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return "\n".join(out) + "\n"


def _resolve(name, exists):
    for cand in BIN[name]:
        if exists(cand):
            return cand
    return None


def _post(kind, text):
    if kind == "head16":
        return "\n".join(text.splitlines()[:16]) + "\n"
    if kind == "hwscrub":
        return "\n".join(l for l in text.splitlines() if not HW_DROP.search(l)) + "\n"
    return text


def _osrelease(read=None):
    try:
        with open("/etc/os-release") as f:
            lines = f.read().splitlines()
    except OSError:
        return "(no /etc/os-release)\n"
    keep = [l for l in lines if l.split("=", 1)[0] in OSRELEASE_KEYS]
    return "\n".join(keep) + "\n"


def _generic(cmd, run, osname, exists):
    steps = GENERIC[cmd].get(osname)
    if not steps:
        raise Rejected("%s is not available on this OS" % cmd)
    out = []
    for step in steps:
        if step[0] == "osrelease":
            out.append(_osrelease())
            continue
        name, args, post = step
        path = _resolve(name, exists)
        if path is None:
            out.append("(%s is not installed on this host)\n" % name)
            continue
        out.append("$ %s %s\n" % (name, " ".join(args)))
        text = _post(post, run([path] + args))
        if osname == "darwin":   # defence in depth: no macOS identifiers in any output
            text = _post("hwscrub", text)
        out.append(text)
    return "".join(out)


def execute(cmd, args, api_fetch=_api_fetch, run=_run, profile=None, osname=None, exists=os.path.exists,
            fit_fetch=_fit_fetch):
    profile = profile if profile is not None else detect_profile()
    osname = osname or detect_os()

    if cmd == "help":
        return "Commands available on this host:\n  " + "\n  ".join(available_commands(profile, osname)) + "\n"

    if cmd in GENERIC:
        return _generic(cmd, run, osname, exists)

    if cmd in ("status", "component"):
        if not profile.get("mcc"):
            raise Rejected("%s is not available on this host" % cmd)
        comps_all = api_fetch().get("components", [])
        if cmd == "status":
            bad = [c for c in comps_all if str(c.get("status", "")).lower() not in ("ok", "expected_offline")]
            bad.sort(key=lambda c: (c.get("status") != "fail", c.get("name", "")))
            lines = ["%d components; %d ok; %d not ok" % (len(comps_all), len(comps_all) - len(bad), len(bad))]
            for c in bad:
                lines.append("- %s [%s] severity=%s host=%s since=%s detail=%s" % (
                    c.get("name"), c.get("status"), c.get("severity"), c.get("host"), c.get("since"),
                    str(c.get("detail") or c.get("message") or "")[:300]))
            return "\n".join(lines) + "\n"
        comps = {c.get("name"): c for c in comps_all}
        if args[0] not in comps:
            raise Rejected("no such component")
        return json.dumps(comps[args[0]], indent=2, sort_keys=True, default=str) + "\n"

    if cmd in ("monitoring", "monitoring-host"):
        if not profile.get("checkmk"):
            raise Rejected("%s is not available on this host" % cmd)
        hosts, services = _checkmk(run)
        return _monitoring(hosts, services) if cmd == "monitoring" else _monitoring_host(args[0], hosts, services)

    if cmd in ("vulnerabilities", "vulnerabilities-host"):
        if not profile.get("wazuh"):
            raise Rejected("%s is not available on this host" % cmd)
        total, per_host, packages = _wazuh(run)
        return _vulnerabilities(total, per_host) if cmd == "vulnerabilities" \
            else _vulnerabilities_host(args[0], per_host, packages)

    if cmd == "fit":
        if not profile.get("fitness"):
            raise Rejected("fit is not available on this host")
        return _fit_format(args[0], fit_fetch(fit_url(args[0], args[1] if len(args) > 1 else None)))

    if cmd == "container-logs":
        allowed = profile.get("containers", ())
        if args[0] not in allowed:
            raise Rejected("container is not in the allowlist: " + (", ".join(allowed) or "(none on this host)"))
        return run(["sudo", "-n", DOCKER, "logs", "--tail", "200", args[0]])

    if cmd == "service-journal":
        allowed = profile.get("units", ())
        if args[0] not in allowed:
            raise Rejected("unit is not in the allowlist: " + (", ".join(allowed) or "(none on this host)"))
        return run(["sudo", "-n", JOURNALCTL, "-u", args[0], "-n", "200", "--no-pager", "-o", "short-iso"])

    raise Rejected("unknown subcommand")  # unreachable: parse() already filtered


def handle(request, api_fetch=None, run=_run, profile=None, osname=None, exists=os.path.exists,
           fit_fetch=None):
    """Full pipeline for one request. Returns (exit_code, text, outcome)."""
    # Looked up at call time (not bound as defaults), so a test that replaces _api_fetch/_fit_fetch really does;
    # before 2026-11-12 the main() test reached the live runner on the build host.
    api_fetch = api_fetch or _api_fetch
    fit_fetch = fit_fetch or _fit_fetch
    try:
        cmd, args = parse(request)
        out = execute(cmd, args, api_fetch, run, profile, osname, exists, fit_fetch)
        return 0, cap(redact(out)), "ok"
    except Rejected as e:
        return 2, "hermes-diag: rejected: %s\n" % e, "rejected"
    except KeyUnavailable as e:
        return 3, "hermes-diag: MCC key: %s\n" % e, "error"
    except Unavailable as e:
        return 3, "hermes-diag: %s\n" % e, "error"
    except subprocess.TimeoutExpired:
        return 3, "hermes-diag: command timed out\n", "timeout"
    except Exception as e:  # never leak a traceback (it can contain paths/arguments)
        return 3, "hermes-diag: error: %s\n" % type(e).__name__, "error"


def audit(request, client, outcome, nbytes, ms):
    shown = (request or "")[:120].encode("ascii", "backslashreplace").decode()
    syslog.openlog("hermes-diag", syslog.LOG_PID, syslog.LOG_AUTH)
    syslog.syslog(syslog.LOG_NOTICE if outcome == "ok" else syslog.LOG_WARNING,
                  "user=%s host=%s client=%s outcome=%s bytes=%d ms=%d request=%r" % (
                      os.environ.get("USER", "hermes-diag"), socket.gethostname().split(".")[0], client,
                      outcome, nbytes, ms, shown))


def main():
    request = os.environ.get("SSH_ORIGINAL_COMMAND")
    client = (os.environ.get("SSH_CLIENT") or "unknown").split()[0]
    t0 = time.monotonic()
    code, text, outcome = handle(request)
    audit(request, client, outcome, len(text), int((time.monotonic() - t0) * 1000))
    sys.stdout.write(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
