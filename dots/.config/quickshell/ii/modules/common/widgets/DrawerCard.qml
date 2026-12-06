pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects
import qs.modules.common

Rectangle {
    id: card
    default property alias content: viewport.data
    required property bool open
    required property bool vertical
    required property bool atEnd
    required property rect origin
    required property rect destination
    property real overshootRoom: 0
    property bool resizing: false
    property real progress: 0
    property real overshootLimit: Infinity
    signal closed

    onOpenChanged: {
        morph.stop();
        morph.to = open ? 1 : 0;
        morph.duration = Math.round(Math.abs(morph.to - progress) * (open ? 380 : 300));
        morph.start();
    }

    NumberAnimation {
        id: morph
        target: card
        property: "progress"
        easing.type: card.open ? Easing.Linear : Easing.OutQuad
        onFinished: {
            settle.stop();
            card.overshootLimit = Infinity;
            if (!card.open) card.closed();
        }
    }

    function phase(start, end) {
        const t = Math.max(0, Math.min(1, (progress - start) / (end - start)));
        return t * t * (3 - 2 * t);
    }

    readonly property real lengthPhase: phase(0.08, 0.83)
    readonly property real depthPhase: phase(0.02, 0.64)
    readonly property real reveal: phase(0.32, 0.88)
    readonly property real horizontalPhase: vertical ? depthPhase : lengthPhase
    readonly property real verticalPhase: vertical ? lengthPhase : depthPhase
    readonly property real targetDepth: vertical ? destination.width : destination.height
    readonly property real openingOvershoot: Math.min(24, targetDepth * 0.09, overshootRoom)
        * (phase(0.15, 0.62) - phase(0.62, 1))
    readonly property real overshoot: Math.min(openingOvershoot, overshootLimit)

    function settleOvershoot() {
        if (progress > 0 && progress < 1) {
            settle.stop();
            overshootLimit = overshoot;
            settle.start();
        }
    }

    NumberAnimation {
        id: settle
        target: card
        property: "overshootLimit"
        to: 0
        duration: 120
        easing.type: Easing.OutQuad
    }

    readonly property real outwardOffset: atEnd ? -overshoot : overshoot
    x: origin.x + (destination.x - origin.x) * horizontalPhase + (vertical ? outwardOffset : 0)
    y: origin.y + (destination.y - origin.y) * verticalPhase + (vertical ? 0 : outwardOffset)
    width: origin.width + (destination.width - origin.width) * horizontalPhase
    height: origin.height + (destination.height - origin.height) * verticalPhase
    radius: Math.min(width / 2, height / 2, Appearance.rounding.normal + (1 - lengthPhase) * Math.min(width, height) / 2)
    color: Appearance.m3colors.m3surfaceContainer
    opacity: phase(0, 0.12)
    visible: progress > 0
    enabled: open && depthPhase === 1

    StyledRectangularShadow {
        z: -1
        target: card
        opacity: card.lengthPhase
        cached: !morph.running && !card.resizing
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        onWheel: event => event.accepted = true
    }

    Rectangle {
        id: outline
        anchors.fill: parent
        radius: card.radius
        visible: false
        layer.enabled: viewport.layer.enabled
    }

    Item {
        id: viewport
        anchors.fill: parent
        clip: true
        opacity: card.reveal
        layer.enabled: GraphicsInfo.api !== GraphicsInfo.Software && card.visible && (morph.running || card.resizing)
        layer.effect: MultiEffect {
            autoPaddingEnabled: false
            blurEnabled: true
            blurMax: 12
            blur: 1 - card.reveal
            maskEnabled: true
            maskSource: outline
        }
    }
}
