import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons

// Where each network feature goes, from omarchy-debloat-netaudit --tsv.
// Added to a clone of Omarchy's network panel by omarchy-debloat's
// scripts/network-info.py, behind the info button beside the QR code.
Column {
  id: audit

  property var bar
  property var strings
  property bool open: false

  // [{ status, feature, destination, detail }]
  property var rows: []
  property bool loaded: false
  property bool failed: false
  readonly property int flaggedCount: rows.filter(function(r) { return r.status === "omarchy" || r.status === "new" }).length
  readonly property bool flagged: flaggedCount > 0

  readonly property string command: Quickshell.env("HOME") + "/.local/bin/omarchy-debloat-netaudit"

  spacing: Style.space(6)

  function refresh() {
    if (!auditProc.running) auditProc.running = true
  }

  // Once at shell start, so the button turns red after an update changes
  // something, and again each time the list is opened.
  Component.onCompleted: refresh()
  onOpenChanged: if (open) refresh()

  // Lines are tab-separated: status, feature, destination, detail. Anything
  // else is dropped, and every field is length-capped before display.
  function parse(text) {
    var out = []
    var lines = String(text || "").split("\n")
    var known = ["ok", "omarchy", "ondemand", "off", "new"]
    for (var i = 0; i < lines.length && out.length < 40; i++) {
      var parts = lines[i].split("\t")
      if (parts.length !== 4 || known.indexOf(parts[0]) === -1) continue
      out.push({
        status: parts[0],
        feature: parts[1].slice(0, 40),
        destination: parts[2].slice(0, 80),
        detail: parts[3].slice(0, 120)
      })
    }
    return out
  }

  Process {
    id: auditProc
    command: [audit.command, "--tsv"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        audit.rows = audit.parse(text)
        audit.failed = audit.rows.length === 0
        audit.loaded = true
      }
    }
  }

  function glyph(status) {
    if (status === "ok") return "\u{F012C}"        // md-check
    if (status === "omarchy" || status === "new") return "\u{F0026}"  // md-alert
    if (status === "ondemand") return "\u{F0CFD}"  // md-cursor_default_click
    return "\u{F0374}"                              // md-minus
  }

  function tone(status) {
    if (status === "omarchy" || status === "new") return audit.bar.urgent
    return audit.bar.foreground
  }

  Text {
    textFormat: Text.PlainText
    width: parent.width
    text: audit.strings.t("audit.title")
    color: audit.bar.foreground
    font.family: audit.bar.fontFamily
    font.pixelSize: Style.font.subtitle
    font.bold: true
  }

  Text {
    textFormat: Text.PlainText
    width: parent.width
    wrapMode: Text.Wrap
    text: {
      if (!audit.loaded) return audit.strings.t("audit.checking")
      if (audit.failed) return audit.strings.t("audit.missing").arg("omarchy-debloat-netaudit")
      if (audit.flagged) return audit.strings.tn("audit.flagged", audit.flaggedCount).arg(Commons.I18n.formatNumber(audit.flaggedCount))
      return audit.strings.t("audit.clear")
    }
    color: audit.flagged || audit.failed ? audit.bar.urgent : audit.bar.foreground
    opacity: audit.flagged || audit.failed ? 1 : 0.7
    font.family: audit.bar.fontFamily
    font.pixelSize: Style.font.body
  }

  Repeater {
    model: audit.rows

    RowLayout {
      required property var modelData
      width: audit.width
      spacing: Style.space(8)
      opacity: modelData.status === "off" ? 0.5 : 1

      Text {
        textFormat: Text.PlainText
        text: audit.glyph(modelData.status)
        color: audit.tone(modelData.status)
        font.family: audit.bar.fontFamily
        font.pixelSize: Style.font.body
        Layout.alignment: Qt.AlignTop
        Layout.preferredWidth: Style.space(16)
      }

      Column {
        Layout.fillWidth: true
        spacing: Style.space(1)

        RowLayout {
          width: parent.width
          spacing: Style.space(8)

          Text {
            textFormat: Text.PlainText
            text: modelData.feature
            color: audit.tone(modelData.status)
            font.family: audit.bar.fontFamily
            font.pixelSize: Style.font.body
            font.bold: true
            Layout.fillWidth: true
            elide: Text.ElideRight
          }
          Text {
            textFormat: Text.PlainText
            text: modelData.destination
            color: audit.tone(modelData.status)
            font.family: audit.bar.fontFamily
            font.pixelSize: Style.font.body
            horizontalAlignment: Text.AlignRight
            Layout.maximumWidth: audit.width * 0.55
            elide: Text.ElideMiddle
          }
        }

        Text {
          textFormat: Text.PlainText
          width: parent.width
          wrapMode: Text.Wrap
          text: modelData.detail
          color: audit.bar.foreground
          opacity: 0.6
          font.family: audit.bar.fontFamily
          font.pixelSize: Style.font.bodySmall
        }
      }
    }
  }
}
