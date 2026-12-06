pragma ComponentBehavior: Bound
import qs.services
import qs.modules.common
import qs.modules.common.widgets
import qs.modules.ii.bar
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

BarDrawer {
    id: root

    readonly property bool wantsForecast: root.open && root.pinned
    property bool registered: false
    infoWhenPinned: false

    onWantsForecastChanged: {
        if (registered !== wantsForecast) {
            registered = wantsForecast;
            Weather.forecastConsumers += registered ? 1 : -1;
        }
    }

    Component.onDestruction: {
        if (registered)
            Weather.forecastConsumers--;
    }

    function forecastIcon(code, isDay = true) {
        if (code == null)
            return "cloud";
        if (code === 0)
            return isDay ? "clear_day" : "clear_night";
        if (code <= 2)
            return isDay ? "partly_cloudy_day" : "partly_cloudy_night";
        if (code === 3)
            return "cloud";
        if (code <= 48)
            return "foggy";
        if ((code >= 71 && code <= 77) || code === 85 || code === 86)
            return "weather_snowy";
        if (code >= 95)
            return "thunderstorm";
        return "rainy";
    }

    function temperature(celsius, showUnit = false) {
        if (!Number.isFinite(celsius))
            return "—";
        const value = Weather.useUSCS ? celsius * 1.8 + 32 : celsius;
        return Math.round(value) + "°" + (showUnit ? (Weather.useUSCS ? "F" : "C") : "");
    }

    function forecastTime(timestamp, offset) {
        if (!Number.isFinite(timestamp) || !Number.isFinite(offset))
            return "—";
        const local = new Date((timestamp + offset) * 1000);
        const time = new Date(2000, 0, 15, local.getUTCHours(), local.getUTCMinutes());
        return Qt.locale().toString(time, Qt.locale().timeFormat(Locale.ShortFormat));
    }

    function forecastDay(timestamp, offset) {
        const local = new Date((timestamp + offset) * 1000);
        return Qt.locale().toString(new Date(local.getUTCFullYear(), local.getUTCMonth(), local.getUTCDate(), 12), "dddd");
    }

    CurrentWeather {}

    controls: Component {
        ColumnLayout {
            id: details

            width: 420
            spacing: 10
            readonly property var forecast: Weather.forecast
            readonly property real now: DateTime.clock.date.getTime() / 1000
            readonly property var hours: {
                const times = forecast?.hourly?.time ?? [];
                const first = times.findIndex(time => time >= now);
                return first < 0 ? [] : times.slice(first, first + 24).map((_, index) => first + index);
            }
            readonly property int today: {
                const days = forecast?.daily?.time ?? [];
                return days.findIndex(time => time <= now && now < time + 86400);
            }
            readonly property bool hasForecast: hours.length > 0 && today >= 0

            RowLayout {
                Layout.fillWidth: true

                CurrentWeather {
                    Layout.fillWidth: true
                }

                RippleButtonWithIcon {
                    mainText: Translation.tr("Refresh")
                    materialIcon: "refresh"
                    enabled: !Weather.currentLoading && !Weather.forecastLoading
                    onClicked: Weather.refreshForecast()
                }
            }

            StyledText {
                Layout.fillWidth: true
                visible: !details.hasForecast || Weather.forecastFailed
                color: Appearance.colors.colSubtext
                text: details.hasForecast ? Translation.tr("Showing the last available forecast")
                    : Weather.currentLoading || Weather.forecastLoading ? Translation.tr("Loading forecast…")
                    : Translation.tr("Forecast unavailable")
                horizontalAlignment: Text.AlignHCenter
            }

            StyledPopupHeaderRow {
                visible: details.hasForecast
                icon: "schedule"
                label: Translation.tr("Next 24 hours")
            }

            Flickable {
                id: hourlyList
                Layout.fillWidth: true
                visible: details.hasForecast
                implicitHeight: hourCards.implicitHeight + 10
                contentWidth: hourCards.implicitWidth
                contentHeight: height
                flickableDirection: Flickable.HorizontalFlick
                boundsBehavior: Flickable.StopAtBounds
                clip: true

                Connections {
                    target: Weather
                    function onForecastKeyChanged() {
                        hourlyList.contentX = 0;
                    }
                }

                WheelHandler {
                    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                    onWheel: wheel => {
                        const delta = wheel.pixelDelta.y || wheel.angleDelta.y / 2;
                        hourlyList.contentX = Math.max(0, Math.min(hourlyList.contentWidth - hourlyList.width,
                            hourlyList.contentX - delta));
                        wheel.accepted = true;
                    }
                }

                ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AlwaysOn }

                Row {
                    id: hourCards
                    spacing: 4
                    Repeater {
                        model: details.hasForecast ? details.hours : []
                        Rectangle {
                            id: hour
                            required property int modelData
                            readonly property var readings: details.forecast?.hourly
                            width: 66
                            height: hourlyValues.implicitHeight + 12
                            color: Appearance.colors.colLayer2
                            radius: Appearance.rounding.small

                            ColumnLayout {
                                id: hourlyValues
                                anchors.centerIn: parent
                                spacing: 2

                                StyledText {
                                    Layout.alignment: Qt.AlignHCenter
                                    text: root.forecastTime(hour.readings?.time?.[hour.modelData], details.forecast?.offset)
                                    color: Appearance.colors.colSubtext
                                    font.pixelSize: Appearance.font.pixelSize.smaller
                                }
                                MaterialSymbol {
                                    Layout.alignment: Qt.AlignHCenter
                                    text: root.forecastIcon(hour.readings?.weather_code?.[hour.modelData], hour.readings?.is_day?.[hour.modelData] !== 0)
                                    color: Appearance.colors.colPrimary
                                }
                                StyledText {
                                    Layout.alignment: Qt.AlignHCenter
                                    text: root.temperature(hour.readings?.temperature_2m?.[hour.modelData], true)
                                }
                                StyledText {
                                    Layout.alignment: Qt.AlignHCenter
                                    readonly property var probability: hour.readings?.precipitation_probability?.[hour.modelData]
                                    text: probability == null ? "—" : probability + "%"
                                    Accessible.name: Translation.tr("Precipitation probability: %1").arg(text)
                                    color: Appearance.colors.colSubtext
                                }
                            }
                        }
                    }
                }
            }

            StyledPopupHeaderRow {
                visible: details.hasForecast
                icon: "date_range"
                label: Translation.tr("Daily forecast")
            }

            Repeater {
                model: details.hasForecast ? details.forecast.daily.time.length - details.today : 0
                delegate: RowLayout {
                    id: day
                    required property int index
                    readonly property int dayIndex: details.today + index
                    readonly property var readings: details.forecast?.daily
                    Layout.fillWidth: true

                    StyledText {
                        Layout.fillWidth: true
                        text: day.index === 0 ? Translation.tr("Today") : root.forecastDay(day.readings?.time?.[day.dayIndex], details.forecast?.offset)
                    }
                    MaterialSymbol {
                        text: root.forecastIcon(day.readings?.weather_code?.[day.dayIndex])
                        color: Appearance.colors.colPrimary
                    }
                    StyledText {
                        readonly property var probability: day.readings?.precipitation_probability_max?.[day.dayIndex]
                        Layout.preferredWidth: 48
                        horizontalAlignment: Text.AlignRight
                        text: probability == null ? "—" : probability + "%"
                        Accessible.name: Translation.tr("Precipitation probability: %1").arg(text)
                        color: Appearance.colors.colSubtext
                    }
                    StyledText {
                        Layout.preferredWidth: 100
                        horizontalAlignment: Text.AlignRight
                        text: root.temperature(day.readings?.temperature_2m_min?.[day.dayIndex]) + " / "
                            + root.temperature(day.readings?.temperature_2m_max?.[day.dayIndex], true)
                    }
                }
            }

            ColumnLayout {
                id: daylight
                Layout.fillWidth: true
                visible: details.hasForecast
                spacing: 6
                readonly property var daily: details.forecast?.daily
                readonly property var start: daily?.time?.[details.today]
                readonly property var sunrise: daily?.sunrise?.[details.today]
                readonly property var sunset: daily?.sunset?.[details.today]
                readonly property bool available: Number.isFinite(sunrise) && Number.isFinite(sunset) && sunset > sunrise

                function position(time) {
                    return Number.isFinite(start) && Number.isFinite(time)
                        ? Math.max(0, Math.min(1, (time - start) / 86400)) : 0;
                }

                StyledPopupHeaderRow {
                    icon: "wb_twilight"
                    label: Translation.tr("Daylight")
                }

                Rectangle {
                    id: daylightTrack
                    visible: daylight.available
                    Layout.fillWidth: true
                    implicitHeight: 8
                    radius: height / 2
                    color: Appearance.colors.colLayer2

                    Rectangle {
                        x: daylight.position(daylight.sunrise) * daylightTrack.width
                        width: (daylight.position(daylight.sunset) - daylight.position(daylight.sunrise)) * daylightTrack.width
                        height: parent.height
                        radius: height / 2
                        color: Appearance.colors.colPrimary
                    }

                    Rectangle {
                        width: 12
                        height: width
                        x: daylight.position(details.now) * (daylightTrack.width - width)
                        anchors.verticalCenter: parent.verticalCenter
                        radius: width / 2
                        color: Appearance.colors.colOnSurface
                        border.color: Appearance.m3colors.m3surface
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    visible: daylight.available

                    StyledText {
                        Layout.fillWidth: true
                        text: daylight.available ? Translation.tr("Sunrise %1").arg(root.forecastTime(daylight.sunrise, details.forecast?.offset)) : ""
                        color: Appearance.colors.colSubtext
                    }
                    StyledText {
                        text: daylight.available ? Translation.tr("Sunset %1").arg(root.forecastTime(daylight.sunset, details.forecast?.offset)) : ""
                        color: Appearance.colors.colSubtext
                    }
                }

                StyledText {
                    visible: !daylight.available
                    text: Translation.tr("Sunrise and sunset unavailable")
                    color: Appearance.colors.colSubtext
                }
            }

            StyledText {
                visible: details.hasForecast
                Layout.alignment: Qt.AlignRight
                text: Translation.tr("Forecast data by %1 (%2)")
                    .arg('<a href="https://open-meteo.com/">Open-Meteo</a>')
                    .arg('<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>')
                textFormat: Text.StyledText
                font.pixelSize: Appearance.font.pixelSize.smaller
                onLinkActivated: link => Qt.openUrlExternally(link)
            }
        }
    }

    component CurrentWeather: RowLayout {
        spacing: 8

        MaterialSymbol {
            text: Weather.data.wCode ? Icons.getWeatherIcon(Weather.data.wCode) : "cloud"
            color: Appearance.colors.colPrimary
            iconSize: 28
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0

            StyledText {
                Layout.fillWidth: true
                text: Weather.data.city || Translation.tr("Weather")
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: Appearance.colors.colSubtext
            }
            StyledText {
                font.pixelSize: Appearance.font.pixelSize.larger
                font.weight: Font.DemiBold
                text: Weather.data.temp || "—"
            }
        }
    }
}
