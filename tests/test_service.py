"""Runs the real service against a stand-in phone, on private buses. Start it with tests/run.sh."""
import json, os, re, socket, subprocess, sys, tempfile, threading, time, unittest
here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.dirname(here)]
import gi
from gi.repository import Gio, GLib
from fake_phone import ACTIVE, DIALING, HELD, RINGING_OUT, TERMINATED, Phone
from droiddialer import numbers, sound, store

loop = GLib.MainLoop()
threading.Thread(target=loop.run, daemon=True).start()

def on_loop(f, *a):
    """Run it where the stand-ins live."""
    done, out = threading.Event(), []
    GLib.idle_add(lambda: (out.append(f(*a)), done.set()) and False)
    assert done.wait(5)
    return out[0]

def connect(kind):
    return Gio.DBusConnection.new_for_address_sync(Gio.dbus_address_get_for_bus_sync(kind, None),
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)

class Calls(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.sound = self.dir + "/sound.json"
        self.system, self.session = connect(Gio.BusType.SYSTEM), connect(Gio.BusType.SESSION)
        self.phone = on_loop(lambda: Phone(self.system, self.session, getattr(self, "first", 8)))
        self.env = dict(os.environ, XDG_RUNTIME_DIR=self.dir, XDG_DATA_HOME=self.dir + "/data", FAKE_SOUND=self.sound,
                        PATH=self.dir + "/bin:" + os.environ["PATH"], PYTHONPATH=os.path.dirname(here), LC_ALL="en_US.UTF-8")
        os.mkdir(self.dir + "/bin")
        os.symlink(here + "/pactl", self.dir + "/bin/pactl")
        self.start()

    def start(self):
        self.out = open(self.dir + "/log", "a+")
        self.proc = subprocess.Popen([sys.executable, "-c", "import droiddialer.service as s; s.Service.open_app = "
                                      "lambda self: print('APP', flush=True); s.main()"], env=self.env, stdout=self.out,
                                     stderr=subprocess.STDOUT)
        self.sock = socket.socket(socket.AF_UNIX)
        for _ in range(100):
            try:
                self.sock.connect(self.dir + "/droiddialer.sock")
                break
            except OSError:
                time.sleep(.05)
        self.buf, self.state, self.calls, self.contacts, self.extra = b"", {}, [], [], {}

    def tearDown(self):
        self.stop()
        self.system.close_sync(None); self.session.close_sync(None)
        text = open(self.dir + "/log").read()
        self.assertNotIn("Traceback", text)
        self.assertNotIn("request:", text)

    def stop(self):
        self.proc.terminate(); self.proc.wait(5)
        self.sock.close(); self.out.close()

    def send(self, **m):
        self.sock.sendall((json.dumps(m) + "\n").encode())

    def read(self, wait=.05):
        self.sock.settimeout(wait)
        try:
            data = self.sock.recv(65536)
        except OSError:
            return
        *lines, self.buf = (self.buf + data).split(b"\n")
        for d in map(json.loads, lines):
            if "calls" in d: self.calls = d["calls"]
            elif "contacts" in d: self.contacts = d["contacts"]
            elif "radio" in d: self.state = d
            else: self.extra.update(d)

    def until(self, test, wait=5):
        end = time.time() + wait
        while time.time() < end:
            self.read()
            if test():
                return
        self.fail("still %s\ncalls %s\nasked %s\n%s" % (self.state, self.calls, self.phone.log, open(self.dir + "/log").read()))

    def want(self, **kw):
        self.until(lambda: all(self.state.get(k) == v for k, v in kw.items()))

    def asked(self, name):
        return [x for x in self.phone.log if x[0] == name]

    def snd(self):
        return json.load(open(self.sound))

    def do(self, name, *a):
        return on_loop(getattr(self.phone, name), *a)

    def call_out(self, number="5555550123"):
        self.want(radio="on")
        self.send(cmd="dial", number=number)
        self.want(call="dialing", number=number)
        self.until(lambda: self.asked("Start"))
        path = list(self.phone.calls)[-1]
        self.do("go", path, RINGING_OUT); self.do("go", path, ACTIVE)
        self.want(call="active", number=number)
        return path

    def test_out(self):
        p = self.call_out("+1 (555) 555-0123".replace(" ", "").replace("(", "").replace(")", "").replace("-", ""))
        self.assertGreater(self.state["since"], 0)
        self.send(cmd="dtmf", key="5"); self.until(lambda: self.asked("SendDtmf") == [("SendDtmf", "5")])
        self.send(cmd="hangup"); self.want(call="idle")
        self.until(lambda: self.calls and self.calls[-1]["way"] == "out")
        self.until(lambda: self.asked("DeleteCall") == [("DeleteCall", p)])
        self.assertEqual(self.asked("TriggerFeedback"), [])

    def test_in(self):
        p = self.do("ring", "5555550123"); self.want(call="ringing", number="5555550123")
        self.until(lambda: self.asked("TriggerFeedback") and self.asked("Notify"))
        self.assertEqual(self.asked("TriggerFeedback")[0][2:], ("phone-incoming-call", {}, 0))
        self.send(cmd="answer"); self.want(call="active")
        self.until(lambda: self.asked("EndFeedback") and self.asked("CloseNotification"))
        self.do("go", p, TERMINATED); self.want(call="idle")
        self.until(lambda: [c["way"] for c in self.calls] == ["in"])
        self.assertIn("APP", open(self.dir + "/log").read())

    def test_missed(self):
        p = self.do("ring", ""); self.want(call="ringing", number="Unknown")
        self.do("named", p, "5555550199"); self.want(number="5555550199")       # caller ID can come late
        self.do("go", p, TERMINATED); self.want(call="idle", missed=1)
        self.until(lambda: [n for n in self.asked("Notify") if n[4] == "Missed call"])
        self.until(lambda: self.asked("EndFeedback"))
        self.send(cmd="seen_calls"); self.want(missed=0)

    def test_notice_buttons(self):
        self.want(radio="on")
        self.do("ring", "5555550123"); self.want(call="ringing")
        self.until(lambda: self.asked("Notify"))
        self.until(lambda: self.asked("TriggerFeedback"))
        time.sleep(.2)
        ident = max(int(x) for x in range(1, self.phone.n + 1))
        for i in range(1, ident + 1):
            self.do("press", i, "answer")
        self.want(call="active")

    def test_waiting_hold_swap_merge(self):
        a = self.call_out("5555550101")
        b = self.do("ring", "5555550102"); self.want(waiting="5555550102", call="active")
        self.assertEqual(self.asked("TriggerFeedback"), [])
        self.send(cmd="answer"); self.want(number="5555550102", held="5555550101", waiting="")
        self.send(cmd="swap"); self.want(number="5555550101", held="5555550102")
        self.send(cmd="merge"); self.want(conference=True, held="")
        self.send(cmd="hangup"); self.want(call="idle")
        self.until(lambda: len(self.calls) == 2)

    def test_end_and_answer(self):
        self.call_out("5555550101"); self.do("ring", "5555550102"); self.want(waiting="5555550102")
        self.send(cmd="answer_end"); self.want(number="5555550102", held="", waiting="", call="active")

    def test_reject_waiting(self):
        self.call_out("5555550101"); self.do("ring", "5555550102"); self.want(waiting="5555550102")
        self.send(cmd="reject"); self.want(waiting="", number="5555550101", call="active")
        self.until(lambda: [c["way"] for c in self.calls] == ["missed"])

    def test_hold_and_second_call(self):
        a = self.call_out("5555550101")
        self.send(cmd="hold"); self.want(call="active", onhold=True)
        self.send(cmd="hold"); self.want(call="active", onhold=False)
        self.send(cmd="dial", number="5555550103"); self.want(call="dialing", number="5555550103", held="5555550101")
        self.until(lambda: len(self.asked("Start")) == 2)
        self.do("go", list(self.phone.calls)[-1], ACTIVE); self.want(call="active")
        self.send(cmd="hangup"); self.want(number="5555550101", held="", call="active")

    def test_output(self):
        self.call_out(); self.want(output="earpiece", outputs=["earpiece", "speaker"])
        self.send(cmd="output", to="speaker"); self.want(output="speaker")
        self.assertEqual(self.snd()["port"], "[Out] Speaker")
        self.send(cmd="output", to="earpiece"); self.want(output="earpiece")
        d = self.snd(); d.update(jack=True, port="[Out] Headphones"); json.dump(d, open(self.sound, "w"))
        self.want(output="headphones", outputs=["earpiece", "speaker", "headphones"])
        self.send(cmd="mute", on=True); self.want(muted=True); self.assertTrue(self.snd()["mute"])
        self.send(cmd="hangup"); self.want(call="idle", muted=False)
        self.until(lambda: not self.snd()["mute"])

    def test_refused(self):
        self.want(radio="on")
        self.phone.refuse = "Start"
        self.send(cmd="dial", number="5555550123")
        self.want(call="dialing"); self.until(lambda: self.state["call"] == "idle")
        self.assertEqual(self.state["note"], "Could not call: refused by the network")     # together, so the app can show it
        self.until(lambda: self.asked("DeleteCall"))
        self.phone.why = "Couldn't start the call: Unhandled response '+EDMFAPP: 3,21023,\"\",1,0\r\n\r\n+CREG: 6,\"8502\"'"
        self.send(cmd="dial", number="5555550124"); self.want(call="idle", note="Could not call")    # not the modem's words
        self.phone.refuse = ""
        self.phone.log.clear(); self.call_out()
        self.assertEqual(self.state["note"], "")

    def test_blocked(self):
        self.want(radio="on")
        self.send(cmd="block", number="+1 555 555 0166", on=True); self.until(lambda: self.extra.get("blocked"))
        self.do("ring", "5555550166")
        self.until(lambda: [c["way"] for c in self.calls] == ["blocked"])
        self.assertEqual((self.asked("TriggerFeedback"), self.asked("Notify")), ([], []))
        self.call_out("911"); self.send(cmd="hangup"); self.want(call="idle")
        self.do("ring", "5555550166"); self.want(call="ringing")                 # may be ringing back after an emergency

    def test_text_reply(self):
        self.do("ring", "5555550123"); self.want(call="ringing")
        self.send(cmd="reject_text", text="Later"); self.want(call="idle")
        self.until(lambda: self.asked("Send"))
        self.assertEqual(self.asked("Create")[0][1], {"number": "5555550123", "text": "Later"})

    def test_modem_goes(self):
        self.call_out()
        self.do("unplug"); self.want(call="idle", radio="none")
        self.do("unplug", True); self.want(radio="on")

    def test_restart_in_call(self):
        self.call_out("5555550123")
        self.stop(); self.start()
        self.want(call="active", number="5555550123")

    def test_radio(self):
        self.want(radio="on")
        for s, name in ((3, "off"), (7, "starting"), (2, "locked")):
            self.do("modem_state", s); self.want(radio=name)
        self.do("modem_state", 3); self.want(radio="off")
        self.send(cmd="on"); self.want(radio="on")

    def test_contacts(self):
        card = ("BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Ann Example\r\nitem1.TEL;TYPE=CELL:+44 20 7946 0123\r\nTEL:555-0100\r\n"
                "END:VCARD\r\nBEGIN:VCARD\r\nVERSION:2.1\r\nN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:M=C3=BCller;J=C3=B6rg\r\n"
                "TEL;CELL:030123456789\r\nEND:VCARD\r\n")
        open(self.dir + "/a.vcf", "w", newline="").write(card)
        self.want(radio="on")
        for want in (3, 0):                                                     # twice adds nothing
            self.extra.clear(); self.send(cmd="import", path=self.dir + "/a.vcf")
            self.until(lambda: self.extra.get("imported") == want)
        self.assertEqual([c["name"] for c in self.contacts], ["Ann Example", "Ann Example", "Jörg Müller"])
        self.send(cmd="contact_star", id=1, on=True); self.until(lambda: self.contacts[0]["favorite"])
        self.do("ring", "02079460123"); self.want(call="ringing")
        self.until(lambda: [n for n in self.asked("Notify") if n[4] == "Ann Example"])
        self.send(cmd="contact_delete", id=3); self.until(lambda: len(self.contacts) == 2)
        self.assertEqual(os.stat(self.dir + "/data/droiddialer/contacts.json").st_mode & 0o77, 0)

    def test_nonsense(self):
        self.want(radio="on")
        for m in ({"cmd": "dtmf", "key": "5"}, {"cmd": "output", "to": "moon"}, {"cmd": "pref", "name": "responses", "value": 3},
                  {"cmd": "dial", "number": ""}, {"cmd": "dial", "number": "abc"}, {"cmd": "answer"}, {"cmd": "hangup"}, {"cmd": "merge"}):
            self.send(**m)
        self.call_out()

class Plain(unittest.TestCase):
    def test_numbers(self):
        os.environ["LC_ALL"] = "en_US.UTF-8"
        self.assertEqual(numbers.pretty("+15555550123"), "(555) 555-0123")
        self.assertTrue(numbers.same("+15555550123", "5555550123"))
        self.assertFalse(numbers.same("911", "5555550911"))
        self.assertEqual(numbers.clean("+44 (0)20-7946 0123"), "+4402079460123")
        os.environ["LC_ALL"] = "de_DE.UTF-8"
        self.assertEqual(numbers.pretty("+15555550123"), "+1 555-555-0123")
        self.assertEqual(numbers.pretty("030123456789"), "030123456789")
        self.assertEqual(numbers.key("15151234567"), "15151234567")

    def test_ports(self):
        self.assertEqual(sound.port_kind({"type": "Unknown", "name": "[Out] Handset"}), "earpiece")
        self.assertIsNone(sound.port_kind({"type": "HDMI", "name": "hdmi-output-0"}))

if __name__ == "__main__":
    unittest.main(verbosity=1)
