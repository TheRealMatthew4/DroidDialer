"""Takes pictures of the app with made-up data. Runs inside a hidden compositor, see tests/screens.sh."""
import json, os, socket, subprocess, sys, threading, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here, os.path.dirname(here)]
from gi.repository import Gio, GLib
from fake_phone import ACTIVE, RINGING_OUT, TERMINATED, Phone
from droiddialer import APP_ID, socket_path, store
out = sys.argv[1]
now = time.time()
names = [("Ann Example", "+15555550101"), ("Ben Sample", "+15555550102"), ("Cara Test", "+15555550103"), ("Dan Demo", "+15555550104")]
store.save("contacts.json", [{"id": i + 1, "name": n, "number": t} for i, (n, t) in enumerate(names)])
store.save("stars.json", [1, 2, 4])
store.save("calls.json", [{"number": n, "way": w, "time": int(now - ago), "length": l, "new": new} for n, w, ago, l, new in (
    ("+15555550104", "in", 200000, 65, False), ("+15555550102", "out", 90000, 312, False), ("5555550177", "missed", 7300, 0, False),
    ("+15555550101", "out", 3500, 1290, False), ("+15555550103", "missed", 600, 0, True))])
loop = GLib.MainLoop(); threading.Thread(target=loop.run, daemon=True).start()
def bus(kind):
    return Gio.DBusConnection.new_for_address_sync(Gio.dbus_address_get_for_bus_sync(kind, None),
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
phone = Phone(bus(Gio.BusType.SYSTEM), bus(Gio.BusType.SESSION)); time.sleep(.3)
app = ["droiddialer"]
svc = subprocess.Popen(app + ["--service"]); time.sleep(1.5)
ui = subprocess.Popen(app); time.sleep(3)
s = socket.socket(socket.AF_UNIX); s.connect(socket_path())
def send(**m): s.sendall((json.dumps(m) + "\n").encode())
def shot(name, wait=.8):
    time.sleep(wait); subprocess.run(["grim", "-s", "1", "%s/%s.png" % (out, name)], check=True)
def tab(t): subprocess.run(["gapplication", "action", APP_ID, "tab", "'%s'" % t], check=True)
shot("favorites"); tab("recents"); shot("recents"); tab("contacts"); shot("contacts")
subprocess.run(app + ["tel:+1-555-555-0177"]); shot("keypad")
p = phone.ring("+15555550101"); shot("incoming", 1.2)
send(cmd="answer"); shot("call", 1.5); send(cmd="output", to="speaker"); shot("speaker", 1.8)
phone.ear(True); shot("ear-speaker"); send(cmd="output", to="earpiece"); shot("ear", 1.8); phone.ear(False)
phone.ring("+15555550102"); shot("waiting", 1.0); send(cmd="answer"); shot("two-calls", 1.0)
send(cmd="hangup"); time.sleep(.5); send(cmd="hangup"); shot("ended", .8)
phone.refuse, phone.why = "Start", "X" * 55
send(cmd="dial", number="5555550177"); shot("refused", 1.0); tab("recents"); shot("after", 3.5)      # still as wide as the screen?
print("app running:", ui.poll() is None, "service running:", svc.poll() is None, flush=True)
ui.terminate(); svc.terminate(); ui.wait(); svc.wait()
os._exit(0)
