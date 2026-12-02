
import dbus, dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
DBusGMainLoop(set_as_default=True); bus = dbus.SessionBus()
I = "org.kde.ActivityManager.Activities"
cur = ["gaming-id"]
class A(dbus.service.Object):
    @dbus.service.method(I, out_signature="s")
    def CurrentActivity(self): return cur[0]
    @dbus.service.method(I, out_signature="as")
    def ListActivities(self): return ["main-id", "gaming-id"]
    @dbus.service.method(I, in_signature="s", out_signature="s")
    def ActivityName(self, a): return {"main-id": "Main", "gaming-id": "Gaming"}[a]
    @dbus.service.method(I, in_signature="s", out_signature="b")
    def SetCurrentActivity(self, a):
        cur[0] = a; open("/tmp/act.out", "a").write("set " + a + "\n"); return True
n = dbus.service.BusName("org.kde.ActivityManager", bus); A(bus, "/ActivityManager/Activities")
GLib.MainLoop().run()
