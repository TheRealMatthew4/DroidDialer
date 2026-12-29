"""Asking the desktop for what the Flatpak sandbox does not allow by itself."""
import sys
from gi.repository import Gio, GLib

BUS, PATH = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"

def portal(name, method, args):
    try:
        return Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(BUS, PATH, "org.freedesktop.portal." + name, method, args,
                                                                     None, 0, 3000, None).unpack()
    except GLib.Error as e:
        print("portal:", name, e.message, file=sys.stderr, flush=True)

def stay_in_background():
    """Be there for calls while the app is closed, and again after a restart."""
    portal("Background", "RequestBackground", GLib.Variant("(sa{sv})", ("", {
        "reason": GLib.Variant("s", "Ring for incoming phone calls"), "autostart": GLib.Variant("b", True),
        "commandline": GLib.Variant("as", ["droiddialer", "--service"])})))

def can_open(scheme):
    r = portal("OpenURI", "SchemeSupported", GLib.Variant("(sa{sv})", (scheme, {})))
    return bool(r and r[0])

def block_sleep(why):
    """Returns what allow_sleep() needs, or None if the desktop does not offer this."""
    r = portal("Inhibit", "Inhibit", GLib.Variant("(sua{sv})", ("", 4, {"reason": GLib.Variant("s", why)})))
    return r[0] if r else None

def allow_sleep(handle):
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(BUS, handle, "org.freedesktop.portal.Request", "Close", None, None,
                                                              0, 3000, None)
    except GLib.Error:                                  # gone already, when the desktop could not do it
        pass
