---
revision: 1
updated: 2027-01-01 21:05
---

# home-assistant

Small helpers that talk to Home Assistant from a desktop.

## ha-switch-on.sh (v1.0.0)

Turns on one Home Assistant switch and shows a desktop notice. Made for a keyboard shortcut.

```
ha-switch-on.sh <switch entity> [label]
ha-switch-on.sh switch.kasa_office_sempra_montors "Sempra monitor"
```

- **Shortcut on case:** `Super + Ctrl + M` turns on the Sempra monitor plug (`.config/hypr/bindings.lua`, case only).
  The monitor's network adapter has no power while the plug is off, so nothing on the network can be the trigger.
- **Secret:** the Home Assistant token (`homeassistant - HASS_TOKEN`) is read from Proton Pass at run time with the
  computer's own token (`pp_load`). Nothing is stored on disk and the token never appears on a command line.
- **Limits:** only `switch.*` entities, only "turn on".
- **Address:** `https://ha.home.elikesbikes.com` (override with `HA_URL`).
- **Log:** syslog tag `ha-switch-on` (entity and result).
- **Check:** after the call it reads the switch state for up to 5 s and reports a failure when it is not `on`.

## History

| Rev | Date | Change |
|---|---|---|
| 1 | 2027-01-01 21:05 | Created: `ha-switch-on.sh` 1.0.0 and the case shortcut. |
