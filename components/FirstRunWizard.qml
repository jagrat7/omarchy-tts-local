pragma ComponentBehavior: Bound
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "utils.js" as Utils

Rectangle {
  id: root
  required property var controller
  property color foreground: Commons.Color.popups.text
  signal completed()
  width: parent ? parent.width : implicitWidth
  height: content.implicitHeight + Style.space(24)
  radius: Style.space(8)
  color: Utils.withAlpha(Commons.Color.accent, 0.08)
  border.width: 1
  border.color: Commons.Color.popups.border

  property var choice: null
  readonly property bool busy: controller.setupBusy
  readonly property bool ready: !busy && controller.setup.ready
  readonly property var job: controller.setupJob
  readonly property bool failed: !busy && job.status === "error"
  readonly property bool choosing: !ready && !busy && choice === null

  function choose(provider, device, install) {
    choice = { provider: provider, device: device, install: install }
    controller.setupProvider(provider, device, install)
  }

  Column {
    id: content
    anchors.fill: parent
    anchors.margins: Style.space(12)
    spacing: Style.space(10)

    Text {
      text: root.ready ? "Setup complete" : "Welcome to Text to Speech"
      color: root.foreground
      font.family: Style.font.family
      font.pixelSize: Style.font.subtitle
    }
    Text {
      width: parent.width
      wrapMode: Text.WordWrap
      text: root.ready ? "Your voice is ready. Text stays on this computer."
                       : "Choose a speech provider. Text stays on this computer."
      color: root.foreground
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    ProgressLine {
      width: parent.width
      height: 6
      visible: root.busy
      percent: root.controller.setupStarting ? 0 : root.job.progress
    }
    Text {
      width: parent.width
      visible: !root.ready && (!root.choosing || root.failed)
      textFormat: Text.PlainText
      text: root.controller.setupStarting ? "Preparing setup…" : (root.job.message || "Preparing setup…")
      color: root.failed ? Commons.Color.urgent : Commons.Color.muted
      wrapMode: Text.WordWrap
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
    }
    Column {
      width: parent.width
      visible: root.choosing
      spacing: Style.space(8)

      Repeater {
        model: root.choosing ? root.controller.info.providers || [] : []
        delegate: EngineConfirm {
          required property var modelData
          target: modelData
          mode: "choose"
          foreground: root.foreground
          onProviderChosen: function(device, install) { root.choose(modelData.name, device, install) }
        }
      }
    }
    Flow {
      width: parent.width
      spacing: Style.space(8)

      Button {
        visible: root.ready
        text: "Continue"
        iconText: "󰄬"
        bordered: true; focusable: true
        foreground: Commons.Color.accent
        onClicked: root.completed()
      }
      Button {
        visible: root.controller.setupCancellable
        text: "Cancel"
        bordered: true; focusable: true
        onClicked: root.controller.cancelSetup()
      }
      Button {
        visible: !root.busy && !root.ready && root.choice !== null
                 && ((root.failed && root.job.retryable !== false) || root.job.status === "cancelled")
        text: "Try again"
        bordered: true; focusable: true
        foreground: Commons.Color.accent
        onClicked: root.controller.setupProvider(root.choice.provider, root.choice.device, root.choice.install)
      }
      Button {
        visible: !root.busy && !root.ready && root.choice !== null
        text: "Choose another provider"
        bordered: true; focusable: true
        onClicked: root.choice = null
      }
    }
  }
}
