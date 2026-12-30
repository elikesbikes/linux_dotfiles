import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "ecloaiza.gitlab"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property var service: bar && bar.shell && typeof bar.shell.serviceFor === "function"
    ? bar.shell.serviceFor(moduleName) : null
  // The service's last answer. A property of its own so a preview can set it.
  readonly property var loadingSnap: ({ ok: false, loading: true, running: [], waiting: [], mrs: [] })
  property var snap: service && service.snapshot ? service.snapshot : loadingSnap

  readonly property var running: snap.running || []
  readonly property var mrs: snap.mrs || []
  readonly property var waiting: (snap.waiting || []).filter(function(j) { return j.blocking })
  readonly property var recent: snap.recent || []
  readonly property bool loading: snap.loading === true
  readonly property bool failed: !loading && snap.ok !== true
  readonly property int needsYou: waiting.length + mrs.length
  readonly property int total: running.length + needsYou
  readonly property bool empty: total === 0 && recent.length === 0

  property bool popupOpen: false
  property string armed: ""
  property real now: Date.now() / 1000
  readonly property int rowLimit: 6

  function close() { popupOpen = false }
  readonly property bool opened: popupOpen
  function open() { popupOpen = true }
  function toggle() { popupOpen = !popupOpen }

  // How a finished pipeline ended, in the card's words; a status this list does not know is shown as GitLab names it.
  function statusLabel(status) {
    var known = ["success", "failed", "canceled", "skipped", "manual", "scheduled"]
    var name = String(status || "")
    return known.indexOf(name) >= 0 ? strings.t("status." + name) : name
  }

  // "#1234 · " for a pipeline or job number, or nothing when the helper sent none.
  function number(id) {
    var n = Number(id)
    return n > 0 ? strings.t("row.number").arg(String(Math.floor(n))) + " · " : ""
  }

  function age(at) {
    var seconds = Math.max(0, root.now - Number(at || 0))
    if (seconds < 3600) return strings.t("age.minutes").arg(Commons.I18n.formatNumber(Math.floor(seconds / 60)))
    if (seconds < 86400) return strings.t("age.hours").arg(Commons.I18n.formatNumber(Math.floor(seconds / 3600)))
    return strings.t("age.days").arg(Commons.I18n.formatNumber(Math.floor(seconds / 86400)))
  }

  // First click arms the button, a second one within 4 seconds does it.
  function act(key, action) {
    if (root.armed !== key) {
      root.armed = key
      disarm.restart()
      return
    }
    root.armed = ""
    action()
  }

  function visit(url) {
    if (root.service) root.service.openUrl(url)
    root.popupOpen = false
  }

  onPopupOpenChanged: {
    root.armed = ""
    if (popupOpen) {
      root.now = Date.now() / 1000
      if (root.service) root.service.refresh()
    }
  }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Timer { id: disarm; interval: 4000; onTriggered: root.armed = "" }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.total > 0 ? "󰮠 " + Commons.I18n.formatNumber(root.total) : "󰮠"
    active: root.needsYou > 0 || root.failed
    dimmed: root.loading
    tooltipText: root.loading ? strings.t("tooltip.loading")
      : root.failed ? strings.t("tooltip.failed")
      : root.total === 0 ? strings.t("tooltip.idle")
      : strings.t("tooltip.busy").arg(Commons.I18n.formatNumber(root.running.length))
          .arg(Commons.I18n.formatNumber(root.waiting.length)).arg(Commons.I18n.formatNumber(root.mrs.length))
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) { if (root.service) root.service.refresh() }
      else root.popupOpen = !root.popupOpen
    }
  }

  component Plain: Text {
    textFormat: Text.PlainText
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
    elide: Text.ElideRight
    maximumLineCount: 1
  }

  component Heading: Plain {
    color: Commons.Color.accent
    font.pixelSize: Style.font.caption
    font.capitalization: Font.AllUppercase
    font.letterSpacing: Style.space(1)
    font.bold: true
    topPadding: Style.space(6)
  }

  // One line: project, what it is, its age, and an optional action button. A click opens its page.
  component Line: Item {
    id: line
    property string project: ""
    property string detail: ""
    property bool hot: false
    property real at: 0
    property string url: ""
    property string actionKey: ""
    property string actionText: ""
    property bool actionEnabled: true
    signal action()

    width: parent ? parent.width : 0
    implicitHeight: Math.max(labels.implicitHeight, actionButton.visible ? actionButton.implicitHeight : 0) + Style.space(6)

    Rectangle {
      anchors.fill: parent
      radius: Style.space(4)
      color: Commons.Color.popups.text
      opacity: lineMouse.containsMouse ? 0.08 : 0
    }

    MouseArea {
      id: lineMouse
      anchors.fill: parent
      hoverEnabled: true
      cursorShape: Qt.PointingHandCursor
      onClicked: root.visit(line.url)
    }

    Row {
      id: labels
      anchors.left: parent.left
      anchors.leftMargin: Style.space(6)
      anchors.right: actionButton.visible ? actionButton.left : parent.right
      anchors.rightMargin: Style.space(6)
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.space(8)

      Plain { id: projectLabel; text: line.project; font.bold: true; width: Math.min(implicitWidth, labels.width * 0.4) }
      Plain { text: line.detail; opacity: 0.85; color: line.hot ? Commons.Color.urgent : Commons.Color.popups.text; width: Math.max(0, labels.width - projectLabel.width - ageLabel.width - labels.spacing * 2) }
      Plain { id: ageLabel; text: root.age(line.at); opacity: 0.55; font.pixelSize: Style.font.caption; anchors.verticalCenter: parent.verticalCenter }
    }

    Button {
      id: actionButton
      visible: line.actionKey !== ""
      enabled: line.actionEnabled
      opacity: line.actionEnabled ? 1 : 0.4
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      bordered: true
      active: root.armed === line.actionKey
      text: root.armed === line.actionKey ? strings.t("action.confirm") : line.actionText
      foreground: Commons.Color.popups.text
      fontSize: Style.font.caption
      onClicked: root.act(line.actionKey, function() { line.action() })
    }
  }

  component More: Plain {
    property int hidden: 0
    visible: hidden > 0
    leftPadding: Style.space(6)
    opacity: 0.55
    font.pixelSize: Style.font.caption
    text: strings.t("row.more").arg(Commons.I18n.formatNumber(hidden))
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(440))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(2)

      Plain { text: strings.t("title"); font.pixelSize: Style.font.subtitle; font.bold: true; width: parent.width }

      Plain { visible: root.loading; text: strings.t("state.loading"); opacity: 0.6; width: parent.width }
      Plain { visible: root.failed; text: strings.t("state.failed"); color: Commons.Color.urgent; width: parent.width }
      Plain {
        visible: root.failed && String(root.snap.error || "") !== ""
        text: String(root.snap.error || "")
        opacity: 0.6
        font.pixelSize: Style.font.caption
        width: parent.width
        wrapMode: Text.Wrap
        maximumLineCount: 3
      }
      Plain { visible: !root.loading && !root.failed && root.empty; text: strings.t("state.empty"); opacity: 0.6; width: parent.width }

      Heading { visible: root.running.length > 0; text: strings.t("section.running"); width: parent.width }
      Repeater {
        model: root.running.slice(0, root.rowLimit)
        Line {
          required property var modelData
          project: String(modelData.project)
          detail: root.number(modelData.id) + String(modelData.ref) + " · " + String(modelData.status)
          at: Number(modelData.at)
          url: String(modelData.url)
        }
      }
      More { hidden: root.running.length - root.rowLimit }

      Heading { visible: root.waiting.length > 0; text: strings.t("section.waiting"); width: parent.width }
      Repeater {
        model: root.waiting.slice(0, root.rowLimit)
        Line {
          required property var modelData
          project: String(modelData.project)
          detail: root.number(modelData.job) + String(modelData.name)
          at: Number(modelData.at)
          url: String(modelData.url)
          actionKey: "job:" + modelData.job
          actionText: strings.t("action.run")
          onAction: if (root.service) root.service.play(modelData.pid, modelData.job)
        }
      }
      More { hidden: root.waiting.length - root.rowLimit }

      Heading { visible: root.mrs.length > 0; text: strings.t("section.mrs"); width: parent.width }
      Repeater {
        model: root.mrs.slice(0, root.rowLimit)
        Line {
          required property var modelData
          project: String(modelData.project) + " !" + modelData.iid
          detail: String(modelData.title)
          at: Number(modelData.at)
          url: String(modelData.url)
          actionKey: "mr:" + modelData.pid + ":" + modelData.iid
          actionText: strings.t("action.merge")
          actionEnabled: modelData.mergeable === true
          onAction: if (root.service) root.service.merge(modelData.pid, modelData.iid, modelData.sha)
        }
      }
      More { hidden: root.mrs.length - root.rowLimit }

      Heading { visible: root.recent.length > 0; text: strings.t("section.recent"); width: parent.width }
      Repeater {
        model: root.recent
        Line {
          required property var modelData
          project: String(modelData.project)
          detail: root.number(modelData.id) + String(modelData.ref) + " · " + root.statusLabel(modelData.status)
          hot: String(modelData.status) === "failed"
          at: Number(modelData.at)
          url: String(modelData.url)
        }
      }

      Item { width: 1; height: Style.space(6) }

      Row {
        spacing: Style.space(6)
        Button {
          bordered: true
          text: strings.t("action.refresh")
          foreground: Commons.Color.popups.text
          fontSize: Style.font.caption
          onClicked: if (root.service) root.service.refresh()
        }
        Button {
          bordered: true
          text: strings.t("action.open")
          foreground: Commons.Color.popups.text
          fontSize: Style.font.caption
          onClicked: root.visit(root.service ? root.service.gitlabUrl : "")
        }
      }
    }
  }
}
