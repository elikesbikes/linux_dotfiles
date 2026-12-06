"""Report Hermes turn status to herdr-app, so Hermes shows in its Agents list.

herdr-app lists a terminal as an agent only when its program reports a status
with OSC 7501 (herdr-core asks with `ESC ] 7501 ; ?`). Claude Code does this
natively; Hermes does not, and herdr's own `herdr integration install hermes`
targets the other herdr (the terminal manager, HERDR_ENV=1) and only reports a
session id. This plugin fills the gap for herdr-app terminals (HC_TERMINAL_ID).

Wire format, the same fields Claude Code writes (checked in its binary and with
a test terminal on 2026-11-07):
    ESC ] 7501 ; state=<working|idle|blocked>:app=hermes[:kind=permission][:msg=<base64>] ESC \\
and `state=clear` when Hermes exits.

Since Hermes v0.23 a terminal chat runs in the background gateway (`gateway run`, no tty), so
/dev/tty is not this chat's terminal there. v1.1.0: the client sends its HC_TERMINAL_ID to the
gateway for its own session (`terminal.client_env_passthrough: [HC_TERMINAL_ID]` in config.yaml,
read here with `bound_client_env()`), and the plugin writes to that terminal's pty, found with
`hc get <id>` (the pty behind the terminal's own process). The gateway's inherited
HC_TERMINAL_ID is never used: it names whichever terminal started the gateway.

Lives in linux_dotfiles (.hermes/plugins/herdr-app-status), linked into
~/.hermes/plugins by create-managed-symlinks.sh, enabled with
`hermes plugins enable herdr-app-status`.
"""

from __future__ import annotations

import atexit
import base64
import json
import os
import re
import shutil
import subprocess
import sys

_APP = "hermes"
_INTERACTIVE = {"cli", "tui"}
_MSG_MAX = 160
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_TID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_last: dict[str, str] = {}   # terminal id -> last state written
_pty: dict[str, str] = {}    # terminal id -> /dev/pts/N
_state = {"registered_exit": False}


def _client_env():
    """This session's client environment inside the gateway, or None outside one."""
    try:
        from agent.session_client_env import bound_client_env
    except Exception:
        return None
    try:
        return bound_client_env()
    except Exception:
        return None


def _hc() -> str | None:
    return shutil.which("hc") or next(
        (p for p in (os.path.expanduser("~/.local/bin/hc"),) if os.access(p, os.X_OK)), None)


def _lookup_pty(tid: str) -> str | None:
    """The pty of herdr-app terminal `tid`: fd 0 of the process herdr-core started in it."""
    hc = _hc()
    if not hc:
        return None
    try:
        done = subprocess.run([hc, "get", tid, "--json"], capture_output=True, timeout=2,
                              stdin=subprocess.DEVNULL, check=False)
        pid = int(json.loads(done.stdout or b"{}").get("pid") or 0)
        path = os.readlink(f"/proc/{pid}/fd/0") if pid > 0 else ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return path if path.startswith("/dev/pts/") else None


def _target() -> tuple[str, str] | None:
    """(terminal id, device path) to write to, or None to stay silent."""
    env = _client_env()
    if env is not None:  # a gateway session: only its own client's terminal
        tid = env.get("HC_TERMINAL_ID", "")
        if not _TID.match(tid):
            return None
        if tid not in _pty:
            path = _lookup_pty(tid)
            if not path:
                return None
            _pty[tid] = path
        return tid, _pty[tid]
    tid = os.environ.get("HC_TERMINAL_ID", "")  # classic in-process CLI: its own tty
    return (tid, "/dev/tty") if tid else None


