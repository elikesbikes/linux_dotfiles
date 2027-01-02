import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "ecloaiza.repos"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property var service: bar && bar.shell && typeof bar.shell.serviceFor === "function"
    ? bar.shell.serviceFor(moduleName) : null
  readonly property var loadingSnap: ({ ok: false, loading: true, host: "", favorites: [], all: [] })
  // The service's last answer. A property of its own so a preview can set it.
  property var snap: service && service.snapshot ? service.snapshot : loadingSnap

  readonly property var favorites: snap.favorites || []
  readonly property var everything: snap.all || []
  readonly property bool loading: snap.loading === true
  readonly property bool stale: service ? service.stale === true : false
  readonly property var off: favorites.filter(function(r) { return r.state !== "ok" })
  readonly property bool urgent: favorites.some(function(r) { return r.state === "behind" || r.state === "diverged" || r.state === "missing" })

  property bool popupOpen: false
  property bool picking: false
  property string armed: ""      // path whose Push button waits for its second click
  property string asking: ""     // path the card is asking about: replace it with the server's copy?
  property string busy: ""       // path being pulled or pushed, until the next answer arrives
  onSnapChanged: { busy = ""; if (asking !== "" && !askedRepo) asking = "" }
  // The favourite being asked about, or null once it has nothing to replace any more.
  readonly property var askedRepo: {
    for (var i = 0; i < favorites.length; i++)
      if (favorites[i].path === asking && favorites[i].can_overwrite === true) return favorites[i]
    return null
  }
  readonly property bool opened: popupOpen

  function close() { popupOpen = false }
  function open() { popupOpen = true }
  function toggle() { popupOpen = !popupOpen }

  function chips(repo) {
    var out = []
    if (repo.behind > 0) out.push({ label: strings.t("chip.behind").arg(Commons.I18n.formatNumber(repo.behind)), hot: true })
    else if (repo.behind < 0) out.push({ label: strings.t("chip.behind.unknown"), hot: true })
    if (repo.ahead > 0) out.push({ label: strings.t("chip.ahead").arg(Commons.I18n.formatNumber(repo.ahead)), hot: false })
    if (repo.dirty > 0) out.push({ label: strings.t("chip.dirty").arg(Commons.I18n.formatNumber(repo.dirty)), hot: false })
    if (out.length === 0) {
      var key = repo.state === "ok" ? "state.ok" : repo.state === "local" ? "state.local"
        : repo.state === "missing" ? "state.missing" : "state.unknown"
      out.push({ label: strings.t(key), hot: repo.state === "missing", quiet: repo.state === "ok" })
    }
    return out
  }

  function pull(path) {
    root.busy = path
    if (root.service) root.service.pull(path)
  }

  // Push leaves this computer, so it takes a second click within 4 seconds.
  function push(path) {
    if (root.armed !== path) {
      root.armed = path
      disarm.restart()
      return
    }
    root.armed = ""
    root.busy = path
    if (root.service) root.service.push(path)
  }

  // Replace drops local work, so the card asks first and says what goes where.
  function replaceAsked() {
    var path = root.asking
    root.asking = ""
    if (path === "") return
    root.busy = path
    if (root.service) root.service.overwrite(path)
  }

  Timer { id: disarm; interval: 4000; onTriggered: root.armed = "" }

  onPopupOpenChanged: {
    root.armed = ""
    root.asking = ""
    if (popupOpen) { if (root.service) root.service.refresh() }
    else root.picking = false
  }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.off.length > 0 ? "󱓎 " + Commons.I18n.formatNumber(root.off.length) : "󱓎"
    active: root.urgent
    dimmed: root.loading || root.stale || root.favorites.length === 0
    tooltipText: root.loading ? strings.t("tooltip.loading")
      : root.stale ? strings.t("tooltip.stale")
      : root.favorites.length === 0 ? strings.t("tooltip.none")
      : root.off.length === 0 ? strings.t("tooltip.ok")
      : strings.tn("tooltip.off", root.off.length).arg(Commons.I18n.formatNumber(root.off.length))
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

  // A clickable line with a hover wash.
  component Line: Item {
    id: line
    default property alias content: holder.data
    signal clicked()
    width: parent ? parent.width : 0
    implicitHeight: Style.font.body + Style.space(16)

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
      onClicked: line.clicked()
    }
    Item {
      id: holder
      anchors.fill: parent
      anchors.leftMargin: Style.space(6)
      anchors.rightMargin: Style.space(6)
    }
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

      Plain {
        width: parent.width
        font.pixelSize: Style.font.subtitle
        font.bold: true
        text: String(root.snap.host || "") !== "" ? strings.t("title").arg(String(root.snap.host)) : strings.t("title.plain")
      }

      Plain { visible: root.loading; text: strings.t("state.loading"); opacity: 0.6; width: parent.width }
      Plain {
        visible: root.stale
        text: strings.t("state.stale")
        color: Commons.Color.urgent
        width: parent.width
        wrapMode: Text.Wrap
        maximumLineCount: 3
      }
      Plain {
        visible: !root.loading && !root.picking && root.favorites.length === 0
        text: strings.t("state.none")
        opacity: 0.6
        width: parent.width
        wrapMode: Text.Wrap
        maximumLineCount: 3
      }

      // Favourites and how far each is from its server. A click opens a terminal in the checkout.
      Flickable {
        visible: !root.picking && root.favorites.length > 0
        width: parent.width
        height: visible ? Math.min(favColumn.implicitHeight, Style.space(380)) : 0
        contentHeight: favColumn.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        Column {
          id: favColumn
          width: parent.width
          Repeater {
            model: root.favorites
            Line {
              id: favLine
              required property var modelData
              onClicked: { if (root.service) root.service.openTerminal(String(modelData.path)); root.popupOpen = false }

              Plain {
                id: favName
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, parent.width * 0.45)
                font.bold: true
                text: String(favLine.modelData.name)
              }
              Plain {
                anchors.left: favName.right
                anchors.leftMargin: Style.space(8)
                anchors.right: favChips.left
                anchors.rightMargin: Style.space(8)
                anchors.verticalCenter: parent.verticalCenter
                z: -1
                opacity: 0.55
                font.pixelSize: Style.font.caption
                text: String(favLine.modelData.note || "") !== "" ? String(favLine.modelData.note) : String(favLine.modelData.branch || "")
              }
              Row {
                id: favChips
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: Style.space(10)
                Repeater {
                  model: root.chips(favLine.modelData)
                  Plain {
                    required property var modelData
                    anchors.verticalCenter: parent.verticalCenter
                    text: modelData.label
                    color: modelData.hot ? Commons.Color.urgent : Commons.Color.popups.text
                    opacity: modelData.quiet ? 0.5 : 1
                  }
                }
                Button {
                  readonly property string path: String(favLine.modelData.path)
                  readonly property bool pushes: favLine.modelData.can_push === true
                  visible: favLine.modelData.can_pull === true || pushes
                  enabled: root.busy !== path
                  anchors.verticalCenter: parent.verticalCenter
                  bordered: true
                  active: pushes && root.armed === path
                  verticalPadding: Style.space(2)
                  foreground: Commons.Color.popups.text
                  fontSize: Style.font.caption
                  text: root.busy === path ? strings.t("action.busy")
                    : pushes && root.armed === path ? strings.t("action.confirm")
                    : pushes ? strings.t("action.push") : strings.t("action.pull")
                  onClicked: pushes ? root.push(path) : root.pull(path)
                }
                Button {
                  readonly property string path: String(favLine.modelData.path)
                  visible: favLine.modelData.can_overwrite === true
                  enabled: root.busy !== path
                  anchors.verticalCenter: parent.verticalCenter
                  bordered: true
                  active: root.asking === path
                  verticalPadding: Style.space(2)
                  foreground: Commons.Color.urgent
                  fontSize: Style.font.caption
                  text: root.busy === path ? strings.t("action.busy") : strings.t("action.replace")
                  onClicked: root.asking = root.asking === path ? "" : path
                }
              }
            }
          }
        }
      }

      // The question before a replace: what is asked, what happens to the local work, and the two answers.
      Column {
        visible: !root.picking && root.askedRepo !== null
        width: parent.width
        topPadding: Style.space(8)
        bottomPadding: Style.space(4)
        leftPadding: Style.space(6)
        spacing: Style.space(4)

        Plain {
          width: parent.width - Style.space(12)
          font.bold: true
          color: Commons.Color.urgent
          wrapMode: Text.Wrap
          maximumLineCount: 3
          text: root.askedRepo ? strings.t("ask.question").arg(String(root.askedRepo.name)).arg(String(root.snap.host || "")) : ""
        }
        Plain {
          visible: root.askedRepo !== null && Number(root.askedRepo.changed) > 0
          width: parent.width - Style.space(12)
          wrapMode: Text.Wrap
          maximumLineCount: 2
          text: root.askedRepo ? strings.tn("ask.changed", Number(root.askedRepo.changed)).arg(Commons.I18n.formatNumber(Number(root.askedRepo.changed))) : ""
        }
        Plain {
          visible: root.askedRepo !== null && Number(root.askedRepo.ahead) > 0
          width: parent.width - Style.space(12)
          wrapMode: Text.Wrap
          maximumLineCount: 2
          text: root.askedRepo ? strings.tn("ask.ahead", Number(root.askedRepo.ahead)).arg(Commons.I18n.formatNumber(Number(root.askedRepo.ahead))) : ""
        }
        Row {
          spacing: Style.space(6)
          Button {
            bordered: true
            text: strings.t("action.replace")
            foreground: Commons.Color.urgent
            fontSize: Style.font.caption
            onClicked: root.replaceAsked()
          }
          Button {
            bordered: true
            text: strings.t("action.cancel")
            foreground: Commons.Color.popups.text
            fontSize: Style.font.caption
            onClicked: root.asking = ""
          }
        }
      }

      Plain {
        visible: !root.picking && root.favorites.length > 0
        topPadding: Style.space(4)
        leftPadding: Style.space(6)
        width: parent.width
        opacity: 0.45
        font.pixelSize: Style.font.caption
        text: strings.t("legend")
      }

      // Picker: every checkout found on this computer, starred when it is a favourite.
      Plain {
        visible: root.picking
        width: parent.width
        opacity: 0.6
        font.pixelSize: Style.font.caption
        wrapMode: Text.Wrap
        maximumLineCount: 2
        text: strings.t("pick.hint")
      }
      Flickable {
        visible: root.picking
        width: parent.width
        height: visible ? Math.min(pickColumn.implicitHeight, Style.space(380)) : 0
        contentHeight: pickColumn.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        Column {
          id: pickColumn
          width: parent.width
          Repeater {
            model: root.picking ? root.everything : []
            Line {
              id: pickLine
              required property var modelData
              onClicked: if (root.service) root.service.setFavorite(String(modelData.path), modelData.fav !== true)

              Plain {
                id: pickStar
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                text: pickLine.modelData.fav === true ? "󰓎" : "󰓒"
                color: pickLine.modelData.fav === true ? Commons.Color.accent : Commons.Color.popups.text
                opacity: pickLine.modelData.fav === true ? 1 : 0.45
              }
              Plain {
                anchors.left: pickStar.right
                anchors.leftMargin: Style.space(10)
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: String(pickLine.modelData.name)
                opacity: pickLine.modelData.fav === true ? 1 : 0.75
              }
            }
          }
        }
      }

      Item { width: 1; height: Style.space(6) }

      Row {
        spacing: Style.space(6)
        Button {
          bordered: true
          text: root.picking ? strings.t("action.done") : strings.t("action.pick")
          foreground: Commons.Color.popups.text
          fontSize: Style.font.caption
          onClicked: root.picking = !root.picking
        }
        Button {
          bordered: true
          visible: !root.picking
          text: strings.t("action.refresh")
          foreground: Commons.Color.popups.text
          fontSize: Style.font.caption
          onClicked: if (root.service) root.service.refresh()
        }
      }
    }
  }
}
