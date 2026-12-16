import QtQuick
import QtQuick.Layouts
import qs.services
import qs.modules.common

ColumnLayout {
    Layout.fillWidth: true
    spacing: 16

    component Choice: ColumnLayout {
        id: row
        required property string title
        required property string description
        property alias value: selection.currentValue
        property alias options: selection.options
        signal selected(var choice)
        Layout.fillWidth: true

        StyledText {
            text: row.title
            font.weight: Font.Medium
        }
        StyledText {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Appearance.colors.colSubtext
            text: row.description
        }
        ConfigSelectionArray {
            id: selection
            onSelected: choice => row.selected(choice)
            options: [
                { displayName: Translation.tr("Off"), value: false },
                { displayName: Translation.tr("On"), value: true }
            ]
        }
    }

    Choice {
        title: Translation.tr("AI")
        description: Translation.tr("Your messages may be logged by an online provider. That also includes attachments and desktop details, including the currently focused window.")
        value: Config.options.policies.ai
        onSelected: choice => Config.options.policies.ai = choice
        options: [
            { displayName: Translation.tr("Off"), value: 0 },
            { displayName: Translation.tr("Local only"), value: 2 },
            { displayName: Translation.tr("Allow online models"), value: 1 }
        ]
    }

    Choice {
        title: Translation.tr("Anime boorus")
        description: Translation.tr("Your search tags will be sent to an online provider, which may log them depending on the privacy policy. Results may include NSFW content (Not Safe For Work). Hidden hides the sidebar tab, but still allows search requests to go through.")
        value: Config.options.policies.weeb
        onSelected: choice => Config.options.policies.weeb = choice
        options: [
            { displayName: Translation.tr("Off"), value: 0 },
            { displayName: Translation.tr("Hidden"), value: 2 },
            { displayName: Translation.tr("On"), value: 1 }
        ]
    }

    Choice {
        title: Translation.tr("Translator")
        description: Translation.tr("Text you type into the Translator tab in the left sidebar will be sent to a translation provider as you type, which may log it depending on the privacy policy.")
        value: Config.options.sidebar.translator.enable
        onSelected: choice => Config.options.sidebar.translator.enable = choice
    }

    Choice {
        title: Translation.tr("Show lyrics")
        description: Translation.tr("Currently playing track's details (such as track's name and authors) will be sent to an online provider, which may log them depending on the privacy policy.")
        value: Config.options.media.showLyrics
        onSelected: choice => Config.options.media.showLyrics = choice
    }
}
