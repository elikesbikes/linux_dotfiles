import QtQuick
import Quickshell
import Quickshell.Io

// One watcher for every bar: `gitlab-bar watch` prints a JSON line per refresh and takes
// commands (refresh, play, merge) on stdin. It reads the GitLab token once and keeps it in memory.
Item {
  id: root

  property var shell: null
  property var snapshot: ({ ok: false, loading: true, running: [], waiting: [], mrs: [] })

  readonly property string gitlabUrl: "https://gitlab.home.elikesbikes.com/"
  readonly property string helper: Quickshell.env("HOME") + "/scripts/gitlab/gitlab-bar"

  function whole(value) {
    return /^[0-9]{1,12}$/.test(String(value))
  }

  function send(line) {
    if (watchProc.running) watchProc.write(line + "\n")
    else watchProc.running = true
  }

  function refresh() { send("refresh") }

  function play(pid, job) {
    if (whole(pid) && whole(job)) send("play " + pid + " " + job)
  }

  function merge(pid, iid, sha) {
    if (whole(pid) && whole(iid) && /^[0-9a-f]{40}$/.test(String(sha))) send("merge " + pid + " " + iid + " " + sha)
  }

  // Only pages of the home GitLab are opened, and never through a shell.
  function openUrl(url) {
    var target = String(url || "")
    if (target.indexOf(gitlabUrl) !== 0 || target.length > 500) return
    openProc.command = ["xdg-open", target]
    openProc.running = true
  }

  function take(line) {
    if (line.length > 200000) return
    try {
      var parsed = JSON.parse(line)
      if (parsed && Array.isArray(parsed.running) && Array.isArray(parsed.waiting) && Array.isArray(parsed.mrs))
        root.snapshot = parsed
    } catch (e) {
      console.warn("ecloaiza.gitlab: unreadable line from gitlab-bar")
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

  Process { id: openProc }

  Timer {
    id: restartTimer
    interval: 60000
    onTriggered: watchProc.running = true
  }
}
