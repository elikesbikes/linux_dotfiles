#!/usr/bin/env python3
"""Copy the Brave settings that Brave Sync leaves out (helper of sync_brave.sh).

  export            print tars's values as JSON (stdout)
  apply             read that JSON (stdin), write it into this host's profile; Brave must be closed
  check             read that JSON (stdin), list what differs; exit 1 if anything does
  has-chain         exit 0 if this profile has joined a Brave Sync chain
  has-key           exit 0 if Brave has made its keyring entry here (it does on its first start)
  code-out          write the sync code to stdout, into a pipe only
  code-in           read the sync code (stdin) and store it, locked with this host's keyring; Brave must be closed

The sync code opens everything in the chain, passwords included. It exists in clear only in memory and in the pipe
between code-out and code-in. Brave keeps it as os_crypt "v11": AES-128-CBC, key from the keyring entry "Brave Safe
Storage". With the code and sync.has_setup_completed in place, Brave joins the chain by itself at its next start
(brave-core components/sync/service/brave_sync_service_impl.cc: OnEncryptorReady, OnEngineInitialized).

Only the keys below travel. Cookies, logins, history, wallet and rewards never do.
BRAVE_DIR overrides the profile root (tests).
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.environ.get("BRAVE_DIR") or os.path.expanduser("~/.config/BraveSoftware/Brave-Browser")
PREFS = os.path.join(ROOT, "Default", "Preferences")
BACKUPS = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "onboarding/backups/brave")

KEYS = [
    # Proton Pass does the passwords: Brave's own saving and card filling stay as on tars
    "credentials_enable_service", "credentials_enable_autosignin", "autofill.credit_card_enabled",
    "autofill.payment_cvc_storage", "payments.can_make_payment_enabled",
    # look and start-up
    "bookmark_bar.show_on_all_tabs", "bookmark_bar.visibility_state", "browser.show_home_button",
    "session.restore_on_startup", "session.startup_urls", "brave.new_tab_page.shows_options",
    "brave.enable_window_closing_confirm", "brave.wayback_machine_enabled",
    # privacy, language
    "https_first_balanced_mode_enabled", "https_only_mode_enabled", "https_only_mode_auto_enabled", "search.suggest_enabled",
    "intl.accept_languages", "intl.selected_languages", "translate_blocked_languages",
    # extensions
    "extensions.ui.developer_mode", "extensions.pinned_extensions",
]
# "Sync everything" on, always (owner, 2026-12-22), whatever tars has: a new device starts with bookmarks and passwords only
ALWAYS = {"sync.keep_everything_synced": True}
SYNC_ACTIVE = 3  # Brave's own status once the first download is done; 2 is still starting
SEED = "brave_sync_v2.seed"
CODE = re.compile(r"[a-z]+( [a-z]+){23}")


def load():
    with open(PREFS, encoding="utf-8") as f:
        return json.load(f)


def get(d, key):
    for part in key.split("."):
        if not isinstance(d, dict) or part not in d:
            return None
        d = d[part]
    return d


def put(d, key, value):
    *parents, last = key.split(".")
    for part in parents:
        d = d.setdefault(part, {})
    if value is None:
        d.pop(last, None)
    else:
        d[last] = value


def has_chain(prefs):
    return bool(get(prefs, SEED))


def running():
    """SingletonLock is a link named <host>-<pid>; it stays behind after a crash, so the pid is checked too."""
    try:
        pid = os.readlink(os.path.join(ROOT, "SingletonLock")).rsplit("-", 1)[1]
        with open(f"/proc/{pid}/comm", encoding="utf-8") as f:
            return f.read().startswith("brave")
    except (OSError, IndexError):
        return False


def wanted(data, prefs):
    """The sync choice only means something once this profile is in the chain."""
    return {**data["prefs"], **(ALWAYS if has_chain(prefs) else {})}


def bookmarks():
    def count(node):
        return (node.get("type") == "url") + sum(count(c) for c in node.get("children", []))
    try:
        with open(os.path.join(ROOT, "Default", "Bookmarks"), encoding="utf-8") as f:
            return sum(count(v) for v in json.load(f)["roots"].values() if isinstance(v, dict))
    except FileNotFoundError:
        return 0


def store_extensions(prefs):
    found = get(prefs, "extensions.settings") or {}
    return sorted(i for i, e in found.items() if e.get("location") == 1)  # 1 = installed from the store


def differences(data, prefs):
    out = [k for k, v in wanted(data, prefs).items() if get(prefs, k) != v]
    if not has_chain(prefs):
        return out + ["not in the Brave Sync chain"]
    if get(prefs, "sync.feature_status_for_sync_to_signin") != SYNC_ACTIVE:
        out.append("Brave Sync is still starting")
    if bookmarks() != data["bookmarks"]:
        out.append(f"bookmarks: {bookmarks()} here, {data['bookmarks']} on tars")
    out += [f"store extension {i} missing" for i in data["extensions"] if i not in store_extensions(prefs)]
    return out


def keyring_secret():
    """Brave's keyring entry, or None. A locked keyring makes secret-tool wait for a prompt: give up instead."""
    try:
        out = subprocess.run(["secret-tool", "lookup", "application", "brave"], capture_output=True, timeout=15, check=False)
    except FileNotFoundError:
        sys.exit("secret-tool is missing here (libsecret; libsecret-tools on Ubuntu)")
    except subprocess.TimeoutExpired:
        sys.exit("the keyring does not answer here: is the desktop logged in and unlocked?")
    return out.stdout or None


