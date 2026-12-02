"""Fake KWin, notifications, screen saver and power management (separate process)."""
import json, sys
import dbus, dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

NOTES = sys.argv[1]
DBusGMainLoop(set_as_default=True)
bus = dbus.SessionBus()
state = {"load": 1000, "focus": {"resourceClass": "org.kde.konsole", "pid": 5, "id": "k"}, "loaded": False}


def note(s):
    with open(NOTES, "a") as f:
        f.write(s + "\n")


def send(kind, w):
    o = bus.get_object("org.versebind.Engine", "/Engine", introspect=False)
    o.Report(json.dumps({"load": state["load"], "seq": 1, "kind": kind, "w": w}),
             dbus_interface="org.versebind.Engine", reply_handler=lambda: None, error_handler=lambda e: None)


class Scripting(dbus.service.Object):
    @dbus.service.method("org.kde.kwin.Scripting", in_signature="ss", out_signature="i")
    def loadScript(self, path, name):
        state["loaded"] = True
        note("loadScript " + name)
        return 7

    @dbus.service.method("org.kde.kwin.Scripting", in_signature="s", out_signature="b")
    def unloadScript(self, name):
        was = state["loaded"]
        state["loaded"] = False
        note("unloadScript " + name)
        return was

    @dbus.service.method("org.kde.kwin.Scripting", in_signature="", out_signature="")
    def start(self):
        pass


class Script(dbus.service.Object):
    @dbus.service.method("org.kde.kwin.Script", in_signature="", out_signature="")
    def run(self):
        state["load"] += 1
        GLib.timeout_add(50, lambda: (send("startup-plasma6", state["focus"]), False)[1])


class Control(dbus.service.Object):
    @dbus.service.method("test.Control", in_signature="ss", out_signature="")
    def Focus(self, kind, wjson):
        w = json.loads(wjson)
        state["focus"] = w
        if state["loaded"]:
            send(kind, w)

    @dbus.service.method("test.Control", in_signature="", out_signature="")
    def RestartKWin(self):
        names.pop("kwin").get_bus().release_name("org.kde.KWin")
        state["loaded"] = False

        def back():
            names["kwin"] = dbus.service.BusName("org.kde.KWin", bus)
            return False
        GLib.timeout_add(1500, back)


class Notif(dbus.service.Object):
    @dbus.service.method("org.freedesktop.Notifications", in_signature="susssasa{sv}i", out_signature="u")
    def Notify(self, app, rid, icon, title, body, actions, hints, timeout):
        note("notify " + str(title))
        note("urgency %s %d" % (title, int(hints.get("urgency", 1))))
        return 1


class SS(dbus.service.Object):
    @dbus.service.method("org.freedesktop.ScreenSaver", in_signature="ss", out_signature="u")
    def Inhibit(self, a, r):
        note("ss-inhibit")
        return 42

    @dbus.service.method("org.freedesktop.ScreenSaver", in_signature="u", out_signature="")
    def UnInhibit(self, c):
        note("ss-uninhibit")


class PM(dbus.service.Object):
    @dbus.service.method("org.freedesktop.PowerManagement.Inhibit", in_signature="ss", out_signature="u")
    def Inhibit(self, a, r):
        note("pm-inhibit")
        return 43

    @dbus.service.method("org.freedesktop.PowerManagement.Inhibit", in_signature="u", out_signature="")
    def UnInhibit(self, c):
        note("pm-uninhibit")


names = {"kwin": dbus.service.BusName("org.kde.KWin", bus)}
for n in ("org.freedesktop.Notifications", "org.freedesktop.ScreenSaver", "org.freedesktop.PowerManagement", "test.Fakes"):
    names[n] = dbus.service.BusName(n, bus)
Scripting(bus, "/Scripting")
Script(bus, "/Scripting/Script7")
Control(bus, "/Control")
Notif(bus, "/org/freedesktop/Notifications")
SS(bus, "/ScreenSaver")
PM(bus, "/org/freedesktop/PowerManagement/Inhibit")
note("fakes ready")
GLib.MainLoop().run()
