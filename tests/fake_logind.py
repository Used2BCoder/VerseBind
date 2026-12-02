import os, sys, dbus, dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
DBusGMainLoop(set_as_default=True)
bus = dbus.SystemBus()
M = "org.freedesktop.login1.Manager"
class L(dbus.service.Object):
    @dbus.service.method(M, in_signature="ssss", out_signature="h")
    def Inhibit(self, what, who, why, mode):
        r, w = os.pipe()
        open(sys.argv[1], "a").write("inhibit %s %s %s\n" % (what, mode, who))
        return dbus.types.UnixFd(r)
    @dbus.service.signal(M, signature="b")
    def PrepareForSleep(self, start): pass
    @dbus.service.method("test.Sleep", in_signature="b", out_signature="")
    def Emit(self, start): self.PrepareForSleep(start)
n = dbus.service.BusName("org.freedesktop.login1", bus); L(bus, "/org/freedesktop/login1")
open(sys.argv[1], "a").write("ready\n")
GLib.MainLoop().run()
