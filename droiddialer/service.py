"""The part that is always running: follows ModemManager's calls, rings, keeps the history, and serves the app.

The app and this service talk through a private socket, one JSON object per line. Commands ({"cmd": ...}):
dial {number}, answer, hangup, reject (a waiting call), answer_end, hold, swap, merge, dtmf {key}, mute {on},
output {to}, reject_text {text}, on, seen_calls, delete_calls {times | all}, contact_save {id, name, number},
contact_delete {id}, contact_star {id, on}, import {path}, block {number, on}, pref {name, value}."""
import fcntl, json, os, re, signal, socket, sys, time
import gi
from gi.repository import Gio, GLib
from . import APP_ID, FLATPAK, NAME, addressbook, data_dir, launch, numbers, portal, socket_path, sound, store

MM, MM_PATH = "org.freedesktop.ModemManager1", "/org/freedesktop/ModemManager1"
VOICE, CALL, MODEM = MM + ".Modem.Voice", MM + ".Call", MM + ".Modem"
UNKNOWN, DIALING, RINGING_OUT, RINGING_IN, ACTIVE, HELD, WAITING, TERMINATED = range(8)
INCOMING = 1
LOCKED, DISABLED, REGISTERED = 2, 3, 8

def log(*a):
    print(*a, flush=True)

def plain(e):
    """The readable part of a D-Bus error, on one line."""
    return " ".join(re.sub(r"^GDBus\.Error:[\w.]+:\s*", "", e.message).split())

def short(what, why):
    """For the screen: the reason too if it is brief. What a modem says word for word is left to the log."""
    why = re.sub(r"^(Failed|Unknown error|Couldn't \w+ the call):\s*", "", why)
    return "%s: %s" % (what, why) if len(why) <= 60 and "+" not in why else what

class Call:
    def __init__(self, path, proxy):
        self.path, self.proxy = path, proxy
        self.start, self.answered, self.blocked, self.done = time.time(), 0, False, False
        self.state = self.get("State", UNKNOWN)

    def get(self, name, default):
        v = self.proxy.get_cached_property(name)
        return default if v is None else v.unpack()

    @property
    def number(self):
        return self.get("Number", "")

    @property
    def incoming(self):
        return self.get("Direction", 0) == INCOMING

