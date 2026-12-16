import QtQuick
import QtQuick.Layouts
import qs.services
import qs.modules.common
import qs.modules.common.widgets

ContentPage {
    forceWidth: true

    ContentSection {
        icon: "shield_person"
        title: Translation.tr("Optional services")
        PrivacyOptions {}
    }

    ContentSection {
        icon: "work_alert"
        title: Translation.tr("Work safety")

        ConfigSwitch {
            buttonIcon: "assignment"
            text: Translation.tr("Hide clipboard images copied from sussy sources")
            checked: Config.options.workSafety.enable.clipboard
            onCheckedChanged: {
                Config.options.workSafety.enable.clipboard = checked;
            }
        }
        ConfigSwitch {
            buttonIcon: "wallpaper"
            text: Translation.tr("Hide sussy/anime wallpapers")
            checked: Config.options.workSafety.enable.wallpaper
            onCheckedChanged: {
                Config.options.workSafety.enable.wallpaper = checked;
            }
        }

        ContentSubsection {
            title: Translation.tr("Trigger keywords")
            tooltip: Translation.tr("Comma-separated")
            ConfigStringList {
                placeholderText: Translation.tr("Network names")
                value: Config.options.workSafety.triggerCondition.networkNameKeywords
                onEdited: list => {
                    Config.options.workSafety.triggerCondition.networkNameKeywords = list;
                }
            }
            ConfigStringList {
                placeholderText: Translation.tr("File names")
                value: Config.options.workSafety.triggerCondition.fileKeywords
                onEdited: list => {
                    Config.options.workSafety.triggerCondition.fileKeywords = list;
                }
            }
            ConfigStringList {
                placeholderText: Translation.tr("Links")
                value: Config.options.workSafety.triggerCondition.linkKeywords
                onEdited: list => {
                    Config.options.workSafety.triggerCondition.linkKeywords = list;
                }
            }
        }
    }
}
