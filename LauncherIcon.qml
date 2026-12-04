import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons as Commons

Image {
    id: root

    readonly property string home: Quickshell.env("HOME")
    readonly property string dataHome: Quickshell.env("XDG_DATA_HOME") || root.home + "/.local/share"

    fillMode: Image.PreserveAspectFit
    sourceSize.width: Math.ceil(width * Screen.devicePixelRatio)
    sourceSize.height: Math.ceil(height * Screen.devicePixelRatio)
    source: themedIcon.imageUrl || Qt.resolvedUrl("assets/omarchy-v2rayn.png")

    FileView {
        id: themedIcon

        property string imageUrl: ""

        path: root.dataHome + "/icons/hicolor/scalable/apps/omarchy-v2rayn.svg"
        printErrors: false
        onLoaded: {
            const revision = iconSetRevision.text().trim()
            themedIcon.imageUrl = Commons.Util.fileUrl(themedIcon.path) + "?theme=" + encodeURIComponent(revision)
        }
        onLoadFailed: themedIcon.imageUrl = ""
    }

    FileView {
        id: iconSetRevision

        // Omarchy writes this after replacing the rendered icons and their links.
        path: root.home + "/.local/state/omarchy/current/icons.revision"
        watchChanges: true
        printErrors: false
        onFileChanged: iconSetRevision.reload()
        onLoaded: themedIcon.reload()
    }
}