def _write(tid: str, path: str, data: bytes) -> bool:
    try:
        fd = os.open(path, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
        return True
    except OSError:
        _pty.pop(tid, None)  # terminal gone or reused: look it up again next time
        return False


def _emit(state: str, kind: str | None = None, msg: str | None = None, target=None) -> None:
    target = target or _target()
    if target is None:
        return  # not in herdr-app, or no terminal for this session: stay silent
    tid, path = target
    fields = [f"state={state}", f"app={_APP}"]
    if state == "blocked" and kind:
        fields.append(f"kind={kind}")
    if msg:
        text = _CONTROL.sub(" ", msg).strip()[:_MSG_MAX]
        if text:
            fields.append("msg=" + base64.b64encode(text.encode("utf-8")).decode("ascii"))
    seq = "\x1b]7501;" + ":".join(fields) + "\x1b\\"
    if _write(tid, path, seq.encode("utf-8")):
        _last[tid] = state


def _last_state() -> str | None:
    target = _target()
    return _last.get(target[0]) if target else None


def _clear_on_exit() -> None:
    for tid, last in list(_last.items()):
        if last != "clear":
            path = _pty.get(tid) or ("/dev/tty" if _client_env() is None else None)
            if path:
                _emit("clear", target=(tid, path))


def _interactive(kwargs) -> bool:
    return kwargs.get("platform") in _INTERACTIVE and not kwargs.get("parent_session_id")


def _session_started(**kwargs) -> None:
    if not _interactive(kwargs):
        return
    if not _state["registered_exit"]:
        atexit.register(_clear_on_exit)
        _state["registered_exit"] = True
    _emit("idle")


def _turn_started(**kwargs) -> None:
    if _interactive(kwargs):
        _emit("working", msg=kwargs.get("user_message") if isinstance(kwargs.get("user_message"), str) else None)
    return None  # pre_llm_call: never inject context


def _turn_ended(**kwargs) -> None:
    # Canonical shape has platform; CLI/TUI exit shapes may omit it, so only
    # skip shapes that name a non-interactive platform.
    platform = kwargs.get("platform")
    if platform is not None and platform not in _INTERACTIVE:
        return
    if kwargs.get("parent_session_id"):
        return
    if _last_state() is not None:
        _emit("idle")


def _approval_asked(**kwargs) -> None:
    if _last_state() is not None:
        _emit("blocked", kind="permission", msg=kwargs.get("description") or "approval needed")


def _approval_answered(**kwargs) -> None:
    if _last_state() == "blocked":
        _emit("working")


# Options of `hermes` that take a value, so the word after them is not a subcommand.
_VALUE_OPTS = {"-m", "--model", "--provider", "--reasoning", "-t", "--toolsets", "--resume", "-r", "--in",
               "--skills", "--usage-file", "--cpu-profile", "--continue", "-c", "--profile", "-p"}
_NOT_CHAT_OPTS = {"-h", "--help", "--version", "-z", "--print-runtime-command", "--run-module"}


def _is_chat_launch(argv) -> bool:
    """True for `hermes` / `hermes chat` with only options: the interactive chat client."""
    skip = False
    for arg in argv:
        if skip:
            skip = False
            continue
        if arg in _NOT_CHAT_OPTS:
            return False
        if arg.startswith("-"):
            skip = arg in _VALUE_OPTS
            continue
        return arg == "chat" and "-q" not in argv and "--oneshot" not in argv and "-Q" not in argv
    return True


def _report_launch() -> None:
    """v1.2.0: say `idle` as soon as the chat client starts. Hermes has no hook for an opened session
    (the first one fires at the first message, in the gateway), but the client process loads this plugin
    at launch and owns the terminal, so herdr-app shows Hermes at once instead of "Python"."""
    try:
        if os.environ.get("HERMES_GATEWAY_DETACHED") or not os.environ.get("HC_TERMINAL_ID"):
            return
        if _client_env() is not None or not (sys.stdin.isatty() and sys.stdout.isatty()):
            return
        if not _is_chat_launch(sys.argv[1:]):
            return
        if not _state["registered_exit"]:
            atexit.register(_clear_on_exit)
            _state["registered_exit"] = True
        _emit("idle")
    except Exception:
        pass  # never break Hermes' start


def register(ctx):
    _report_launch()
    ctx.register_hook("on_session_start", _session_started)
    ctx.register_hook("pre_llm_call", _turn_started)
    ctx.register_hook("on_session_end", _turn_ended)
    ctx.register_hook("pre_approval_request", _approval_asked)
    ctx.register_hook("post_approval_response", _approval_answered)
