---
revision: 3
updated: 2026-12-06 15:45
---

# herdr-app-status (Hermes plugin)

Author: TARS (Emmanuel Loaiza)

## 1. What it does

Makes a Hermes terminal show in **herdr-app's Agents list** with its status: `working` (with your message as the note), `idle` when the turn ends, `blocked` while Hermes waits for your approval. herdr-app lists only programs that report a status with the OSC 7501 escape code; Claude Code does that itself, Hermes does not.

`herdr integration install hermes` does NOT cover this: it is for the other herdr (the terminal manager, `HERDR_ENV=1`) and only reports a session id.

## 2. Install (per host)

1. `scripts/onboarding/scripts/dotfiles/create-managed-symlinks.sh` links `__init__.py` and `plugin.yaml` into `~/.hermes/plugins/herdr-app-status/` (only when `~/.hermes` exists).
2. `hermes plugins enable herdr-app-status` (answer No to the tool-override question: it adds no tools).
3. Hermes v0.23+: add `HC_TERMINAL_ID` to `terminal.client_env_passthrough` in `~/.hermes/config.yaml` (a list; one line per name). Without it the plugin stays silent, because the gateway can't tell which terminal a chat belongs to.
4. Quit every Hermes terminal, stop the background gateway (`hermes gateway stop`), then start Hermes again. The gateway loads plugins only at start, and a session's client environment is fixed when the session is created. The status appears as soon as Hermes opens (v1.2.0).

## 3. How

Hooks: `pre_llm_call` (turn start) → working, `on_session_end` (turn end) → idle, `pre_approval_request` → blocked/permission, `post_approval_response` → working, exit → clear. Writes `ESC ] 7501 ; state=…:app=hermes[:kind=…][:msg=<base64>] ESC \` only for the cli/tui platforms and not for sub-agents. Format copied from Claude Code's own writer.

Where it writes:
- **Hermes v0.23+ (chats run in the background gateway, no tty):** the session's own `HC_TERMINAL_ID`, sent by the client through `terminal.client_env_passthrough` and read with `agent.session_client_env.bound_client_env()`. The plugin asks `hc get <id>` for the terminal's process and writes to that process's pty (`/proc/<pid>/fd/0`, must be `/dev/pts/*`). The gateway's own inherited `HC_TERMINAL_ID` is never used: it names whichever terminal started the gateway. With several Hermes tabs, each session writes to its own tab.
- **Classic in-process CLI (v0.21):** `/dev/tty`, when `HC_TERMINAL_ID` is set.

**At launch (v1.2.0):** Hermes has no hook for an opened session; the first hook fires at the first message. But the chat client process loads this plugin when it starts and owns the terminal, so `register()` writes `idle` to `/dev/tty` right away. Only for an interactive chat: `hermes` or `hermes chat` with options only, stdin and stdout on a tty, `HC_TERMINAL_ID` set, not the gateway. Other commands (`hermes plugins list`, `hermes -z …`) stay silent. On exit the client clears its status.

## 4. Tested

2026-11-07 on tars, Hermes v0.21.1, herdr-app 0.1.13 / herdr-core 0.1.18: a throwaway `hc run` Hermes reported `working` with the message, then `idle`; on exit herdr removed it. Not tested: `blocked` (no approval prompt was triggered), case.

2026-12-06 on tars, Hermes v0.23.0, plugin v1.1.0: plugin loaded in a test script with a bound client env pointing at a throwaway `hc run` terminal: idle → working (with message) → idle → clear on exit, all seen by `hc get`. A session with no or a malformed id stays silent. Live test in a real Hermes tab: see the revision history.

2026-12-06, plugin v1.2.0, throwaway `hc run --bg hermes` tabs: `idle` reported about 1 s after launch with no message sent; after ctrl+d the status was cleared; `hermes plugins list` in a tab reported nothing. Earlier the same day (v1.1.0) a real tab went working → idle on a message. Not tested: `blocked`, case, the TUI (`--tui`).

## Revision History

| Rev | Date | Commit | Change |
|---|---|---|---|
| 1 | 2026-11-07 21:30 | (this revision) | First version. |
| 2 | 2026-12-06 15:10 | (this revision) | v1.1.0: works with Hermes v0.23, where chats run in the background gateway (hermes-config#2). Writes to the session's own terminal via `client_env_passthrough` + `hc get`; install step 3 added. |
| 3 | 2026-12-06 15:45 | (this revision) | v1.2.0: status `idle` as soon as Hermes opens, not only from the first message. |
