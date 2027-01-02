---
revision: 2
updated: 2027-01-01 21:20
---

# home-assistant

Small helpers that talk to Home Assistant from a desktop.

## ha-switch.sh (v1.1.0)

Turns one Home Assistant switch on or off, or flips it, and shows a desktop notice. Made for a keyboard shortcut.

```
ha-switch.sh <on|off|toggle> <switch entity> [label]
ha-switch.sh toggle switch.kasa_office_sempra_montors "Sempra monitor"
```

`ha-switch-on.sh <switch entity> [label]` is kept for old shortcuts; it runs `ha-switch.sh on`.

- **Shortcut on case:** `Super + Ctrl + M` flips the Sempra monitor plug: on when it is off, off when it is on
  (`.config/hypr/bindings.lua`, case only). The notice says which way it went.
- **Turning it off cuts case's wired network.** The network adapter sits inside that monitor, so the laptop moves to
  Wi-Fi at that moment. For the same reason nothing on the network can be the trigger for turning it on.
- **Secret:** the Home Assistant token (`homeassistant - HASS_TOKEN`) is read from Proton Pass at run time with the
  computer's own token (`pp_load`). Nothing is stored on disk and the token never appears on a command line.
- **Limits:** only `switch.*` entities. `toggle` leaves a switch alone when Home Assistant reports anything other
  than `on` or `off` (unavailable, unknown, no answer).
- **Address:** `https://ha.home.elikesbikes.com` (override with `HA_URL`).
- **Log:** syslog tag `ha-switch` (entity, action and result).
- **Check:** after the call it reads the switch state for up to 20 s and reports a failure when it is not the wanted
  one. Home Assistant shows this plug's new state about 7 s after the command (measured 2027-01-01); v1.0.0 waited
  5 s and called a working switch-off a failure.

## Tested (2027-01-01, v1.1.0)

Run on case through Hyprland itself (`hyprctl eval "hl.dispatch(hl.dsp.exec_cmd(...))"`), so with the desktop's
environment: toggle on to off, toggle off to on, `ha-switch-on.sh` while on, and a switch that does not exist (left
alone, failure notice). Plug state confirmed in Home Assistant each time. Wrong action, a non-switch entity and a
malformed name are refused. Not tested: the physical key press.

## History

| Rev | Date | Change |
|---|---|---|
| 2 | 2027-01-01 21:20 | `ha-switch.sh` 1.1.0: on, off and toggle; the case shortcut now flips the plug; state check 20 s instead of 5 s. `ha-switch-on.sh` is a wrapper. |
| 1 | 2027-01-01 21:05 | Created: `ha-switch-on.sh` 1.0.0 and the case shortcut. |
