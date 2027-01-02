import QtQuick
import Quickshell
import Quickshell.Io

// One watcher for every bar: `repos-bar watch` prints a JSON line per refresh and takes
// commands (refresh, fav, unfav, pull, push, overwrite) on stdin. Favourites are kept per computer by the helper.
Item {
  id: root

  property var shell: null
  property var snapshot: ({ ok: false, loading: true, host: "", favorites: [], all: [] })

  // True when the helper has said nothing for far longer than its 5 minute refresh: what the bar shows is old.
  property bool stale: false
  property real heardAt: Date.now()

  readonly property string helper: Quickshell.env("HOME") + "/scripts/gitlab/repos-bar"

  function send(line) {
    if (watchProc.running) watchProc.write(line + "\n")
    else watchProc.running = true
  }

  function refresh() { send("refresh") }

  // Only a path the helper itself listed is sent back, and never one with a line break in it.
  function known(path) {
    var target = String(path || "")
    if (target === "" || target.length > 400 || /[\r\n]/.test(target)) return false
    var lists = [root.snapshot.all || [], root.snapshot.favorites || []]
    for (var i = 0; i < lists.length; i++)
      for (var j = 0; j < lists[i].length; j++)
        if (lists[i][j].path === target) return true
    return false
  }

  function setFavorite(path, on) {
    if (known(path)) send((on ? "fav " : "unfav ") + path)
  }

  // The helper checks again before it pulls or pushes, and only pushes on tars.
  function pull(path) { if (known(path)) send("pull " + path) }
  function push(path) { if (known(path)) send("push " + path) }
  // Throws local work away (the helper stashes changed files first); the widget asks twice.
  function overwrite(path) { if (known(path)) send("overwrite " + path) }

  function openTerminal(path) {
    if (!known(path)) return
    terminalProc.command = ["omarchy-launch-terminal", "--dir=" + path]
    terminalProc.running = true
  }

  function take(line) {
    if (line.length > 400000) return
    try {
      var parsed = JSON.parse(line)
      if (parsed && Array.isArray(parsed.favorites) && Array.isArray(parsed.all)) {
        root.snapshot = parsed
        root.heardAt = Date.now()
        root.stale = false
      }
    } catch (e) {
      console.warn("ecloaiza.repos: unreadable line from repos-bar")
    }
  }

  Process {
    id: watchProc
    command: [root.helper, "watch"]
    running: true
    stdinEnabled: true
    stdout: SplitParser { onRead: function(line) { root.take(line) } }
    onExited: restartTimer.restart()
  }

  Process { id: terminalProc }

  // A helper that stopped answering (it once hung on a dead network share, linux_dotfiles#94) is ended with
  // SIGKILL, which is the only signal such a wait obeys; onExited then starts a new one.
  Timer {
    interval: 60000
    running: true
    repeat: true
    onTriggered: {
      if (Date.now() - root.heardAt < 12 * 60000) return
      root.stale = true
      root.heardAt = Date.now()
      if (watchProc.running) watchProc.signal(9)
      else watchProc.running = true
    }
  }

  Timer {
    id: restartTimer
    interval: 60000
    onTriggered: watchProc.running = true
  }
}
