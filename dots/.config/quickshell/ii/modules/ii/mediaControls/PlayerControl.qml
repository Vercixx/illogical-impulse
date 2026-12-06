pragma ComponentBehavior: Bound
import qs.modules.common
import qs.modules.common.models
import qs.modules.common.widgets
import qs.services
import qs.modules.common.functions
import Qt5Compat.GraphicalEffects
import QtQuick
import QtQuick.Effects
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Services.Mpris

Item { // Player instance
    id: root
    required property MprisPlayer player
    property bool canExpand: false
    property bool originalArtwork: false
    signal expandRequested()
    readonly property string artUrl: player?.trackArtUrl ?? ""
    property string artDownloadLocation: Directories.coverArt
    property string artFileName: Qt.md5(artUrl)
    property string artFilePath: `${artDownloadLocation}/${artFileName}`
    readonly property color artDominantColor: root.originalArtwork ? artAccent
        : ColorUtils.mix(artAccent, Appearance.colors.colPrimaryContainer, 0.8)
    readonly property color artAccent: colorQuantizer.colors[0] ?? Appearance.colors.colPrimary
    property string downloadedArtPath: ""
    property real maxVisualizerValue: 1000 // Max value in the data points
    property int visualizerSmoothing: 2 // Number of points to average for smoothing
    property real radius

    readonly property string displayedArtFilePath: root.artUrl && root.downloadedArtPath === root.artFilePath
        ? Qt.resolvedUrl(root.artFilePath) : ""
    readonly property real playbackProgress: (root.player?.length ?? 0) > 0
        ? (root.player.position || 0) / root.player.length : 0
    readonly property string appIconName: AppSearch.guessIcon(player?.desktopEntry || player?.identity)
    readonly property color scrimColor: ColorUtils.mix(Appearance.colors.colLayer0, root.artDominantColor, 0.75)
    readonly property color contentColor: root.originalArtwork && art.status === Image.Ready
        ? ColorUtils.mix("white", root.artDominantColor, 0.9)
        : ColorUtils.mix(Appearance.colors.colOnLayer0, root.artDominantColor, 0.85)

    implicitHeight: Appearance.sizes.mediaControlsHeight + lyricsSlot.height

    Component.onCompleted: {
        Cava.consumers++;
        downloadArt();
    }
    Component.onDestruction: Cava.consumers--

    function cycleOutputDevice() {
        const devices = Audio.outputDevices;
        const current = devices.findIndex(node => node.id === Audio.sink?.id);
        Audio.setDefaultSink(devices[(current + 1) % devices.length]);
    }

    function cycleLoopState() {
        if (root.player.loopState === MprisLoopState.None)
            root.player.loopState = MprisLoopState.Playlist;
        else if (root.player.loopState === MprisLoopState.Playlist)
            root.player.loopState = MprisLoopState.Track;
        else
            root.player.loopState = MprisLoopState.None;
    }

    component ControlButton: RippleButton {
        id: controlButton
        property string iconName
        property bool dimmed: false

        implicitWidth: 36
        implicitHeight: 36
        buttonRadius: Appearance.rounding.full
        colBackground: ColorUtils.transparentize(root.contentColor, 1)
        colBackgroundHover: ColorUtils.transparentize(root.contentColor, 0.88)
        colRipple: ColorUtils.transparentize(root.contentColor, 0.75)

        contentItem: MaterialSymbol {
            iconSize: 26
            horizontalAlignment: Text.AlignHCenter
            color: root.contentColor
            opacity: controlButton.dimmed ? 0.45 : 1
            text: controlButton.iconName

            Behavior on color {
                animation: Appearance.animation.elementMoveFast.colorAnimation.createObject(this)
            }
            Behavior on opacity {
                animation: Appearance.animation.elementMoveFast.numberAnimation.createObject(this)
            }
        }
    }

    Timer { // Force update for revision
        running: root.player?.playbackState == MprisPlaybackState.Playing
        interval: Config.options.media.showLyrics && root.player?.positionSupported ? 150 : Config.options.resources.updateInterval
        repeat: true
        onTriggered: {
            root.player.positionChanged()
        }
    }

    function downloadArt() {
        if (!artUrl || root.displayedArtFilePath || coverArtDownloader.running)
            return;
        coverArtDownloader.targetPath = artFilePath;
        coverArtDownloader.command = ["bash", "-c",
            '[ -s "$2" ] && exit 0; mkdir -p -- "$(dirname -- "$2")" || exit 1; '
            + 'tmp=$(mktemp -- "$2.XXXXXX") || exit 1; '
            + "trap 'rm -f -- \"$tmp\"' EXIT; "
            + 'curl --fail --silent --location --max-time 10 --proto "=https,http,file" --proto-redir "=https,http" '
            + '--output "$tmp" -- "$1" && [ -s "$tmp" ] && mv -- "$tmp" "$2"',
            "download-cover-art", artUrl, artFilePath];
        coverArtDownloader.running = true;
    }

    onArtFilePathChanged: Qt.callLater(downloadArt)

    Process {
        id: coverArtDownloader
        property string targetPath
        onExited: exitCode => {
            if (exitCode === 0)
                root.downloadedArtPath = targetPath;
            if (targetPath !== root.artFilePath)
                Qt.callLater(root.downloadArt);
        }
    }

    ColorQuantizer {
        id: colorQuantizer
        source: root.displayedArtFilePath
        depth: 0 // 2^0 = 1 color
        rescaleSize: 1 // Rescale to 1x1 pixel for faster processing
    }

    property QtObject blendedColors: AdaptedMaterialScheme {
        color: artDominantColor
    }

    StyledRectangularShadow {
        target: background
    }
    Rectangle { // Background
        id: background
        anchors.fill: parent
        anchors.margins: Appearance.sizes.elevationMargin
        anchors.bottomMargin: Appearance.sizes.elevationMargin + lyricsSlot.height
        color: root.originalArtwork ? Appearance.colors.colLayer0 : blendedColors.colLayer0
        radius: root.radius

        layer.enabled: !root.originalArtwork || GraphicsInfo.api !== GraphicsInfo.Software
        clip: root.originalArtwork && !layer.enabled
        layer.effect: OpacityMask {
            maskSource: Rectangle {
                width: background.width
                height: background.height
                radius: background.radius
            }
        }

        StyledImage {
            id: art
            anchors.fill: parent
            source: root.displayedArtFilePath
            fillMode: Image.PreserveAspectCrop
            cache: false
            antialiasing: true
            asynchronous: true

            layer.enabled: !root.originalArtwork
            layer.effect: MultiEffect {
                colorization: 1
                colorizationColor: blendedColors.colPrimary
                brightness: Appearance.m3colors.darkmode ? -0.3 : 0.3
            }
        }

        Rectangle { // Scrim
            anchors.fill: parent
            visible: !root.originalArtwork || art.status === Image.Ready
            gradient: root.originalArtwork ? neutralScrim : tintedScrim

            Gradient {
                id: neutralScrim

                GradientStop { position: 0; color: "#bf000000" }
                GradientStop { position: 0.15; color: "#80000000" }
                GradientStop { position: 0.38; color: "#00000000" }
                GradientStop { position: 0.59; color: "#80000000" }
                GradientStop { position: 1; color: "#cc000000" }
            }

            Gradient {
                id: tintedScrim
                orientation: Gradient.Horizontal
                GradientStop {
                    position: 0
                    color: ColorUtils.transparentize(root.scrimColor, 0.15)
                }
                GradientStop {
                    position: 1
                    color: ColorUtils.transparentize(root.scrimColor, 0.45)
                }
            }
        }

        WaveVisualizer {
            id: visualizerCanvas
            anchors.fill: parent
            live: root.player?.isPlaying ?? false
            points: Cava.points
            maxVisualizerValue: root.maxVisualizerValue
            smoothing: root.visualizerSmoothing
            color: blendedColors.colPrimary
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 16
            spacing: 0

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Item {
                    implicitWidth: 28
                    implicitHeight: 28

                    AppIcon {
                        anchors.fill: parent
                        visible: AppSearch.iconExists(root.appIconName)
                        source: Quickshell.iconPath(root.appIconName)
                        implicitSize: 28
                    }
                    MaterialSymbol {
                        anchors.centerIn: parent
                        visible: !AppSearch.iconExists(root.appIconName)
                        iconSize: Appearance.font.pixelSize.hugeass
                        fill: 1
                        color: root.contentColor
                        text: "music_note"
                    }
                }

                Item {
                    Layout.fillWidth: true
                }

                RippleButton {
                    id: outputChip
                    Layout.maximumWidth: 200
                    implicitHeight: 32
                    horizontalPadding: 12
                    enabled: Audio.outputDevices.length > 1
                    buttonRadius: Appearance.rounding.full
                    colBackground: blendedColors.colPrimary
                    colBackgroundHover: blendedColors.colPrimaryHover
                    colRipple: blendedColors.colPrimaryActive
                    releaseAction: () => root.cycleOutputDevice()

                    contentItem: RowLayout {
                        spacing: 6

                        MaterialSymbol {
                            iconSize: Appearance.font.pixelSize.larger
                            color: blendedColors.colOnPrimary
                            text: "media_output"
                        }
                        StyledText {
                            Layout.fillWidth: true
                            font.pixelSize: Appearance.font.pixelSize.small
                            color: blendedColors.colOnPrimary
                            elide: Text.ElideRight
                            text: Audio.sink ? Audio.friendlyDeviceName(Audio.sink) : Translation.tr("Unknown")
                            animateChange: true
                        }
                    }
                }

                ControlButton {
                    visible: root.canExpand
                    iconName: "fullscreen"
                    Accessible.name: Translation.tr("Open fullscreen player")
                    onClicked: root.expandRequested()

                    StyledToolTip {
                        text: Translation.tr("Open fullscreen player")
                    }
                }
            }

            Item {
                Layout.fillHeight: true
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignBottom
                    spacing: 0

                    StyledText {
                        Layout.fillWidth: true
                        font.pixelSize: Appearance.font.pixelSize.larger
                        color: root.contentColor
                        elide: Text.ElideRight
                        text: StringUtils.cleanMusicTitle(root.player?.trackTitle) || "Untitled"
                        animateChange: true
                        animationDistanceX: 6
                        animationDistanceY: 0
                    }
                    StyledText {
                        Layout.fillWidth: true
                        font.pixelSize: Appearance.font.pixelSize.small
                        color: root.originalArtwork ? root.contentColor : blendedColors.colSubtext
                        elide: Text.ElideRight
                        text: root.player?.trackArtist ?? ""
                        animateChange: true
                        animationDistanceX: 6
                        animationDistanceY: 0
                    }
                }

                RippleButton {
                    id: playPauseButton
                    property real size: 56
                    implicitWidth: size
                    implicitHeight: size
                    downAction: () => root.player.togglePlaying();

                    buttonRadius: root.player?.isPlaying ? Appearance?.rounding.large : size / 2
                    colBackground: blendedColors.colPrimary
                    colBackgroundHover: blendedColors.colPrimaryHover
                    colRipple: blendedColors.colPrimaryActive

                    contentItem: MaterialSymbol {
                        iconSize: Appearance.font.pixelSize.hugeass
                        fill: 1
                        horizontalAlignment: Text.AlignHCenter
                        color: blendedColors.colOnPrimary
                        text: root.player?.isPlaying ? "pause" : "play_arrow"
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 6
                Layout.leftMargin: -8
                Layout.rightMargin: -8
                spacing: 2

                ControlButton {
                    iconName: "skip_previous"
                    downAction: () => root.player?.previous()
                }

                Item {
                    Layout.fillWidth: true
                    implicitHeight: Math.max(sliderLoader.implicitHeight, progressBarLoader.implicitHeight)

                    Loader {
                        id: sliderLoader
                        anchors.fill: parent
                        active: root.player?.canSeek ?? false
                        sourceComponent: StyledSlider {
                            configuration: StyledSlider.Configuration.Wavy
                            highlightColor: root.contentColor
                            trackColor: ColorUtils.transparentize(root.contentColor, 0.7)
                            handleColor: root.contentColor
                            value: root.playbackProgress
                            tooltipContent: `${StringUtils.friendlyTimeForSeconds(value * (root.player?.length ?? 0))} / ${StringUtils.friendlyTimeForSeconds(root.player?.length)}`
                            onMoved: {
                                root.player.position = value * root.player.length;
                            }
                        }
                    }

                    Loader {
                        id: progressBarLoader
                        anchors {
                            verticalCenter: parent.verticalCenter
                            left: parent.left
                            right: parent.right
                        }
                        active: !(root.player?.canSeek ?? false)
                        sourceComponent: StyledProgressBar {
                            wavy: root.player?.isPlaying ?? false
                            highlightColor: root.contentColor
                            trackColor: ColorUtils.transparentize(root.contentColor, 0.7)
                            value: root.playbackProgress
                        }
                    }
                }

                ControlButton {
                    iconName: "skip_next"
                    downAction: () => root.player?.next()
                }

                ControlButton {
                    visible: root.player?.shuffleSupported ?? false
                    iconName: "shuffle"
                    dimmed: !root.player?.shuffle
                    downAction: () => root.player.shuffle = !root.player.shuffle
                }

                ControlButton {
                    visible: root.player?.loopSupported ?? false
                    iconName: root.player?.loopState === MprisLoopState.Track ? "repeat_one" : "repeat"
                    dimmed: root.player?.loopState === MprisLoopState.None
                    downAction: () => root.cycleLoopState()
                }
            }
        }
    }

    Item {
        id: lyricsSlot
        readonly property bool shown: lyricsPreview.active && lyricsPreview.implicitHeight > 0
        readonly property int gap: 8
        readonly property int padding: 8
        anchors.left: background.left
        anchors.right: background.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Appearance.sizes.elevationMargin
        height: shown ? lyricsPreview.implicitHeight + gap + 2 * padding : 0

        Behavior on height {
            animation: Appearance.animation.elementResize.numberAnimation.createObject(this)
        }

        Rectangle {
            y: lyricsSlot.gap
            width: parent.width
            height: Math.max(0, parent.height - y)
            radius: root.radius
            color: Qt.darker(Appearance.m3colors.m3surfaceContainer, 1.15)
            visible: height > 0
            opacity: lyricsSlot.shown ? 1 : 0
            clip: true

            Behavior on opacity {
                animation: Appearance.animation.elementMoveFast.numberAnimation.createObject(this)
            }

            Loader {
                id: lyricsPreview
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: lyricsSlot.padding
                active: root.canExpand && Config.options.media.showLyrics
                sourceComponent: LyricsView {
                    player: root.player
                    compact: true
                }
            }
        }
    }
}
