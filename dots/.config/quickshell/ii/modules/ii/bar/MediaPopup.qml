import qs
import qs.modules.common
import qs.modules.common.widgets
import qs.modules.common.functions
import qs.modules.ii.mediaControls
import qs.services
import QtQuick
import QtQuick.Layouts
import Quickshell.Services.Mpris

BarDrawer {
    id: root
    readonly property MprisPlayer player: MprisController.activePlayer

    infoWhenPinned: controls === null
    controls: player ? playerComponent : null

    Component.onCompleted: GlobalStates.mediaDrawers = GlobalStates.mediaDrawers.concat([root])
    Component.onDestruction: GlobalStates.mediaDrawers = GlobalStates.mediaDrawers.filter(drawer => drawer !== root)

    property Component playerComponent: Component {
        PlayerControl {
            player: root.player
            canExpand: true
            originalArtwork: true
            onExpandRequested: GlobalStates.mediaFullscreenRequested(root.player, root.barWindow.screen)
            implicitWidth: Appearance.sizes.mediaControlsWidth
            radius: Appearance.rounding.normal
        }
    }

    ColumnLayout {
        implicitWidth: 240
        spacing: 4

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            MaterialSymbol {
                text: "music_note"
                color: Appearance.colors.colPrimary
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 0

                StyledText {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                    font.weight: Font.DemiBold
                    text: StringUtils.cleanMusicTitle(root.player?.trackTitle) || Translation.tr("No media")
                }

                StyledText {
                    Layout.fillWidth: true
                    visible: text.length > 0
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                    color: Appearance.colors.colSubtext
                    text: root.player?.trackArtist ?? ""
                }
            }
        }

        StyledProgressBar {
            Layout.fillWidth: true
            Layout.topMargin: 4
            visible: (root.player?.length ?? 0) > 0
            value: visible ? (root.player.position || 0) / root.player.length : 0
            Accessible.name: Translation.tr("Playback progress")
        }
    }
}
