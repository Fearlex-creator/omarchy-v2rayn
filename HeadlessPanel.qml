pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import Quickshell.Io
import qs.Commons
import qs.Ui

Panel {
    id: root
    moduleName: "sina.v2rayn"
    ipcTarget: "sina.v2rayn"
    property var snapshot: ({running: false, ready: false, auto: true, servers: [], subscriptions: []})
    property var rates: ({up: 0, down: 0, available: false})
    property bool appRule: true
    function speed(value) { return value >= 1048576 ? (value/1048576).toFixed(1)+" MiB/s" : (value/1024).toFixed(1)+" KiB/s" }
    property string feedback: ""
    property bool failed: false
    property string tab: "servers"
    property string query: ""
    property string pendingSecret: ""
    property bool cancelForDisconnect: false
    readonly property color ink: bar ? bar.foreground : Color.foreground
    readonly property color muted: Qt.rgba(ink.r, ink.g, ink.b, 0.52)
    readonly property string family: bar ? bar.fontFamily : Style.font.family
    readonly property string helper: decodeURIComponent(Qt.resolvedUrl("scripts/control.py").toString().replace(/^file:\/\//, ""))
    readonly property var filtered: (snapshot.servers || []).filter(function(s) { return (s.name + " " + s.protocol).toLowerCase().indexOf(query.toLowerCase()) !== -1 })
    readonly property bool busy: task.running
    implicitWidth: barButton.implicitWidth
    implicitHeight: barButton.implicitHeight
    function refresh() { if (!poll.running) poll.running = true }
    function disconnectNow() {
        if (task.running) { cancelForDisconnect = true; task.running = false }
        else act("disconnect")
    }
    function act(action, args, secret) {
        if (busy) return
        failed = false
        feedback = action === "test" ? "Testing servers… this can take a few minutes." : action === "refresh" ? "Updating subscriptions…" : "Working…"
        pendingSecret = secret || ""
        task.command = ["python3", helper, action].concat(args || [])
        task.running = true
    }
    Component.onCompleted: refresh()
    onOpenedChanged: if (opened) { feedback=""; failed=false; refresh() }
    Timer { interval: root.opened ? 3000 : 10000; running: true; repeat: true; onTriggered: root.refresh() }
    Timer { interval: 1000; running: root.snapshot.running; repeat: true; triggeredOnStart: true; onTriggered: { if (!trafficPoll.running) trafficPoll.running=true } }
    Process {
        id: trafficPoll
        command: ["python3", root.helper, "traffic"]
        stdout: StdioCollector { onStreamFinished: { try { root.rates=JSON.parse(text) } catch(e) { root.rates=({up:0,down:0,available:false}) } } }
    }
    Process {
        id: poll
        command: ["python3", root.helper, "status"]
        stdout: StdioCollector {
            onStreamFinished: {
                try { var value = JSON.parse(text); if (value.servers !== undefined) root.snapshot = value }
                catch (e) { root.feedback = "Status is temporarily unavailable"; root.failed = true }
            }
        }
    }
    Process {
        id: task
        stdinEnabled: true
        onStarted: {
            if (root.pendingSecret !== "") { write(root.pendingSecret + "\n"); root.pendingSecret = "" }
            stdinEnabled = false
        }
        onExited: function(exitCode, exitStatus) {
            stdinEnabled = true; root.refresh()
            if (root.cancelForDisconnect) { root.cancelForDisconnect=false; Qt.callLater(function() { root.act("disconnect") }) }
        }
        stdout: StdioCollector {
            onStreamFinished: {
                try { var value=JSON.parse(text); root.feedback=value.message || ""; root.failed=!value.ok; if (value.ok) subUrl.text="" }
                catch(e) { root.feedback="Operation did not complete"; root.failed=true }
                root.refresh()
            }
        }
    }
    BarIconButton {
        id: barButton
        anchors.fill: parent
        bar: root.bar
        tooltipText: "↓ " + root.speed(root.rates.down) + "  ↑ " + root.speed(root.rates.up) + " · v2rayN · " + (root.snapshot.running ? (root.snapshot.ready ? "Connected" : "Testing servers") : "Disconnected")
        iconComponent: Component {
            Text { text: "N"; font.family: root.family; font.pixelSize: Style.font.body; font.bold: true; color: root.snapshot.ready ? Color.accent : root.ink; opacity: root.snapshot.running ? 1 : 0.5; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
        }
        onPressed: function(code) { if (code===Qt.RightButton) { if (root.snapshot.running) root.disconnectNow(); else root.act("connect") } else root.toggle() }
    }
    KeyboardPanel {
        id: popup
        anchorItem: barButton
        owner: root
        bar: root.bar
        open: root.opened
        focusTarget: content
        contentWidth: fittedContentWidth(Style.space(440))
        contentHeight: fittedContentHeight(Style.space(720), Style.space(780))
        ColumnLayout {
            id: content
            anchors.fill: parent
            spacing: Style.space(12)
            focus: true
            Keys.onEscapePressed: root.close()
            RowLayout {
                Layout.fillWidth: true
                Text { text: "V2RAYN"; color: root.ink; font.family: root.family; font.pixelSize: Style.font.caption; font.letterSpacing: 3; Layout.fillWidth: true }
                Text { text: "HEADLESS"; color: root.muted; font.family: root.family; font.pixelSize: Style.font.caption }
            }
            RowLayout {
                Layout.fillWidth: true
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Style.space(3)
                    Text { text: root.snapshot.running ? (root.snapshot.ready ? "Connected" : "Finding a route…") : "Disconnected"; color: root.ink; font.family: root.family; font.pixelSize: Style.font.display; font.bold: true }
                    Text { text: root.snapshot.running ? (root.snapshot.auto ? "Automatic · lowest latency" : "Manual server") : "Choose a server or let Auto find the fastest"; color: root.muted; font.family: root.family; font.pixelSize: Style.font.caption }
                }
                ActionButton { text: root.snapshot.running ? "Disconnect" : "Connect"; enabled: root.snapshot.running || !root.busy; onClicked: { if (root.snapshot.running) root.disconnectNow(); else root.act("connect") } }
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: Style.space(65)
                radius: Style.cornerRadius
                color: Qt.rgba(root.ink.r,root.ink.g,root.ink.b,0.04)
                border.color: Qt.rgba(root.ink.r,root.ink.g,root.ink.b,0.10)
                RowLayout {
                    anchors.fill: parent; anchors.margins: Style.space(12)
                    ColumnLayout {
                        Layout.fillWidth: true
                        Text { text: root.snapshot.selected || "No active server"; textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; color: root.ink; font.family: root.family; font.pixelSize: Style.font.bodySmall }
                        Text { text: (root.snapshot.healthy || 0) + " working / " + (root.snapshot.total || 0) + " servers"; color: root.muted; font.family: root.family; font.pixelSize: Style.font.caption }
                    }
                    Text { text: root.snapshot.delay > 0 ? root.snapshot.delay + " ms" : "—"; color: Color.accent; font.family: root.family; font.pixelSize: Style.font.heading }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Text { text: "↓  " + (root.snapshot.running && root.rates.available ? root.speed(root.rates.down) : "—"); color: Color.accent; font.family: root.family; font.pixelSize: Style.font.body; Layout.fillWidth: true }
                Text { text: "↑  " + (root.snapshot.running && root.rates.available ? root.speed(root.rates.up) : "—"); color: root.ink; font.family: root.family; font.pixelSize: Style.font.body }
            }
            RowLayout {
                Layout.fillWidth: true
                ActionButton { text: root.snapshot.auto ? "✓ Auto" : "Auto"; Layout.fillWidth: true; enabled: !root.busy; onClicked: root.act("auto") }
                ActionButton { text: "Test all"; Layout.fillWidth: true; enabled: !root.busy; onClicked: root.act("test") }
                ActionButton { text: "Update subs"; Layout.fillWidth: true; enabled: !root.busy; onClicked: root.act("refresh") }
            }
            RowLayout {
                Layout.fillWidth: true
                ActionButton { text: "Servers"; Layout.fillWidth: true; emphasized: root.tab==="servers"; onClicked: root.tab="servers" }
                ActionButton { text: "Routing"; Layout.fillWidth: true; emphasized: root.tab==="routing"; onClicked: root.tab="routing" }
                ActionButton { text: "Subscriptions"; Layout.fillWidth: true; emphasized: root.tab==="subscriptions"; onClicked: root.tab="subscriptions" }
            }
            Input {
                id: search
                visible: root.tab==="servers"
                Layout.fillWidth: true
                placeholderText: "Search servers or protocol…"
                onTextChanged: root.query=text
                Keys.onDownPressed: { servers.forceActiveFocus(); servers.currentIndex=0 }
            }
            ListView {
                id: servers
                visible: root.tab==="servers"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: root.filtered
                currentIndex: -1
                spacing: Style.space(3)
                boundsBehavior: Flickable.StopAtBounds
                Controls.ScrollBar.vertical: Controls.ScrollBar { policy: Controls.ScrollBar.AsNeeded }
                Keys.onReturnPressed: if (currentIndex>=0 && currentIndex<count) root.act("select",[root.filtered[currentIndex].id])
                Keys.onSpacePressed: if (currentIndex>=0 && currentIndex<count) root.act("select",[root.filtered[currentIndex].id])
                delegate: Rectangle {
                    id: serverRow
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: Style.space(53)
                    radius: Style.cornerRadius
                    color: modelData.selected || (servers.activeFocus && servers.currentIndex===index) || hover.containsMouse ? Qt.rgba(root.ink.r,root.ink.g,root.ink.b,0.075) : "transparent"
                    RowLayout {
                        anchors.fill: parent; anchors.margins: Style.space(8); spacing: Style.space(9)
                        Text { text: serverRow.modelData.selected ? "●" : "○"; color: serverRow.modelData.selected ? Color.accent : root.muted; font.pixelSize: Style.font.body }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: Style.space(2)
                            Text { text: serverRow.modelData.name; textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; color: root.ink; font.family: root.family; font.pixelSize: Style.font.bodySmall }
                            Text { text: serverRow.modelData.protocol; color: root.muted; font.family: root.family; font.pixelSize: Style.font.caption }
                        }
                        Text { text: serverRow.modelData.alive ? serverRow.modelData.delay+" ms" : serverRow.modelData.tested ? "Failed" : "Untested"; color: serverRow.modelData.alive ? Color.accent : root.muted; font.family: root.family; font.pixelSize: Style.font.caption }
                    }
                    MouseArea { id: hover; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: !root.busy; onClicked: root.act("select",[serverRow.modelData.id]) }
                }
                Text { anchors.centerIn: parent; visible: servers.count===0; text: root.query ? "No matching servers" : "Connect to load your subscriptions"; color: root.muted; font.family: root.family; font.pixelSize: Style.font.bodySmall }
            }
            ColumnLayout {
                visible: root.tab==="subscriptions"
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: Style.space(10)
                Repeater {
                    model: root.snapshot.subscriptions || []
                    delegate: Text { required property var modelData; text: "●  "+modelData.name; textFormat: Text.PlainText; color: root.ink; font.family: root.family; font.pixelSize: Style.font.body; Layout.fillWidth: true; elide: Text.ElideRight }
                }
                PanelSeparator { Layout.fillWidth: true; foreground: root.ink }
                Text { text: "ADD SUBSCRIPTION"; color: root.muted; font.family: root.family; font.pixelSize: Style.font.caption }
                Input { id: subName; Layout.fillWidth: true; placeholderText: "Name"; maximumLength: 80 }
                Input { id: subUrl; Layout.fillWidth: true; placeholderText: "https://…"; echoMode: TextInput.Password; maximumLength: 8192 }
                ActionButton { text: "Add subscription"; Layout.fillWidth: true; enabled: !root.busy && subName.text.trim()!=="" && subUrl.text.trim()!==""; onClicked: root.act("add",[subName.text.trim()],subUrl.text.trim()) }
                Text { text: "Sources refresh hourly. Auto checks latency every 3 minutes while connected."; color: root.muted; font.family: root.family; font.pixelSize: Style.font.caption; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                Item { Layout.fillHeight: true }
            }
            ColumnLayout {
                visible: root.tab==="routing"
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: Style.space(8)
                Text { text: "BYPASS VPN"; color: root.ink; font.family: root.family; font.pixelSize: Style.font.body; font.bold: true }
                Text { text: "Listed apps and domains connect directly. Everything else uses the selected VPN server."; color: root.muted; font.family: root.family; font.pixelSize: Style.font.caption; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                ActionButton { text: "Bypass ChatGPT app"; enabled: !root.busy; Layout.fillWidth: true; onClicked: root.act("bypass",["add","app","/usr/lib/chatgpt/ChatGPT"]) }
                RowLayout {
                    ActionButton { text: "App executable"; emphasized: root.appRule; onClicked: root.appRule=true; Layout.fillWidth: true }
                    ActionButton { text: "Domain"; emphasized: !root.appRule; onClicked: root.appRule=false; Layout.fillWidth: true }
                }
                RowLayout {
                    Input { id: bypassValue; Layout.fillWidth: true; placeholderText: root.appRule ? "/usr/bin/app" : "example.com"; maximumLength: 512 }
                    ActionButton { text: "Add"; enabled: !root.busy && bypassValue.text.trim()!==""; onClicked: root.act("bypass",["add",root.appRule ? "app" : "domain",bypassValue.text.trim()]) }
                }
                ListView {
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: Style.space(4)
                    model: root.snapshot.bypass || []
                    Controls.ScrollBar.vertical: Controls.ScrollBar {}
                    delegate: RowLayout {
                        id: bypassRow
                        required property var modelData
                        width: ListView.view.width
                        height: Style.space(46)
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { text: bypassRow.modelData.value; textFormat: Text.PlainText; elide: Text.ElideMiddle; Layout.fillWidth: true; color: root.ink; font.family: root.family; font.pixelSize: Style.font.caption }
                            Text { text: bypassRow.modelData.kind==="app" ? "App · Direct" : "Domain + subdomains · Direct"; color: root.muted; font.family: root.family; font.pixelSize: Style.font.caption }
                        }
                        ActionButton { text: "Remove"; enabled: !root.busy; onClicked: root.act("bypass",["remove",bypassRow.modelData.kind,bypassRow.modelData.value]) }
                    }
                }
                Text { text: "Reopen an app after changing its route. Browser apps share the browser executable. Speeds show all traffic handled by the core, including bypass traffic."; color: root.muted; font.family: root.family; font.pixelSize: Style.font.caption; Layout.fillWidth: true; wrapMode: Text.WordWrap }
            }
            Text { Layout.fillWidth: true; visible: text!==""; text: root.feedback || root.snapshot.error || ""; textFormat: Text.PlainText; color: root.failed ? Color.urgent : Color.accent; font.family: root.family; font.pixelSize: Style.font.caption; wrapMode: Text.WordWrap }
            PanelSeparator { Layout.fillWidth: true; foreground: root.ink }
            RowLayout {
                Layout.fillWidth: true
                Text { text: "WHOLE COMPUTER · TUN"; Layout.fillWidth: true; color: root.muted; font.family: root.family; font.pixelSize: Style.font.caption }
                ActionButton { text: "Copy"; onClicked: root.act("copy") }
                ActionButton { text: "Verify"; enabled: root.snapshot.running && !root.busy; onClicked: root.act("check") }
            }
        }
    }
    component ActionButton: Controls.Button {
        id: actionButton
        property bool emphasized: false
        implicitHeight: Style.space(34)
        implicitWidth: label.implicitWidth + Style.space(20)
        activeFocusOnTab: true
        opacity: enabled ? 1 : 0.4
        contentItem: Text { id: label; text: actionButton.text; color: actionButton.emphasized ? Color.accent : root.ink; font.family: root.family; font.pixelSize: Style.font.caption; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
        background: Rectangle { radius: Style.cornerRadius; color: actionButton.hovered || actionButton.activeFocus ? Qt.rgba(root.ink.r,root.ink.g,root.ink.b,0.12) : Qt.rgba(root.ink.r,root.ink.g,root.ink.b,0.04); border.color: actionButton.activeFocus ? Color.accent : Qt.rgba(root.ink.r,root.ink.g,root.ink.b,0.10) }
    }
    component Input: Controls.TextField {
        color: root.ink
        font.family: root.family
        font.pixelSize: Style.font.bodySmall
        implicitHeight: Style.space(36)
        placeholderTextColor: root.muted
        selectByMouse: true
        background: Rectangle { radius: Style.cornerRadius; color: Qt.rgba(root.ink.r,root.ink.g,root.ink.b,0.03); border.color: parent.activeFocus ? Color.accent : Qt.rgba(root.ink.r,root.ink.g,root.ink.b,0.12) }
    }
}
