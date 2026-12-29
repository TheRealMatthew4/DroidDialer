"""Runs the installed Flatpak against the stand-in phone, see tests/flatpak.sh."""
import glob, json, os, socket, subprocess, sys, threading, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here, os.path.dirname(here)]
from gi.repository import Gio, GLib
from fake_phone import ACTIVE, Phone
from droiddialer import APP_ID
loop = GLib.MainLoop(); threading.Thread(target=loop.run, daemon=True).start()
def bus(kind):
    return Gio.DBusConnection.new_for_address_sync(Gio.dbus_address_get_for_bus_sync(kind, None),
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
session = bus(Gio.BusType.SESSION); phone = Phone(bus(Gio.BusType.SYSTEM), session); time.sleep(.3)
bad = []
def check(what, ok):
    print("ok  " if ok else "FAIL", what, flush=True); ok or bad.append(what)
def until(f, sec=8):
    end = time.time() + sec
    while time.time() < end:
        if f(): return True
        time.sleep(.1)
    return False
def window():
    return session.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "NameHasOwner", GLib.Variant("(s)", (APP_ID,)),
                             None, 0, 2000, None).unpack()[0]
def child(instance):
    """The program inside a sandbox."""
    with open(os.path.join(os.environ["XDG_RUNTIME_DIR"], ".flatpak", instance, "bwrapinfo.json")) as f:
        return json.load(f)["child-pid"]
state = {}
def read():
    try: data = s.recv(65536)
    except OSError: return
    for l in data.split(b"\n"):
        try: d = json.loads(l)
        except ValueError: continue
        if "radio" in d: state.update(d)
def want(**kw): return until(lambda: read() or all(state.get(k) == v for k, v in kw.items()))
run = ["flatpak", "run", "--user", APP_ID]
ui = subprocess.Popen(run)
check("the window opens", until(window, 20))
path = os.path.join(os.environ["XDG_RUNTIME_DIR"], "app", APP_ID, "droiddialer.sock")
check("the app starts the service in a sandbox of its own", until(lambda: os.path.exists(path), 15))
s = socket.socket(socket.AF_UNIX); s.settimeout(.2)
def connected():
    try: s.connect(path); return True
    except OSError: return False
until(connected); send = lambda **m: s.sendall((json.dumps(m) + "\n").encode())
check("ModemManager can be reached", want(radio="on"))
auto = os.path.expanduser("~/.config/autostart/%s.desktop" % APP_ID)
check("starts with the desktop", until(lambda: os.path.exists(auto) and "--service" in open(auto).read(), 5))
def instances():
    r = subprocess.run(["flatpak", "ps", "--columns=instance"], capture_output=True, text=True)
    return r.stdout.split()
first = instances(); mine = [i for i in first if "--service" not in open("/proc/%s/cmdline" % child(i)).read()]
subprocess.run(["flatpak", "kill", *mine[:1]])           # the app alone: does the service live on?
check("the window closes", until(lambda: not window(), 8))
check("the service goes on without it", until(lambda: len(instances()) == len(first) - 1, 5)); send(cmd="pref", name="keypad_tones", value=True)
p = phone.ring("+15555550101")
check("a call comes in while the app is closed", want(call="ringing"))
check("feedbackd rings", until(lambda: any("phone-incoming-call" in str(l) for l in phone.log)))
check("the app opens by itself", until(window, 20))
send(cmd="answer"); check("answered", want(call="active") and phone.st(p) == ACTIVE)
send(cmd="dtmf", key="5"); send(cmd="hangup"); check("hung up", want(call="idle"))
send(cmd="dial", number="5555550177"); check("calling out", until(lambda: read() or state["call"] in ("dialing", "active")))
send(cmd="hangup"); check("hung up again", want(call="idle"))
data = os.path.expanduser("~/.var/app/%s/data/droiddialer/calls.json" % APP_ID)
kept = lambda: [c["way"] for c in json.load(open(data))] if os.path.exists(data) else None
check("the call list is kept", until(lambda: kept() and kept()[0] == "in", 4)); print("call list:", kept())
print("log of the stand-ins:", [str(l)[:60] for l in phone.log][:14])
subprocess.run(["flatpak", "kill", APP_ID]); print("all fine" if not bad else "FAILED: %s" % bad, flush=True)
os._exit(bool(bad))
