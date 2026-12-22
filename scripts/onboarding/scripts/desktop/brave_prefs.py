#!/usr/bin/env python3
"""Copy the Brave settings that Brave Sync leaves out (helper of sync_brave.sh).

  export            print tars's values as JSON (stdout)
  apply             read that JSON (stdin), write it into this host's profile; Brave must be closed
  check             read that JSON (stdin), list what differs; exit 1 if anything does
  has-chain         exit 0 if this profile has joined a Brave Sync chain
  unpacked          list the home-folder unpacked extensions, one path per line

Only the keys below travel. Cookies, logins, history, wallet, rewards and the sync code itself never do.
BRAVE_DIR overrides the profile root (tests).
"""
import json
import os
import shutil
import sys
import time

ROOT = os.environ.get("BRAVE_DIR") or os.path.expanduser("~/.config/BraveSoftware/Brave-Browser")
PREFS = os.path.join(ROOT, "Default", "Preferences")
BACKUPS = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "onboarding/backups/brave")

KEYS = [
    # what Brave Sync carries: a new device starts with bookmarks only
    *(f"sync.{t}" for t in ("keep_everything_synced", "apps", "autofill", "bookmarks", "extensions", "passwords", "payments",
                            "preferences", "reading_list", "saved_tab_groups", "tabs", "themes", "typed_urls")),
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
SYNC_PREFIX = "sync."
UNPACKED = 4  # Chromium's ManifestLocation::kUnpacked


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


def unpacked(prefs):
    home = os.path.expanduser("~") + "/"
    found = get(prefs, "extensions.settings") or {}
    return {i: e for i, e in found.items() if e.get("location") == UNPACKED and e.get("path", "").startswith(home)}


def has_chain(prefs):
    return bool(get(prefs, "brave_sync_v2.seed"))


def running():
    """SingletonLock is a link named <host>-<pid>; it stays behind after a crash, so the pid is checked too."""
    try:
        pid = os.readlink(os.path.join(ROOT, "SingletonLock")).rsplit("-", 1)[1]
        with open(f"/proc/{pid}/comm", encoding="utf-8") as f:
            return f.read().startswith("brave")
    except (OSError, IndexError):
        return False


def wanted(data, prefs):
    """The sync.* choices only mean something once this profile is in the chain."""
    return {k: v for k, v in data["prefs"].items() if has_chain(prefs) or not k.startswith(SYNC_PREFIX)}


def differences(data, prefs):
    out = [k for k, v in wanted(data, prefs).items() if get(prefs, k) != v]
    have = unpacked(prefs)
    out += [f"extension {e['path']}" for i, e in data["unpacked"].items() if i not in have]
    if not has_chain(prefs):
        out.append("not in the Brave Sync chain")
    return out


def apply(data):
    if running():
        sys.exit("Brave is running here: it would overwrite the change when it closes")
    prefs = load()
    os.makedirs(BACKUPS, mode=0o700, exist_ok=True)
    backup = os.path.join(BACKUPS, "Preferences.Default." + time.strftime("%Y%m%d_%H%M%S") + ".bak")
    shutil.copy2(PREFS, backup)
    os.chmod(backup, 0o600)
    for old in sorted(f for f in os.listdir(BACKUPS) if f.startswith("Preferences.Default."))[:-3]:
        os.remove(os.path.join(BACKUPS, old))
    for key, value in wanted(data, prefs).items():
        put(prefs, key, value)
    for ext, entry in data["unpacked"].items():
        prefs.setdefault("extensions", {}).setdefault("settings", {})[ext] = entry
    tmp = PREFS + ".sync_brave"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(prefs, f, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, PREFS)
    print(f"settings written, previous file kept as {backup}")


def main():
    cmd = sys.argv[1] if len(sys.argv) == 2 else ""
    if cmd == "export":
        prefs = load()
        json.dump({"prefs": {k: get(prefs, k) for k in KEYS}, "unpacked": unpacked(prefs)}, sys.stdout)
    elif cmd == "apply":
        apply(json.load(sys.stdin))
    elif cmd == "check":
        diff = differences(json.load(sys.stdin), load())
        print("\n".join(f"  differs: {d}" for d in diff) or "  same as tars")
        sys.exit(bool(diff))
    elif cmd == "has-chain":
        sys.exit(not has_chain(load()))
    elif cmd == "unpacked":
        print("\n".join(e["path"] for e in unpacked(load()).values()))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
