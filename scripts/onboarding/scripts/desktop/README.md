# Desktop

GUI applications, installed from official sources across three mechanisms (apt, snap, flatpak). Each installer is idempotent and writes its own state marker.

## 1. Scripts

| Script | Mechanism | Applications |
|--------|-----------|--------------|
| `install_desktop_native_apps.sh` | apt / official `.deb` | Timeshift, Kitty, Spotify (official APT repo), RustDesk (`.deb`) |
| `install_desktop_snap_apps.sh` | snap | Todoist |
| `install_desktop_flatpak_apps.sh` | flatpak (Flathub) | BlueBubbles, SyncThingy, Yubico Authenticator, Clapgrep, Warehouse, Stimulator, Resources, Cryptomator |

## 2. Notes

- Official sources only; APT is preferred for native packages
- Spotify is installed via its official APT repository with a signed-by keyring
- RustDesk is installed from a pinned official `.deb` release
- Desktop installs are isolated from CLI tooling
- State markers: `desktop_native`, `desktop_snap`, `desktop_flatpak`

## 3. Brave on a new desktop: `sync_brave.sh`

Standalone, not in the master menu. Run it **on tars**, the source of truth, for every new desktop:

```bash
~/scripts/onboarding/scripts/desktop/sync_brave.sh <host>           # set it up, safe to run again
~/scripts/onboarding/scripts/desktop/sync_brave.sh <host> --check   # only list what differs
```

1. Installs Brave if missing (Omarchy only; elsewhere install it first).
2. Joins the Brave Sync chain if the host is not in it: you copy the 25-word code on tars, the script puts it in the
   host's clipboard, you paste it there. The code is never written to a file, shown or logged.
3. Asks before closing Brave on the host, copies the settings listed in `brave_prefs.py` (the previous `Preferences`
   goes to `~/.local/state/onboarding/backups/brave/`, last 3 kept) and installs your own extensions
   from the `brave-extensions` GitLab repo (its `install.sh`).
4. Makes Brave the default browser, opens it and compares again.

Brave Sync itself then brings bookmarks, store extensions, history and open tabs. **Not copied, on purpose:** cookies
and site logins (sign in again), wallet, rewards. To carry another setting, add its key to `KEYS` in `brave_prefs.py`.

Tests: `python3 test_brave_prefs.py`.

## 4. Verification

```bash
bash ../verify/verify_desktop.sh
```