class Service:
    def __init__(self, system=None, session=None):
        self.system = system or Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self.session = session or Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.settings, self.history, self.contacts = store.Settings(), store.History(), store.Contacts()
        self.clients, self.calls = {}, {}
        self.path = None                                # the modem in use
        self.dialling = None                            # a number on its way to becoming a call
        self.ringer, self.audio, self.muted, self.output = sound.Ringer(self.session), None, False, "earpiece"
        self.notice, self.awake, self.refreshing = 0, None, 0
        self.state = {"radio": "none", "call": "idle", "number": "", "since": 0, "muted": False, "note": "",
                      "output": "earpiece", "outputs": ["earpiece", "speaker"], "waiting": "", "held": "",
                      "onhold": False, "conference": False, "missed": 0}
        self.session.signal_subscribe("org.freedesktop.Notifications", "org.freedesktop.Notifications", "ActionInvoked",
                                      "/org/freedesktop/Notifications", None, 0, self.pressed)
        self.manager = Gio.DBusObjectManagerClient.new_sync(self.system, Gio.DBusObjectManagerClientFlags.NONE, MM, MM_PATH,
                                                            None, None, None)
        self.manager.connect("notify::name-owner", lambda *_: self.look())
        for name in ("object-added", "object-removed", "interface-added", "interface-removed"):
            self.manager.connect(name, lambda *_: self.look())
        self.manager.connect("interface-proxy-properties-changed", lambda *_: self.look())
        self.manager.connect("interface-proxy-signal", self.voice_signal)
        self.look()
        self.read_desktop()

    # ---- the modem
    def iface(self, name):
        return self.manager.get_interface(self.path, name) if self.path else None

    def look(self):
        """Choose the modem that can make calls; one with a network comes first."""
        def state(o):
            v = o.get_interface(MODEM) and o.get_interface(MODEM).get_cached_property("State")
            return v.unpack() if v else 0
        modems = [o for o in self.manager.get_objects() if o.get_interface(MODEM)] if self.manager.get_name_owner() else []
        usable = [o for o in modems if o.get_interface(VOICE)]
        mine = next((o for o in usable if o.get_object_path() == self.path), None)
        if not mine or (not self.calls and state(mine) < REGISTERED):
            mine = max(usable, key=state, default=mine)
        path = mine.get_object_path() if mine else None
        if path != self.path:
            log("modem:", path or "none")
            for c in list(self.calls.values()):
                self.forget(c)
            self.path = path
            if path:
                self.voice("ListCalls", None, lambda r: [self.add(p) for p in r[0]], reply="(ao)")
        if mine:
            s = state(mine)
            radio = "on" if s >= REGISTERED else "off" if s == DISABLED else "locked" if s == LOCKED else "starting"
        else:
            radio = "locked" if any(state(o) == LOCKED for o in modems) else "none"
        self.push(radio=radio)

    def ask(self, path, iface, method, args, done, failed, reply=None):
        def finished(bus, result):
            try:
                r = bus.call_finish(result)
            except GLib.Error as e:
                log(method + ":", plain(e))
                if failed:
                    failed(plain(e))
                return
            if done:
                done(r.unpack())
        self.system.call(MM, path, iface, method, args, GLib.VariantType(reply) if reply else None, 0, 60000, None, finished)

    def voice(self, method, args=None, done=None, failed=None, reply=None):
        if self.path:
            self.ask(self.path, VOICE, method, args, done, failed or self.trouble, reply)

    def on_call(self, call, method, args=None, done=None, failed=None):
        self.ask(call.path, CALL, method, args, done, failed or self.trouble)

    def trouble(self, why):
        self.push(note=short("That did not work", why))

    def voice_signal(self, _manager, obj, iface, _sender, name, args):
        if obj.get_object_path() == self.path and iface.get_interface_name() == VOICE:
            if name == "CallAdded":
                self.add(args.unpack()[0])
            elif name == "CallDeleted" and args.unpack()[0] in self.calls:
                self.forget(self.calls[args.unpack()[0]])

    # ---- calls
    def add(self, path):
        if path in self.calls:
            return
        def ready(_src, result):
            try:
                proxy = Gio.DBusProxy.new_finish(result)
            except GLib.Error as e:
                return log("call:", plain(e))
            c = Call(path, proxy)
            if path in self.calls or c.state == TERMINATED or (c.state == UNKNOWN and not c.incoming and not self.dialling):
                return
            self.calls[path] = c
            def told(_p, _sender, name, args):
                if name == "StateChanged":
                    c.state = args.unpack()[1]
                    self.moved(c)
            proxy.connect("g-signal", told)
            proxy.connect("g-properties-changed", lambda *_: (setattr(c, "state", c.get("State", c.state)), self.moved(c)))
            self.moved(c)
        Gio.DBusProxy.new(self.system, Gio.DBusProxyFlags.NONE, None, MM, path, CALL, None, ready)

    def moved(self, c):
        """Something about this call has changed."""
        if c.done:
            return
        if c.state in (ACTIVE, HELD) and not c.answered:
            c.answered = time.time()
        if c.state == TERMINATED:
            return self.forget(c)
        if c.incoming and c.state in (RINGING_IN, WAITING) and not c.blocked and \
                self.settings.unwanted(c.number, bool(self.contacts.name(c.number))):
            c.blocked = True
            self.on_call(c, "Hangup")
        self.update()

    def forget(self, c):
        """This call is over."""
        if c.done:
            return
        c.done = True
        self.calls.pop(c.path, None)
        way = "blocked" if c.blocked else "out" if not c.incoming else "in" if c.answered else "missed"
        self.history.add(c.number, way, c.start, time.time() - c.answered if c.answered else 0)
        if way == "missed":
            who = self.contacts.name(c.number) or numbers.pretty(c.number) or "Unknown"
            self.notify("Missed call", who, "missed-call", "call.unanswered", [("default", "Open")])
        self.send_all({"calls": self.history.all})
        if self.path:                                   # ModemManager keeps ended calls until told
            self.ask(self.path, VOICE, "DeleteCall", GLib.Variant("(o)", (c.path,)), None, lambda why: None)
        self.update()

    def having(self, *states):
        return [c for c in self.calls.values() if c.state in states and not c.blocked]

    def update(self, **more):
        """Work out what the calls add up to, and bring the sound, the ringing and the app in line."""
        active, held = self.having(ACTIVE), self.having(HELD)
        going = self.having(DIALING, RINGING_OUT) + [c for c in self.having(UNKNOWN) if not c.incoming]
        coming = self.having(RINGING_IN, WAITING)
        main = (active or going or held or coming or [None])[0]
        call = "active" if active else "dialing" if going or self.dialling else "active" if held else \
            "ringing" if coming else "idle"
        number = self.dialling if self.dialling and not (active or going) else main.number if main else ""
        busy = call in ("active", "dialing")
        waiting = coming[0] if coming and busy else None
        behind = held[0] if held and (active or going or self.dialling) else None
        new = {"call": call, "number": number or ("Unknown" if call != "idle" else ""),
               "since": main.answered if main and main.answered else 0,
               "waiting": (waiting.number or "Unknown") if waiting else "",
               "held": (behind.number or "Unknown") if behind else "",
               "onhold": bool(held and not active and not going and not self.dialling),
               "conference": len(active) > 1}
        was = self.state["call"]
        if call != "idle" and was == "idle":
            new["note"] = ""
        if busy and not self.audio:
            self.audio, self.muted, self.output = sound.backend(self.session), False, "earpiece"
            self.audio.begin()
            new.update(self.places())
        elif not busy and self.audio:
            self.audio.end()
            self.audio, self.muted, self.output = None, False, "earpiece"
            new.update(output="earpiece", outputs=["earpiece", "speaker"])
        new["muted"] = self.muted
        new.update(more)
        if busy and not self.refreshing:
            self.refreshing = GLib.timeout_add(1500, self.follow)
        self.push(**new)
        if call == "ringing":
            if was != "ringing":
                self.incoming(main)
            elif self.notice and self.shown != main.number:   # the number can arrive after the first ring
                self.incoming(main, again=True)
        else:
            self.ringer.stop()
            self.close_notice()
        self.stay_awake(call != "idle")

    def incoming(self, c, again=False):
        self.shown = c.number
        who = self.contacts.name(c.number) or numbers.pretty(c.number) or "Unknown"
        self.notice = self.notify(who, "Incoming call", "call-start", "call.incoming",
                                  [("default", "Open"), ("decline", "Decline"), ("answer", "Answer")], urgent=True,
                                  replaces=self.notice)
        if not again:
            self.ringer.start(self.settings.prefs()["ringtone"])
            self.open_app()

    def open_app(self):
        try:
            launch()
        except OSError as e:
            log("app:", e)

    # ---- sound
    def places(self):
        """Where the call can be heard, and where it is."""
        found = self.audio.outputs()
        now = self.audio.current()
        if now:                                         # may change by itself, when headphones are plugged in
            self.output = now
        return {"outputs": found or [self.output], "output": self.output}

    def follow(self):
        if not self.audio:
            self.refreshing = 0
            return False
        self.push(**self.places())
        return True

    # ---- notices and sleep
    def notify(self, title, text, icon, category, actions=(), urgent=False, replaces=0):
        flat = [x for a in actions for x in a]
        hints = {"category": GLib.Variant("s", category), "desktop-entry": GLib.Variant("s", APP_ID),
                 "urgency": GLib.Variant("y", 2 if urgent else 1)}
        try:
            return self.session.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                "org.freedesktop.Notifications", "Notify", GLib.Variant("(susssasa{sv}i)", (NAME, replaces, icon, title,
                GLib.markup_escape_text(text), flat, hints, 0 if urgent else -1)), GLib.VariantType("(u)"), 0, 3000,
                None).unpack()[0]
        except GLib.Error as e:
            log("notice:", plain(e))
            return 0

    def close_notice(self):
        if self.notice:
            self.session.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                              "org.freedesktop.Notifications", "CloseNotification", GLib.Variant("(u)", (self.notice,)),
                              None, 0, 3000, None, None)
            self.notice = 0

    def pressed(self, _bus, _sender, _path, _iface, _name, args):
        ident, action = args.unpack()
        if ident == self.notice and action in ("answer", "decline"):
            self.command({"cmd": "answer" if action == "answer" else "hangup"})
        elif ident == self.notice and action == "default":
            self.open_app()

    def stay_awake(self, on):
        if on and self.awake is None:
            try:
                r, fds = self.system.call_with_unix_fd_list_sync("org.freedesktop.login1", "/org/freedesktop/login1",
                    "org.freedesktop.login1.Manager", "Inhibit", GLib.Variant("(ssss)", ("sleep", NAME, "Phone call", "block")),
                    GLib.VariantType("(h)"), 0, 3000, None, None)
                self.awake = fds.get(r.unpack()[0])
            except GLib.Error as e:
                if not FLATPAK:
                    log("sleep:", plain(e))
                # the sandbox has no way to logind unless the user opens it, but some desktops do this for apps
                self.awake = (FLATPAK and portal.block_sleep("Phone call")) or -1       # -1: do not ask again
        elif not on and self.awake is not None:
            if isinstance(self.awake, str):
                portal.allow_sleep(self.awake)
            elif self.awake >= 0:
                os.close(self.awake)
            self.awake = None

    # ---- the app
    def shared(self):
        return {"prefs": self.settings.prefs(), "blocked": self.settings.blocked(), "own": self.own()}

    def own(self):
        modem = self.iface(MODEM)
        v = modem and modem.get_cached_property("OwnNumbers")
        return (v.unpack() or [""])[0] if v else ""

    def push(self, **kw):
        new = dict(self.state, **kw)
        new["missed"] = sum(1 for c in self.history.all if c.get("new"))
        if new != self.state:
            self.state = new
            self.send_all(new)

    def send_all(self, obj):
        line = (json.dumps(obj) + "\n").encode()
        for c in list(self.clients):
            self.tell(c, line)

    def tell(self, c, line):
        try:
            c.sendall(line)
        except OSError:
            self.drop(c)

    def drop(self, c):
        if c in self.clients:
            GLib.source_remove(self.clients.pop(c)[0])
            c.close()

    def listen(self):
        path = socket_path()
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        self.lock = open(path + ".lock", "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False                                # already running
        if os.path.exists(path):
            os.unlink(path)
        self.server = socket.socket(socket.AF_UNIX)
        old = os.umask(0o177)
        self.server.bind(path)
        os.umask(old)
        self.server.listen(4)
        GLib.io_add_watch(self.server.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, self.welcome)
        return True

    def welcome(self, *_):
        c, _ = self.server.accept()
        c.settimeout(2)
        self.clients[c] = [GLib.io_add_watch(c.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP,
                                             lambda *_: self.heard(c)), b""]
        for obj in (self.state, self.shared(), {"calls": self.history.all}, {"contacts": self.contacts.all}):
            self.tell(c, (json.dumps(obj) + "\n").encode())
        return True

    def heard(self, c):
        try:
            data = c.recv(65536)
        except OSError:
            data = b""
        if not data:
            self.clients.pop(c, None)
            c.close()
            return False
        *lines, rest = (self.clients[c][1] + data).split(b"\n")
        self.clients[c][1] = rest
        for line in lines:
            try:
                self.command(json.loads(line))
            except Exception as e:                      # one bad request must not end the service during a call
                log("request:", type(e).__name__, e)
        return True

    def read_desktop(self):
        def done(found):
            def use():
                self.contacts.desktop = found
                self.send_all({"contacts": self.contacts.all})
                return False
            GLib.idle_add(use)
        addressbook.read(done)

    def command(self, m):
        cmd, s = m.get("cmd"), self.state
        if cmd == "dial":
            self.dial(numbers.clean(m.get("number", "")))
        elif cmd == "answer" and s["call"] == "ringing":
            self.on_call(self.having(RINGING_IN, WAITING)[0], "Accept")
        elif cmd == "answer" and s["waiting"]:
            self.voice("HoldAndAccept")
        elif cmd == "answer_end" and s["waiting"]:
            self.voice("HangupAndAccept")
        elif cmd == "reject" and s["waiting"]:
            self.on_call(self.having(RINGING_IN, WAITING)[0], "Hangup")
        elif cmd == "hangup":
            self.hang_up()
        elif cmd in ("hold", "swap"):
            self.voice("HoldAndAccept")
        elif cmd == "merge" and s["held"]:
            self.on_call(self.having(HELD)[0], "JoinMultiparty")
        elif cmd == "dtmf" and re.fullmatch(r"[0-9*#]", str(m.get("key", ""))):
            for c in self.having(ACTIVE)[:1]:
                self.on_call(c, "SendDtmf", GLib.Variant("(s)", (m["key"],)))
        elif cmd == "mute" and self.audio:
            on = bool(m.get("on"))
            if self.audio.mute(on):
                self.muted = on
                self.push(muted=on)
            else:
                self.push(note="The microphone could not be muted")
        elif cmd == "output" and self.audio and m.get("to") in s["outputs"]:
            if self.audio.choose(m["to"]):
                self.output = m["to"]
            self.push(**self.places())
        elif cmd == "reject_text" and s["call"] == "ringing":
            number, text = s["number"], str(m.get("text", ""))[:300]
            self.hang_up()
            if number != "Unknown" and text.strip():
                self.text(number, text)
        elif cmd == "on" and self.path:
            self.ask(self.path, MODEM, "Enable", GLib.Variant("(b)", (True,)), None, self.trouble)
        elif cmd == "seen_calls":
            self.history.seen()
            self.send_all({"calls": self.history.all})
            self.push()
        elif cmd == "delete_calls":
            self.history.delete(None if m.get("all") else set(m.get("times", [])))
            self.send_all({"calls": self.history.all})
            self.push()
        elif cmd in ("contact_save", "contact_delete", "contact_star", "import"):
            if cmd == "contact_save":
                self.contacts.put(m.get("id"), m.get("name", ""), m.get("number", ""))
            elif cmd == "contact_delete":
                self.contacts.delete(m.get("id"))
            elif cmd == "contact_star":
                self.contacts.star(m.get("id"), bool(m.get("on")))
            else:
                try:
                    with open(m.get("path", ""), "rb") as f:
                        n = self.contacts.bring_in(f.read(20_000_000).decode("utf-8", "replace"))
                    self.send_all({"imported": n})
                except OSError as e:
                    self.send_all({"imported": -1, "why": e.strerror})
            self.send_all({"contacts": self.contacts.all})
        elif cmd == "block" and numbers.clean(m.get("number", "")):
            self.settings.block(numbers.clean(m["number"]), bool(m.get("on")))
            self.send_all(self.shared())
        elif cmd == "pref":
            self.settings.set(m.get("name"), m.get("value"))
            self.send_all(self.shared())

    def dial(self, number):
        if not number or self.dialling or self.state["call"] not in ("idle", "active"):
            return
        if not self.path:
            return self.push(note="The SIM card is locked" if self.state["radio"] == "locked" else "No modem that can make calls")
        if self.is_emergency(number):                   # blocked numbers are let through for two days: they may ring back
            try:
                self.settings.remember(emergency=time.time())
            except OSError as e:                        # a full disk must not stop the call
                log("settings:", e)
        self.dialling = number
        def failed(why):
            self.dialling = None
            self.update(note=short("Could not call", why))
        def made(r):
            path = r[0]
            def started(_r):
                self.dialling = None
                self.add(path)
                self.update()
            def refused(why):
                if path in self.calls:
                    self.calls.pop(path).done = True
                self.ask(self.path, VOICE, "DeleteCall", GLib.Variant("(o)", (path,)), None, lambda w: None)
                failed(why)
            self.ask(path, CALL, "Start", None, started, refused)
        self.voice("CreateCall", GLib.Variant("(a{sv})", ({"number": GLib.Variant("s", number)},)), made, failed, "(o)")
        self.update()

    def is_emergency(self, number):
        if number in numbers.EMERGENCY:
            return True
        modem = self.iface(MODEM)
        sim = modem and modem.get_cached_property("Sim")
        sim = sim and self.manager.get_interface(sim.unpack(), MM + ".Sim")
        extra = sim and sim.get_cached_property("EmergencyNumbers")
        return bool(extra) and number in extra.unpack()

    def hang_up(self):
        active = self.having(ACTIVE)
        if self.state["call"] == "ringing":
            for c in self.having(RINGING_IN, WAITING):
                self.on_call(c, "Hangup")
        elif active and self.state["held"]:
            self.voice("HangupAndAccept")               # back to the call on hold
        elif len(active) > 1:
            self.voice("HangupAll")
        else:
            for c in active or self.having(DIALING, RINGING_OUT, UNKNOWN) or self.having(HELD):
                self.on_call(c, "Hangup")

    def text(self, number, text):
        def made(r):
            self.ask(r[0], MM + ".Sms", "Send", None, None, lambda why: self.push(note=short("The message was not sent", why)))
        self.ask(self.path, MM + ".Modem.Messaging", "Create", GLib.Variant("(a{sv})", ({
            "number": GLib.Variant("s", number), "text": GLib.Variant("s", text)},)), made,
            lambda why: self.push(note=short("The message was not sent", why)), "(o)")

    def close(self):
        """Leave the sound and the screen as they were."""
        self.ringer.stop()
        self.close_notice()
        if self.audio:
            self.audio.end()
        self.stay_awake(False)

def main():
    os.umask(0o077)
    loop = GLib.MainLoop()
    s = Service()
    if not s.listen():
        log("already running")
        return 0
    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, lambda: loop.quit() or True)
    loop.run()
    s.close()
    return 0
