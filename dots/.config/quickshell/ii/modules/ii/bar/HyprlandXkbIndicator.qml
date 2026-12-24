import QtQuick
import qs.services
import qs.modules.common
import qs.modules.common.widgets

Loader {
    id: root
    property bool vertical: false
    property color color: Appearance.colors.colOnSurfaceVariant
    active: HyprlandXkb.layoutCodes.length > 1
    visible: active

    function abbreviateLayoutCode(fullCode) {
        return fullCode.split(':').map(layout => {
            const baseLayout = layout.split('-')[0];
            return baseLayout.slice(0, 4);
        }).join('\n');
    }

    sourceComponent: RippleButton {
        implicitWidth: Math.max(26, layoutCodeText.implicitWidth + 4)
        implicitHeight: Math.max(26, layoutCodeText.implicitHeight)
        padding: 0
        Accessible.name: HyprlandXkb.currentLayoutName
        onClicked: HyprlandXkb.next()
        StyledToolTip { text: HyprlandXkb.currentLayoutName }

        contentItem: StyledText {
            id: layoutCodeText
            horizontalAlignment: Text.AlignHCenter
            text: root.abbreviateLayoutCode(HyprlandXkb.currentLayoutCode)
            font.pixelSize: text.includes("\n") ? Appearance.font.pixelSize.smallie : Appearance.font.pixelSize.small
            color: root.color
            animateChange: true
        }
    }
}
