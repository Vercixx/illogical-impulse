import sys

from gi.repository import Gio, GLib


PLAYER = "org.mpris.MediaPlayer2"
FIXTURE = "org.example.IITest"
STATUS = "org.kde.StatusNotifierItem"
OBJECTS = {
    "/org/mpris/MediaPlayer2": """
        <interface name="org.mpris.MediaPlayer2">
          <property name="Identity" type="s" access="read"/>
          <property name="CanQuit" type="b" access="read"/>
          <property name="CanRaise" type="b" access="read"/>
          <property name="HasTrackList" type="b" access="read"/>
          <property name="SupportedUriSchemes" type="as" access="read"/>
          <property name="SupportedMimeTypes" type="as" access="read"/>
          <property name="DesktopEntry" type="s" access="read"/>
        </interface>
        <interface name="org.mpris.MediaPlayer2.Player">
          <method name="PlayPause"/>
          <method name="Pause"/>
          <method name="Play"/>
          <method name="Stop"/>
          <method name="Next"/>
          <method name="Previous"/>
          <method name="Seek"><arg type="x" direction="in"/></method>
          <method name="SetPosition"><arg type="o" direction="in"/><arg type="x" direction="in"/></method>
          <signal name="Seeked"><arg type="x"/></signal>
          <property name="PlaybackStatus" type="s" access="read"/>
          <property name="Metadata" type="a{sv}" access="read"/>
          <property name="Position" type="x" access="read"/>
          <property name="Rate" type="d" access="read"/>
          <property name="Volume" type="d" access="read"/>
          <property name="MinimumRate" type="d" access="read"/>
          <property name="MaximumRate" type="d" access="read"/>
          <property name="CanControl" type="b" access="read"/>
          <property name="CanPlay" type="b" access="read"/>
          <property name="CanPause" type="b" access="read"/>
          <property name="CanSeek" type="b" access="read"/>
          <property name="CanGoNext" type="b" access="read"/>
          <property name="CanGoPrevious" type="b" access="read"/>
        </interface>""",
    "/StatusNotifierItem": """
        <interface name="org.kde.StatusNotifierItem">
          <method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
          <method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
          <method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
          <method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
          <property name="Category" type="s" access="read"/>
          <property name="Id" type="s" access="read"/>
          <property name="Title" type="s" access="read"/>
          <property name="Status" type="s" access="read"/>
          <property name="IconName" type="s" access="read"/>
          <property name="ItemIsMenu" type="b" access="read"/>
          <property name="Menu" type="o" access="read"/>
        </interface>""",
}


def variant(signature, value):
    return GLib.Variant(signature, value)


class Fixture:
    def __init__(self):
        self.playback = "Playing"
        self.position = 0
        self.track = 1
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        for path, xml in OBJECTS.items():
            interfaces = Gio.DBusNodeInfo.new_for_xml(f"<node>{xml}</node>").interfaces
            for interface in interfaces:
                self.bus.register_object(path, interface, self.call, self.property, None)
        for name in (PLAYER + ".IITest", FIXTURE):
            self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                               "RequestName", variant("(su)", (name, 4)), None, Gio.DBusCallFlags.NONE, 2000, None)
        Gio.bus_watch_name_on_connection(self.bus, "org.kde.StatusNotifierWatcher", Gio.BusNameWatcherFlags.NONE,
                                         self.register_tray, None)

    def register_tray(self, bus, name, _owner):
        bus.call(name, "/StatusNotifierWatcher", name, "RegisterStatusNotifierItem", variant("(s)", (FIXTURE,)),
                 None, Gio.DBusCallFlags.NONE, 2000, None, None)

    def property(self, _bus, _sender, _path, interface, name):
        if interface == PLAYER + ".Player":
            values = {
                "PlaybackStatus": ("s", self.playback), "Position": ("x", self.position),
                "Metadata": ("a{sv}", {"xesam:title": variant("s", f"Fixture Track {self.track}"),
                                       "xesam:artist": variant("as", ["Fixture Artist"]),
                                       "xesam:album": variant("s", "Fixture Album"),
                                       "mpris:length": variant("x", 180_000_000),
                                       "mpris:trackid": variant("o", f"/track/{self.track}")}),
                "Rate": ("d", 1.0), "Volume": ("d", 0.5), "MinimumRate": ("d", 1.0), "MaximumRate": ("d", 1.0),
            }
            return variant(*values.get(name, ("b", True)))
        if interface == PLAYER:
            values = {"Identity": ("s", "II Test Player"), "DesktopEntry": ("s", "ii-test-fixture"),
                      "SupportedUriSchemes": ("as", []), "SupportedMimeTypes": ("as", [])}
            return variant(*values.get(name, ("b", False)))
        return variant(*{"Category": ("s", "ApplicationStatus"), "Id": ("s", "ii-test-tray"),
                         "Title": ("s", "II Test Tray"), "Status": ("s", "Active"),
                         "IconName": ("s", "utilities-terminal"), "ItemIsMenu": ("b", False),
                         "Menu": ("o", "/NO_DBUSMENU")}[name])

    def call(self, bus, sender, path, interface, method, params, invocation):
        print(f"{interface} {method}", flush=True)
        if interface == PLAYER + ".Player":
            if method == "PlayPause":
                self.playback = "Paused" if self.playback == "Playing" else "Playing"
            elif method in ("Play", "Pause", "Stop"):
                self.playback = {"Play": "Playing", "Pause": "Paused", "Stop": "Stopped"}[method]
            elif method in ("Next", "Previous"):
                self.track = max(1, self.track + (1 if method == "Next" else -1))
            elif method in ("SetPosition", "Seek"):
                self.position = max(0, params.unpack()[-1] + (self.position if method == "Seek" else 0))
                bus.emit_signal(None, path, interface, "Seeked", variant("(x)", (self.position,)))
            changed = {key: self.property(bus, sender, path, interface, key)
                       for key in ("PlaybackStatus", "Metadata", "Position")}
            bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                            variant("(sa{sv}as)", (interface, changed, [])))
        invocation.return_value(None)


if __name__ == "__main__":
    fixture = Fixture()
    print("ready", flush=True)
    sys.exit(GLib.MainLoop().run())