def cipher():
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    except ImportError:
        sys.exit("python cryptography is missing here (python-cryptography; python3-cryptography on Ubuntu)")
    secret = keyring_secret()
    if not secret:
        sys.exit("no Brave entry in the keyring here: open Brave once first")
    # the fixed salt, single round and blank IV are Chromium's own (os_crypt on Linux), not a choice made here
    key = PBKDF2HMAC(algorithm=hashes.SHA1(), length=16, salt=b"saltysalt", iterations=1).derive(secret)  # noqa: S303
    return Cipher(algorithms.AES(key), modes.CBC(b" " * 16))


def unlock_code(stored):
    raw = base64.b64decode(stored)
    if raw[:3] != b"v11":
        sys.exit("the sync code is stored in a format this script does not know")
    dec = cipher().decryptor()
    clear = dec.update(raw[3:]) + dec.finalize()
    code = clear[: -clear[-1]].decode("ascii", "replace")
    if not CODE.fullmatch(code):
        sys.exit("could not unlock the sync code with this keyring")
    return code


def lock_code(code):
    pad = 16 - len(code) % 16
    enc = cipher().encryptor()
    return base64.b64encode(b"v11" + enc.update(code.encode() + bytes([pad]) * pad) + enc.finalize()).decode()


def code_out():
    if sys.stdout.isatty():
        sys.exit("code-out writes a secret: only into a pipe")
    stored = get(load(), SEED)
    if not stored:
        sys.exit("this profile is not in a sync chain")
    sys.stdout.write(unlock_code(stored))


def code_in():
    code = sys.stdin.read().strip()
    if not CODE.fullmatch(code):
        sys.exit("that is not a sync code")
    prefs = load_closed()
    if has_chain(prefs):
        sys.exit("this profile is already in a sync chain")
    put(prefs, SEED, lock_code(code))
    put(prefs, "sync.has_setup_completed", True)
    save(prefs)
    print("sync code stored, Brave joins the chain at its next start")


def load_closed():
    if running():
        sys.exit("Brave is running here: it would overwrite the change when it closes")
    return load()


def save(prefs):
    tmp = PREFS + ".sync_brave"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(prefs, f, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, PREFS)


def apply(data):
    prefs = load_closed()
    os.makedirs(BACKUPS, mode=0o700, exist_ok=True)
    backup = os.path.join(BACKUPS, "Preferences.Default." + time.strftime("%Y%m%d_%H%M%S") + ".bak")
    shutil.copy2(PREFS, backup)
    os.chmod(backup, 0o600)
    for old in sorted(f for f in os.listdir(BACKUPS) if f.startswith("Preferences.Default."))[:-3]:
        os.remove(os.path.join(BACKUPS, old))
    for key, value in wanted(data, prefs).items():
        put(prefs, key, value)
    save(prefs)
    print(f"settings written, previous file kept as {backup}")


def main():
    cmd = sys.argv[1] if len(sys.argv) == 2 else ""
    if cmd == "export":
        prefs = load()
        json.dump({"prefs": {k: get(prefs, k) for k in KEYS}, "bookmarks": bookmarks(),
                   "extensions": store_extensions(prefs)}, sys.stdout)
    elif cmd == "apply":
        apply(json.load(sys.stdin))
    elif cmd == "check":
        diff = differences(json.load(sys.stdin), load())
        print("\n".join(f"  differs: {d}" for d in diff) or "  same as tars")
        sys.exit(bool(diff))
    elif cmd == "has-chain":
        sys.exit(not has_chain(load()))
    elif cmd == "has-key":
        sys.exit(not keyring_secret())
    elif cmd == "code-out":
        code_out()
    elif cmd == "code-in":
        code_in()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
