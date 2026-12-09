pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "utils.js" as Utils

// Confirmation for installing or removing any engine the plugin manages,
// speech or OCR. Sizes and notes come from the engine's own `# installsize:`
// and `# installnote:` headers reported by `speak --info`.
Rectangle {
  id: root
  // The provider or OCR engine object from `speak --info`, or null to hide.
  property var target: null
  // "install", "uninstall", or "choose" during onboarding.
  property string mode: "install"
  // Uninstall: the engine in use, so removing it can say what will stop.
  property string activeName: ""
  property string inUseWarning: "This is the voice in use. Pick another provider afterwards or the shortcuts will stop speaking."
  property color foreground: Commons.Color.popups.text
  property string fontFamily: Style.font.family
  signal cancelled()
  // `engineTarget` is what `speak-setup uninstall` takes; installs ignore it.
  signal confirmed(string engineTarget)
  signal providerChosen(string device, bool install)

  readonly property bool removing: mode === "uninstall"
  readonly property bool choosing: mode === "choose"
  readonly property string name: target ? String(target.title || target.name || "") : ""
  readonly property bool repairing: !removing && !!target && target.status === "failing"
  readonly property var info: ((target && target.installInfo) || {})["default"] || {}
  readonly property var devices: target ? target.devices || [] : []
  property string chosenDevice: ""
  readonly property string installDevice: chosenDevice || String((target && target.device) || "") || devices[0] || ""
  readonly property bool canUse: choosing && !!target &&
    (installDevice === (target.device || "") ? Utils.isUsable(target) : (target.installedDevices || []).includes(installDevice))
  readonly property bool removesInUse: removing && !!target && target.name === activeName

  visible: target !== null
  width: parent ? parent.width : implicitWidth
  height: content.implicitHeight + 16
  radius: 6
  color: Utils.withAlpha(Commons.Color.accent, 0.08)
  border.width: 1
  border.color: Commons.Color.popups.border

  Column {
    id: content
    anchors.fill: parent; anchors.margins: 8; spacing: 6
    Text {
      width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText
      text: root.choosing ? root.name
          : root.removing ? "Uninstall " + root.name + "?"
          : (root.repairing ? "Repair " : "Install ") + root.name + "?"
      color: root.foreground; font.family: root.fontFamily; font.pixelSize: Style.font.body
      font.bold: root.choosing
    }
    SegmentedControl {
      width: parent.width
      visible: root.choosing && root.devices.length > 1
      options: root.devices.map(function(device) { return { value: device, label: device.toUpperCase() } })
      value: root.installDevice
      foreground: root.foreground; fontFamily: root.fontFamily
      onSelected: function(device) { root.chosenDevice = device }
    }
    Text {
      visible: root.removing ? !!root.info.size : root.canUse || !!(root.info.size || root.info.note)
      width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText
      text: root.removing ? "Frees " + root.info.size + "."
          : root.canUse ? "Installed"
          : "󰀪  " + (root.info.size ? "Uses " + root.info.size + " of disk space. " : "") + (root.info.note || "")
      color: root.removing ? Commons.Color.muted : Commons.Color.accent
      font.family: root.fontFamily; font.pixelSize: Style.font.caption
    }
    Text {
      visible: root.removesInUse
      width: parent.width; wrapMode: Text.WordWrap
      text: "󰀪  " + root.inUseWarning
      color: Commons.Color.urgent; font.family: root.fontFamily; font.pixelSize: Style.font.caption
    }
    Text {
      visible: !root.choosing && !root.removing
      width: parent.width; wrapMode: Text.WordWrap
      text: "Tested before setup finishes. Setup rolls back if the test fails."
      color: Commons.Color.muted; font.family: root.fontFamily; font.pixelSize: Style.font.caption
    }
    Flow {
      width: parent.width; spacing: 8
      Button { visible: !root.choosing; text: "Cancel"; bordered: true; focusable: true; onClicked: root.cancelled() }
      Button {
        text: root.choosing ? (root.canUse ? "Use " : "Install ") + root.name
            : root.removing ? "Uninstall" : root.repairing ? "Repair" : "Download and install"
        bordered: true; focusable: true; foreground: root.removing ? Commons.Color.urgent : Commons.Color.accent
        enabled: !root.choosing || root.canUse || !!(root.target && root.target.install)
        onClicked: {
          if (root.choosing) root.providerChosen(root.installDevice, !root.canUse)
          else root.confirmed(root.target ? root.target.name : "")
        }
      }
    }
  }
}
