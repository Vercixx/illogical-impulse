pragma Singleton
pragma ComponentBehavior: Bound

import Quickshell
import Quickshell.Io
import QtQuick
import QtPositioning
import qs.modules.common

Singleton {
    id: root

    readonly property int fetchInterval: Math.max(1, Config.options.bar.weather.fetchInterval) * 60000
    readonly property string city: Config.options.bar.weather.city
    readonly property bool useUSCS: Config.options.bar.weather.useUSCS
    readonly property bool gpsActive: Config.options.bar.weather.enableGPS && !gpsUnavailable
    property bool gpsUnavailable: false
    property var location: null
    property var coordinates: null
    property string resolvedLocation: ""
    readonly property string requestedLocation: gpsActive && location
        ? location.latitude.toFixed(3) + "," + location.longitude.toFixed(3) : city.trim()
    readonly property string forecastKey: coordinates && resolvedLocation === requestedLocation
        ? coordinates.latitude + "," + coordinates.longitude : ""
    property int forecastConsumers: 0
    property var cachedForecast: null
    readonly property var forecast: cachedForecast?.key === forecastKey ? cachedForecast : null
    property bool forecastFailed: false
    readonly property bool currentLoading: fetcher.running
    readonly property bool forecastLoading: forecastFetcher.running

    property var data: ({city: "", temp: "", wCode: ""})

    onUseUSCSChanged: Qt.callLater(getData)
    onRequestedLocationChanged: Qt.callLater(getData)
    onForecastKeyChanged: {
        forecastFailed = false;
        Qt.callLater(ensureForecast);
    }

    function getData() {
        if (fetcher.running)
            return;
        fetcher.locationKey = requestedLocation;
        fetcher.unitSetting = useUSCS;
        fetcher.command = ["curl", "-fsS", "--max-time", "10",
            "https://wttr.in/" + encodeURIComponent(requestedLocation) + "?format=j1"];
        fetcher.running = true;
    }

    function refreshForecast() {
        getData();
        ensureForecast(true);
    }

    function ensureForecast(force = false) {
        if (forecastConsumers < 1 || !forecastKey || forecastFetcher.running)
            return;
        if (!force && forecast && Date.now() - forecast.fetchedAt < fetchInterval)
            return;
        forecastFetcher.key = forecastKey;
        forecastFetcher.command = ["curl", "-fsS", "--max-time", "10",
            "https://api.open-meteo.com/v1/forecast?latitude=" + coordinates.latitude
            + "&longitude=" + coordinates.longitude + "&timezone=auto&timeformat=unixtime&forecast_days=5"
            + "&hourly=temperature_2m,precipitation_probability,weather_code,is_day"
            + "&daily=temperature_2m_min,temperature_2m_max,weather_code,precipitation_probability_max,sunrise,sunset"];
        forecastFetcher.running = true;
    }

    function readCoordinates(place) {
        if (!place || place.latitude == null || place.longitude == null
            || String(place.latitude).trim() === "" || String(place.longitude).trim() === "")
            return null;
        const latitude = Number(place.latitude);
        const longitude = Number(place.longitude);
        return Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180 ? {latitude, longitude} : null;
    }

    Process {
        id: fetcher
        property string locationKey
        property bool unitSetting
        stdout: StdioCollector { id: currentOutput }

        onExited: exitCode => {
            if (locationKey !== root.requestedLocation || unitSetting !== root.useUSCS) {
                Qt.callLater(root.getData);
                return;
            }
            if (exitCode !== 0)
                return;
            try {
                const result = JSON.parse(currentOutput.text);
                const current = result.current_condition?.[0];
                if (!current)
                    return;
                const place = result.nearest_area?.[0];
                const temp = root.useUSCS ? current.temp_F : current.temp_C;
                root.data = {
                    city: place?.areaName?.[0]?.value || root.city,
                    temp: temp == null || temp === "" ? "" : temp + (root.useUSCS ? "°F" : "°C"),
                    wCode: current.weatherCode ?? ""
                };
                root.coordinates = root.gpsActive && root.location
                    ? root.readCoordinates(root.location) : root.readCoordinates(place);
                root.resolvedLocation = locationKey;
            } catch (error) {
                console.warn("[WeatherService] " + error.message);
            }
        }
    }

    Process {
        id: forecastFetcher
        property string key
        stdout: StdioCollector { id: forecastOutput }

        onExited: exitCode => {
            if (key !== root.forecastKey) {
                Qt.callLater(root.ensureForecast);
                return;
            }
            if (exitCode === 0) {
                try {
                    const result = JSON.parse(forecastOutput.text);
                    if (result.hourly?.time?.length && result.daily?.time?.length && Number.isFinite(result.utc_offset_seconds)) {
                        root.cachedForecast = {
                            key,
                            fetchedAt: Date.now(),
                            offset: result.utc_offset_seconds,
                            hourly: result.hourly,
                            daily: result.daily
                        };
                        root.forecastFailed = false;
                        return;
                    }
                } catch (error) {
                    console.warn("[WeatherService] " + error.message);
                }
            }
            root.forecastFailed = true;
        }
    }

    PositionSource {
        active: root.gpsActive
        updateInterval: root.fetchInterval

        onPositionChanged: {
            if (position.latitudeValid && position.longitudeValid)
                root.location = {latitude: position.coordinate.latitude, longitude: position.coordinate.longitude};
        }

        onValidityChanged: {
            if (root.gpsActive && !valid) {
                root.gpsUnavailable = true;
                Quickshell.execDetached(["notify-send", Translation.tr("Weather Service"),
                    Translation.tr("Cannot find a GPS service. Using the fallback method instead."), "-a", "Shell"]);
            }
        }
    }

    Connections {
        target: Config.options.bar.weather
        function onEnableGPSChanged() {
            if (Config.options.bar.weather.enableGPS)
                root.gpsUnavailable = false;
        }
    }

    Timer {
        running: true
        repeat: true
        interval: root.fetchInterval
        triggeredOnStart: true
        onTriggered: root.getData()
    }

    Timer {
        running: root.forecastConsumers > 0
        repeat: true
        interval: root.fetchInterval
        triggeredOnStart: true
        onTriggered: root.ensureForecast()
    }
}
