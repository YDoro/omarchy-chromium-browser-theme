import QtQuick
import Quickshell
import Quickshell.Io

// Headless: rewrites the browser theme on shell start and after every theme switch.
// browser_theme.py does the work and sends the restart notification.
Item {
  id: root

  property var shell: null
  property bool pending: false
  readonly property string script: decodeURIComponent(
    Qt.resolvedUrl("browser_theme.py").toString().replace(/^file:\/\//, ""))

  function apply() {
    if (applyProcess.running) pending = true
    else applyProcess.running = true
  }

  // omarchy-theme-set writes this file after the new theme is in place.
  FileView {
    path: Quickshell.env("HOME") + "/.local/state/omarchy/current/theme.name"
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
    onLoaded: debounce.restart()
  }

  Timer {
    id: debounce
    interval: 1000
    onTriggered: root.apply()
  }

  Process {
    id: applyProcess
    command: ["python3", "-I", "-B", root.script, "apply"]
    stderr: StdioCollector { onStreamFinished: if (text) console.warn("chromium-browser-theme:", text.trim()) }
    onExited: {
      if (!root.pending) return
      root.pending = false
      debounce.restart()
    }
  }
}
