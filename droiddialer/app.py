"""The app. The calls themselves are handled by service.py."""
import array, json, locale, math, os, re, socket, subprocess, sys, time, wave
from . import APP_ID, FLATPAK, NAME, VERSION, launch, portal, socket_path, widgets as M
from .numbers import key, pretty, same
from .widgets import Gdk, Gio, GLib, Gtk, Pango, avatar, box, button, clear, held, ibutton, icon, label, scroller

TONES = {"1": (697, 1209), "2": (697, 1336), "3": (697, 1477), "4": (770, 1209), "5": (770, 1336), "6": (770, 1477),
         "7": (852, 1209), "8": (852, 1336), "9": (852, 1477), "*": (941, 1209), "0": (941, 1336), "#": (941, 1477)}
LETTERS = {"2": "ABC", "3": "DEF", "4": "GHI", "5": "JKL", "6": "MNO", "7": "PQRS", "8": "TUV", "9": "WXYZ", "0": "+"}
CSS = M.CSS + """
.msg button:focus-visible { outline: 2px solid #b7c6ee; }
.dark { background: #000; }
window.msg { background: #1b1b1f; }
.padbg { background: #1b1b1f; }
.msg button.search { background: #47464f; border-radius: 29px; min-height: 58px; padding: 0 8px 0 18px; }
.search label { color: #c8c5d0; font-size: 18px; }
.searchbar { background: #47464f; min-height: 72px; padding: 0 6px; }
.searchbar entry { background: none; border: none; box-shadow: none; outline: none; font-size: 20px; color: #e5e1e6; }
.msg button.card { background: #2e303a; border-radius: 22px; }
.msg button.row { padding: 12px 16px; border-radius: 0; }
.group { background: #2e303a; border-radius: 22px; }
.group.open { background: #46464f; }
.msg .group button.card { background: none; }
.msg button.pill { background: #b7c6ee; color: #1f2d55; border-radius: 24px; padding: 12px 22px; font-size: 17px; }
.msg button.soft { background: #3f4759; border-radius: 22px; padding: 8px 22px; font-size: 16px; }
.msg button.fab { padding: 18px; border-radius: 18px; background: #3a4663; }
.navbar { background: #46464f; border-radius: 34px; padding: 8px 4px; }
.msg button.nav { font-size: 13px; color: #c8c5d0; }
.navpill { min-width: 60px; min-height: 32px; border-radius: 16px; }
.msg button.nav.on { color: #e5e1e6; font-weight: bold; }
.msg button.nav.on .navpill { background: #3f4759; }
.head { background: #1f1f25; }
.big-empty { min-width: 190px; min-height: 190px; border-radius: 95px; background: #384668; color: #dbe1ff; }
.heading { font-size: 18px; color: #b7c6ee; }
.sub { font-size: 14px; color: #c8c5d0; }
.missed { color: #ffb4ab; }
.out-arrow { color: #7fd08f; }
.sheet { background: #303035; border-radius: 30px 30px 0 0; padding: 8px 10px 10px 10px; }
.msg button.digitkey { background: #47464f; border-radius: 34px; min-height: 68px; }
.msg button.digitkey:active { background: #5d5c66; }
.digit { font-size: 30px; }
.letters { font-size: 11px; color: #c8c5d0; }
.typed { font-size: 34px; }
.msg button.callpill { background: #6fdc8c; color: #00390f; border-radius: 18px; padding: 20px 26px; }
.msg button.callpill:disabled { background: #3a5a42; }
.fav { background: #2e303a; border-radius: 22px; padding: 12px 6px; }
.bigface { min-width: 190px; min-height: 190px; border-radius: 95px; background: #3e4e5c; font-size: 90px; color: #fff; }
.caller { font-size: 34px; }
.callstatus { font-size: 17px; color: #c8c5d0; }
.msg button.ctl { min-width: 104px; min-height: 76px; border-radius: 38px; background: #46464f; }
.msg button.ctl.on { background: #dbe1ff; color: #1f2d55; border-radius: 22px; }
.msg button.end { background: #dc362e; color: #fff; border-radius: 40px; min-height: 80px; min-width: 200px; }
.msg button.answer { background: #35a853; color: #fff; border-radius: 40px; min-height: 80px; min-width: 106px; }
.msg button.decline { background: #dc362e; color: #fff; border-radius: 40px; min-height: 80px; min-width: 106px; }
.msg button.tabtext { font-size: 15px; }
"""

def badge(name):
    i = icon(name)
    i.set_hexpand(True)
    return box(i, cls="badge", valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER, hexpand=False)

def ago(t):
    d = time.time() - t
    if d < 60:
        return "Just now"
    if d < 3600:
        return "%d min. ago" % (d // 60)
    if d < 86400:
        return "%d hr. ago" % (d // 3600)
    return M.stamp(t)

def day(t):
    then, now = time.localtime(t), time.localtime()
    if then[:3] == now[:3]:
        return "Today"
    if time.localtime(time.time() - 86400)[:3] == then[:3]:
        return "Yesterday"
    return "Older"

def long_time(t):
    return time.strftime("%A, %x, ", time.localtime(t)) + M.clock(t)

def duration(s):
    h, s = divmod(int(s), 3600)
    m, s = divmod(s, 60)
    return "%dh %dm" % (h, m) if h else "%dm %ds" % (m, s) if m else "%ds" % s

PLAYER = next((p for p in ("pw-play", "paplay") if GLib.find_program_in_path(p)), None)

def tone(k):
    """The keypad's beep."""
    path = os.path.join(GLib.get_user_runtime_dir(), "droiddialer-tone-%s.wav" % {"*": "s", "#": "p"}.get(k, k))
    if not os.path.exists(path):
        a, b = TONES[k]
        out = array.array("h", (int(4000 * (math.sin(6.2832 * a * i / 22050) + math.sin(6.2832 * b * i / 22050)))
                                for i in range(2600)))
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(out.tobytes())
    if PLAYER:
        subprocess.Popen([PLAYER, path], stderr=subprocess.DEVNULL)

class Window(M.Base):
    def __init__(self, app):
        Gtk.ApplicationWindow.__init__(self, application=app, title=NAME)
        self.add_css_class("msg")
        self.set_default_size(540, 1000)
        self.set_titlebar(Gtk.Box(visible=False))
        self.contacts, self.blocks, self.prefs, self.own, self.calls = [], [], {}, "", []
        self.radio, self.sock, self.buf = "off", None, b""
        self.state = {"radio": "off", "call": "idle", "number": "", "since": 0, "muted": False, "note": ""}
        self.started, self.near, self.sensor = 0, False, None
        self.page, self.open, self.back_stack = "home", None, []
        self.tab, self.typed, self.pad, self.expanded = "favorites", "", False, None
        self.tones, self.dtmf, self.adding, self.hist_tab, self.query = False, "", False, "all", ""
        self.over, self.over_timer = None, 0                 # the call that has just ended, while it is shown
        self.ending = 0                                      # when we hung up, until the service agrees
        self.dialog_layer = None

        # as large as the page on show, not the largest one
        self.stack = Gtk.Stack(vexpand=True, vhomogeneous=False, hhomogeneous=False)
        self.root = Gtk.Overlay(child=self.stack)
        self.set_child(self.root)
        self.pages = {}
        for name in ("home", "search", "info", "call", "ring"):
            self.pages[name] = box(v=True)
            self.stack.add_named(self.pages[name], name)
        self.build_search()
        k = Gtk.EventControllerKey()
        k.connect("key-pressed", lambda _c, v, *_a: v == Gdk.KEY_Escape and (self.back() or True))
        self.add_controller(k)
        # black, and taking every touch, while the phone is held to an ear
        self.cover = box(cls="dark", visible=False, hexpand=True, vexpand=True)
        self.root.add_overlay(self.cover)
        self.texting = None
        self.connect_daemon()
        if FLATPAK:
            portal.stay_in_background()
        GLib.timeout_add_seconds(1, self.tick)
        self.refresh()

    # ---- the phone service
    def connect_daemon(self):
        s = socket.socket(socket.AF_UNIX)
        try:
            s.connect(socket_path())
        except OSError:
            s.close()
            self.sock = None
            if time.time() - self.started > 10:              # not running: start it
                self.started = time.time()
                launch("--service")
            return
        self.sock, self.buf = s, b""
        GLib.io_add_watch(s.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, self.incoming)

    def send(self, **m):
        if self.sock:
            try:
                self.sock.sendall((json.dumps(m) + "\n").encode())
            except OSError as e:
                print("service:", e, file=sys.stderr)

    def incoming(self, *_):
        try:
            data = self.sock.recv(65536)
        except OSError:
            data = b""
        if not data:
            self.sock.close()
            self.sock = None
            self.state = dict(self.state, radio="none", call="idle", note="")
            self.refresh()
            return False
        *lines, self.buf = (self.buf + data).split(b"\n")
        changed = False
        for line in lines:
            d = json.loads(line)
            if "calls" in d:
                self.calls, changed = d["calls"], True
            elif "contacts" in d:
                self.contacts, changed = d["contacts"], True
            elif "imported" in d:
                n = d["imported"]
                self.dialog("Import contacts", "Could not read the file: %s" % d.get("why") if n < 0 else
                            "%d new contact%s." % (n, "s" * (n != 1)), [("OK", None)])
            elif "prefs" in d:
                self.prefs, self.blocks, self.own, changed = d["prefs"], d["blocked"], d["own"], True
            elif "radio" in d:
                before, was, self.state, self.radio = self.state, self.state["call"], d, d["radio"]
                changed = True
                if was != "idle" and d["call"] == "idle":
                    if not self.ending:                      # our own hang-up has been shown already
                        self.call_over(before, d.get("note", ""))
                elif d["call"] != "idle" and not (self.ending and d["call"] in ("dialing", "active")):
                    self.close_over(redraw=False)
                if d["call"] not in ("dialing", "active"):
                    self.ending = 0
                if d["call"] == "ringing" and was != "ringing":
                    self.present()
                if d["call"] in ("idle", "dialing"):
                    self.adding = False
                if d["call"] == "idle":
                    self.tones, self.dtmf = False, ""
                elif was == "idle":
                    self.close_dialog()
                    self.typed, self.pad = "", False
        if changed:
            self.refresh()
        return True

    def tick(self):
        if not self.sock and not getattr(self, "demoing", False):
            self.connect_daemon()
        if self.ending and time.time() - self.ending > 12:   # the call did not end after all: show it again
            self.ending = 0
            self.refresh()
        if self.state["call"] == "active" and hasattr(self, "timer") and not self.state.get("onhold"):
            self.timer.set_label(self.elapsed())
        return True

    # ---- held to an ear
    def watch_ear(self):
        """While a call is heard from the earpiece, follow the proximity sensor if there is one."""
        want = self.state["call"] in ("active", "dialing") and self.state.get("output") == "earpiece" and \
            self.prefs.get("proximity", True)
        if want and not self.sensor:
            try:
                p = Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SYSTEM, 0, None, "net.hadess.SensorProxy",
                                                   "/net/hadess/SensorProxy", "net.hadess.SensorProxy", None)
                has = p.get_cached_property("HasProximity")
                self.sensor = p
                if has and has.unpack():
                    p.connect("g-properties-changed", lambda *_: self.ear())
                    p.call("ClaimProximity", None, 0, 3000, None, None)
            except GLib.Error as e:
                print("proximity:", e.message, file=sys.stderr)
                self.sensor = False
        elif not want and self.sensor:
            self.sensor.call("ReleaseProximity", None, 0, 3000, None, None)
            self.sensor = None
        elif not want:
            self.sensor = None
        self.ear()

    def ear(self):
        near = self.sensor and self.sensor.get_cached_property("ProximityNear")
        near = bool(near) and near.unpack()
        if near != self.near:
            self.near = near
            self.cover.set_visible(near)
            (self.fullscreen if near else self.unfullscreen)()

    # ---- names
    def contact(self, number):
        return next((c for c in self.contacts if same(c["number"], number)), None)

    def shown(self, name):
        if self.prefs.get("last_first") and " " in name:
            first, _, last = name.rpartition(" ")
            return last + ", " + first
        return name

    def ordered(self):
        def by(c):
            words = c["name"].lower().split()
            return words[::-1] if self.prefs.get("sort_last") else words
        return sorted(self.contacts, key=by)

    def who(self, number):
        c = self.contact(number)
        return self.shown(c["name"]) if c else pretty(number) if number and number != "Unknown" else "Unknown"

    def face(self, number, small=True):
        c = self.contact(number) if number else None
        return avatar(c["name"] if c else "", small=small)

    def blocked(self, number):
        return any(same(b, number) for b in self.blocks)

    # ---- moving between pages
    def show(self, page, arg=None, push=True):
        if push and (page, arg) != (self.page, self.open):
            self.back_stack.append((self.page, self.open))
        if page == "home":
            self.back_stack = []
        self.page, self.open = page, arg
        self.refresh()
        self.set_focus(None)

    def back(self):
        if self.dialog_layer:
            return self.close_dialog()
        if self.pad and self.page == "home":
            self.pad = False
            return self.refresh()
        page, arg = self.back_stack.pop() if self.back_stack else ("home", None)
        self.show(page, arg, push=False)

    def call_over(self, before, note):
        """Say that the call has ended before going back to what was on screen."""
        self.close_over(redraw=False)
        talked = before["call"] == "active" and before.get("since")
        self.over = {"number": before.get("number") or "", "title": note or "Call ended",
                     "length": max(0, int(time.time() - before["since"])) if talked else None}
        self.over_timer = GLib.timeout_add(3500, self.close_over, True, True)

    def close_over(self, redraw=True, timed=False):
        if self.over_timer and not timed:
            GLib.source_remove(self.over_timer)
        was, self.over, self.over_timer = self.over, None, 0
        if was and redraw:
            self.refresh()
        return False

    def hang_up(self):
        """The service needs a few seconds to confirm, so say the call has ended straight away."""
        self.send(cmd="hangup")
        if not (self.state.get("held") or self.state.get("waiting")):
            self.ending = time.time()
            self.call_over(self.state, "")
            self.refresh()

    def fill_over(self):
        page, over = self.pages["call"], self.over
        clear(page)
        top = box(v=True, spacing=10, vexpand=True, margin_top=70, margin_start=15, margin_end=15)
        top.append(label(over["title"], "caller", xalign=0.5, wrap=True))
        if over["length"] is not None:
            top.append(label("%02d:%02d" % divmod(over["length"], 60), "callstatus", xalign=0.5))
        top.append(label(self.who(over["number"]), "callstatus", xalign=0.5, wrap=True))
        face = self.big_face(over["number"])
        face.set_margin_top(30)
        top.append(face)
        page.append(top)
        page.append(button(label("Done", "row1", xalign=0.5), self.close_over, "ctl",
                           halign=Gtk.Align.CENTER, margin_bottom=60))

    def refresh(self):
        self.watch_ear()
        call = self.state["call"]
        if self.ending and call in ("dialing", "active"):
            call = "idle"
        if call == "idle" and self.over:
            self.stack.set_visible_child_name("call")
            return self.fill_over()
        if call == "ringing":
            name = "ring"
        elif call in ("dialing", "active") and not self.adding:
            name = "call"
        else:
            name = {"home": "home", "search": "search"}.get(self.page, "info")
        self.stack.set_visible_child_name(name)
        if name == "ring":
            self.fill_ring()
        elif name == "call":
            self.fill_call()
        elif name == "home":
            self.fill_home()
        elif name == "search":
            self.fill_results()
        else:
            getattr(self, "fill_" + self.page)(self.pages["info"])

    # ---- the four tabs
    def fill_home(self):
        page = self.pages["home"]
        clear(page)
        if self.adding:
            page.append(button(label("Return to call", xalign=0.5), lambda: (setattr(self, "adding", False),
                               setattr(self, "pad", False), self.refresh()), "answer", margin_start=15,
                               margin_end=15, margin_top=8))
        items = [("Call history", lambda: self.show("history")), ("Settings", lambda: self.show("settings"))]
        bar = box(button(box(icon("search"), label("Search contacts", hexpand=True), spacing=18, hexpand=True),
                         self.search, "search", hexpand=True), self.menu(items), margin_start=15, margin_end=15,
                  margin_top=8)
        page.append(bar)
        if self.state["radio"] != "on":
            text = {"starting": "Looking for a network…", "off": "Turn cellular on", "locked": "The SIM card is locked"}.get(
                self.state["radio"], "No modem found")
            page.append(button(label(text, xalign=0.5), lambda: self.send(cmd="on"), "card", margin_top=10,
                               margin_start=15, margin_end=15, sensitive=self.state["radio"] == "off"))
        if self.state.get("note") and self.state["call"] == "idle":
            page.append(label(self.state["note"], "sub", xalign=0.5, margin_top=8, wrap=True))
        over = Gtk.Overlay(child=getattr(self, "tab_" + self.tab)(), vexpand=True)
        if not self.pad:
            over.add_overlay(button(icon("dialpad", 28), self.open_pad, "fab", halign=Gtk.Align.END,
                                    valign=Gtk.Align.END, margin_end=20, margin_bottom=10))
        else:
            over.add_overlay(self.keypad_sheet())
        page.append(over)
        if not self.pad:
            nav = box(homogeneous=True, cls="navbar", margin_start=12, margin_end=12, margin_bottom=10, margin_top=4)
            missed = sum(1 for c in self.calls if c.get("new"))
            for name, text, ic in (("favorites", "Favorites", "star"), ("recents", "Recents", "schedule"),
                                   ("contacts", "Contacts", "group"), ("voicemail", "Voicemail", "voicemail")):
                on = name == self.tab
                pic = icon(ic + ("_fill" if on and name != "voicemail" else ""))
                pic.set_hexpand(True)
                if name == "recents" and missed:
                    text += " (%d)" % missed
                nav.append(button(box(box(pic, cls="navpill", halign=Gtk.Align.CENTER, hexpand=False),
                                      label(text, xalign=0.5), v=True, spacing=4),
                                  lambda n=name: self.show_tab(n), "nav" + (" on" if on else "")))
            page.append(nav)

    def show_tab(self, name):
        self.tab, self.expanded, self.page, self.back_stack = name, None, "home", []
        if name == "recents":
            self.send(cmd="seen_calls")
        self.refresh()

    def nothing(self, art, text, action=None, cb=None):
        pic = icon(art, 96)
        pic.set_hexpand(True)
        col = box(box(pic, cls="big-empty", halign=Gtk.Align.CENTER, hexpand=False),
                  label(text, "hint", xalign=0.5, wrap=True, justify=Gtk.Justification.CENTER),
                  v=True, spacing=28, vexpand=True, valign=Gtk.Align.CENTER, margin_start=30, margin_end=30)
        if action:
            col.append(button(label(action), cb, "pill", halign=Gtk.Align.CENTER))
        return col

    def column(self, **kw):
        return box(v=True, spacing=5, margin_start=15, margin_end=15, margin_top=14, margin_bottom=100, **kw)

    def tab_favorites(self):
        favs = [c for c in self.ordered() if c.get("favorite")]
        if not favs:
            return self.nothing("star_fill", "You haven't added any favorites yet", "Add favorite", self.add_favorite)
        col = self.column()
        col.append(box(label("Favorites", "heading", hexpand=True),
                       button(box(icon("person_add", 20), label("Add"), spacing=8), self.add_favorite, "soft")))
        grid = Gtk.FlowBox(max_children_per_line=3, min_children_per_line=3, selection_mode=Gtk.SelectionMode.NONE,
                           homogeneous=True, column_spacing=6, row_spacing=6, margin_top=8, valign=Gtk.Align.START)
        for c in favs:
            tile = button(box(avatar(c["name"]), label(self.shown(c["name"]), ellipsize=Pango.EllipsizeMode.END,
                                                       xalign=0.5, max_width_chars=10),
                              label("Mobile", "sub", xalign=0.5), v=True, spacing=6),
                          lambda n=c["number"]: self.call(n), "card")
            held(tile, lambda c=c: self.show("contact", c["id"]))
            grid.append(tile)
        col.append(grid)
        return scroller(col)

    def add_favorite(self):
        self.pick_contact("Add favorite", lambda c: self.send(cmd="contact_star", id=c["id"], on=True))

    def tab_contacts(self):
        if not self.contacts:
            return self.nothing("group", "You don't have any contacts yet", "Create new contact",
                                lambda: self.edit_contact(None, ""))
        col = self.column()
        col.append(button(box(icon("person_add"), label("Create new contact"), spacing=14),
                          lambda: self.edit_contact(None, ""), "card", margin_bottom=8))
        letter = None
        for c in self.ordered():
            first = (self.shown(c["name"])[:1] or "#").upper()
            mark = label(first if first != letter else "", "heading", xalign=0.5, width_request=24)
            letter = first
            row = button(box(avatar(c["name"], small=True), label(self.shown(c["name"]), "row1", hexpand=True,
                             ellipsize=Pango.EllipsizeMode.END), spacing=16),
                         lambda c=c: self.show("contact", c["id"]), "card", hexpand=True)
            col.append(box(mark, row, spacing=8))
        return scroller(col)

    def tab_voicemail(self):
        return self.nothing("voicemail", "Listen to your messages by calling your voicemail.", "Call voicemail",
                            self.voicemail)

    def voicemail(self):
        number = self.prefs.get("voicemail_number")
        if number:
            self.call(number)
        else:
            self.voicemail_number(lambda n: self.call(n))

    def voicemail_number(self, then=None):
        e = Gtk.Entry(input_purpose=Gtk.InputPurpose.PHONE, text=self.prefs.get("voicemail_number", ""),
                      placeholder_text="Phone number")
        e.add_css_class("field")
        def save():
            n = e.get_text().strip()
            self.send(cmd="pref", name="voicemail_number", value=n)
            if n and then:
                then(n)
        self.dialog("Voicemail number", box(label("Your carrier can tell you this number.", "row2", wrap=True), e, v=True,
                    spacing=12), [("CANCEL", None), ("SAVE", save)])
        e.grab_focus()

    # ---- recents and history
    def grouped(self, calls):
        out = []
        for c in reversed(calls):
            last = out[-1] if out else None
            if last and key(last[0]["number"]) == key(c["number"]) and day(last[0]["time"]) == day(c["time"]):
                last.append(c)
            else:
                out.append([c])
        return out

    def call_list(self, calls, empty):
        if not calls:
            return self.nothing("schedule", empty)
        col = self.column()
        when = None
        for group in self.grouped(calls[-100:]):
            c = group[0]
            if day(c["time"]) != when:
                when = day(c["time"])
                col.append(label(when, "heading", margin_top=10, margin_bottom=6, margin_start=6))
            col.append(self.call_card(group))
        return scroller(col)

    def call_card(self, group):
        c, number = group[0], group[0]["number"]
        opened = self.expanded == c["time"]
        marks = box(spacing=4)
        for x in group[:3]:
            a = icon({"out": "call_made", "in": "call_received", "missed": "call_missed",
                      "blocked": "block"}[x["way"]], 15)
            a.add_css_class("missed" if x["way"] in ("missed", "blocked") else "out-arrow")
            marks.append(a)
        marks.append(label(("(%d) " % len(group) if len(group) > 3 else "") + ago(c["time"]), "sub"))
        words = box(label(self.who(number), "row1" + (" missed" if c["way"] == "missed" else ""),
                          ellipsize=Pango.EllipsizeMode.END), marks, v=True, spacing=4, hexpand=True,
                    valign=Gtk.Align.CENTER)
        def toggle():
            self.expanded = None if opened else c["time"]
            self.refresh()
        main = button(box(self.face(number), words, spacing=16), toggle, "card", hexpand=True)
        held(main, lambda: self.call_menu(group))
        top = box(main, ibutton("call", lambda: self.call(number), margin_end=10))
        out = box(top, v=True, cls="group" + (" open" if opened else ""))
        if opened:
            rows = []
            if not self.contact(number):
                rows += [("person_add", "Create new contact", lambda: self.edit_contact(None, number)),
                         ("person", "Add to a contact", lambda: self.add_to_contact(number))]
            if self.can_text():
                rows += [("chat", "Send a message", lambda: self.message(number))]
            rows += [("block", "Unblock number" if self.blocked(number) else "Block number",
                      lambda: self.block_number(number)),
                     ("info", "Call details", lambda: self.show("details", number))]
            for ic, text, cb in rows:
                out.append(button(box(icon(ic, 20), label(text), spacing=24), cb, "row"))
        return out

    def tab_recents(self):
        return self.call_list(self.calls, "Your call history is empty")

    def call_menu(self, group):
        number = group[0]["number"]
        col = box(v=True)
        for text, cb in (("Copy number", lambda: self.get_clipboard().set(number)),
                         ("Edit number before call", lambda: self.open_pad(number)),
                         ("Unblock number" if self.blocked(number) else "Block number", lambda: self.block_number(number)),
                         ("Delete", lambda: self.send(cmd="delete_calls", times=[c["time"] for c in group]))):
            col.append(button(label(text), lambda cb=cb: (self.close_dialog(), cb()), "item"))
        self.dialog(self.who(number), col)

    def fill_history(self, page):
        clear(page)
        page.append(self.header(self.menu([("Delete all", lambda: self.dialog("Clear call history?",
                    "This will delete all calls from your history", [("CANCEL", None),
                    ("OK", lambda: self.send(cmd="delete_calls", all=True))]))]), title="Call History"))
        tabs = box(homogeneous=True)
        for name, text in (("all", "All"), ("missed", "Missed"), ("stats", "Statistics")):
            def pick(name=name):
                self.hist_tab = name
                self.refresh()
            tabs.append(button(label(text, xalign=0.5), pick, "tabtext" + (" on" if self.hist_tab == name else "")))
        page.append(tabs)
        if self.hist_tab != "stats":
            calls = self.calls if self.hist_tab == "all" else [c for c in self.calls if c["way"] == "missed"]
            page.append(self.call_list(calls, "Your call history is empty"))
            return
        if not self.calls:
            page.append(self.nothing("schedule", "Your call history is empty"))
            return
        col = self.column()
        total = sum(c["length"] for c in self.calls)
        counts = {w: sum(1 for c in self.calls if c["way"] == w) for w in ("in", "out", "missed")}
        col.append(box(label("%d calls · %s" % (len(self.calls), duration(total)), "row1"),
                       label("%d incoming · %d outgoing · %d missed" % (counts["in"], counts["out"], counts["missed"]),
                             "sub"), v=True, spacing=4, cls="fav"))
        per = {}
        for c in self.calls:
            p = per.setdefault(key(c["number"]), [0, 0])
            p[0] += 1
            p[1] += c["length"]
        for number, (n, length) in sorted(per.items(), key=lambda kv: (-kv[1][1], -kv[1][0]))[:20]:
            col.append(self.person_row(self.who(number), "%d call%s · %s" % (n, "s" * (n != 1), duration(length)),
                                       lambda number=number: self.show("details", number), self.face(number)))
        page.append(scroller(col))

    def fill_details(self, page):
        number = self.open
        clear(page)
        page.append(box(ibutton("close", self.back), label("Call details", "name", margin_start=14), cls="head"))
        col = self.column()
        col.append(box(button(box(self.face(number), label(self.who(number), "row1", hexpand=True), spacing=16),
                              None, "card", hexpand=True), ibutton("call", lambda: self.call(number))))
        mine = [c for c in reversed(self.calls) if key(c["number"]) == key(number)]
        for c in mine[:30]:
            a = icon({"out": "call_made", "in": "call_received", "missed": "call_missed",
                      "blocked": "block"}[c["way"]], 20)
            a.add_css_class("missed" if c["way"] in ("missed", "blocked") else "out-arrow")
            a.set_valign(Gtk.Align.START)
            text = {"out": "Outgoing call", "in": "Incoming call", "missed": "Missed call",
                    "blocked": "Blocked call"}[c["way"]]
            col.append(box(a, box(label(text, "row1"), label(long_time(c["time"]), "sub", wrap=True), v=True,
                                  hexpand=True, spacing=2), label(duration(c["length"]), valign=Gtk.Align.START),
                           spacing=18, cls="fav"))
        acts = box(v=True, cls="group", margin_top=12)
        for ic, text, cb in (("content_copy", "Copy number", lambda: self.get_clipboard().set(number)),
                             ("edit", "Edit number before call", lambda: (self.show("home"), self.open_pad(number))),
                             ("delete", "Delete", lambda: (self.send(cmd="delete_calls",
                                                                     times=[c["time"] for c in mine]), self.back()))):
            acts.append(button(box(icon(ic, 20), label(text), spacing=24), cb, "row"))
        col.append(acts)
        page.append(scroller(col))

    # ---- search
    def build_search(self):
        page = self.pages["search"]
        self.find = Gtk.Entry(hexpand=True, placeholder_text="Search contacts")
        self.find.connect("changed", lambda _e: self.page == "search" and self.fill_results())
        page.append(box(ibutton("arrow_back", self.back), self.find,
                        ibutton("close", lambda: self.find.set_text("")), cls="searchbar"))
        self.results = box(v=True, vexpand=True)
        page.append(self.results)

    def search(self):
        self.find.set_text("")
        self.show("search")
        self.find.grab_focus()

    def fill_results(self):
        clear(self.results)
        typed = self.find.get_text().strip()
        col = self.column()
        low = typed.lower()
        digits = re.sub(r"\D", "", typed)
        for c in self.ordered():
            if typed and (low in c["name"].lower() or (digits and digits in re.sub(r"\D", "", c["number"]))):
                col.append(self.person_row(self.shown(c["name"]), pretty(c["number"]),
                                           lambda c=c: self.show("contact", c["id"])))
        if re.fullmatch(r"\+?[0-9 ()\-.*#]{2,}", typed):
            col.append(self.person_row("Call " + typed, "", lambda: self.call(typed), badge("call")))
            if self.can_text():
                col.append(self.person_row("Send SMS", "", lambda: self.message(typed), badge("chat")))
        self.results.append(scroller(col))

    # ---- contacts
    def person_of(self, cid):
        return next((c for c in self.contacts if c["id"] == cid), None)

    def fill_contact(self, page):
        c = self.person_of(self.open)
        clear(page)
        if not c:
            page.append(self.header(title=""))
            return
        fav = bool(c.get("favorite"))
        page.append(box(ibutton("arrow_back", self.back), Gtk.Box(hexpand=True),
                        ibutton("star_fill" if fav else "star",
                                lambda: self.send(cmd="contact_star", id=c["id"], on=not fav)),
                        *([] if c.get("desktop") else [ibutton("edit", lambda: self.edit_contact(c, ""))]), cls="head"))
        col = self.column()
        letter = Gtk.Label(label=c["name"][:1].upper(), hexpand=True)
        col.append(box(letter, cls="bigface", halign=Gtk.Align.CENTER, hexpand=False))
        col.append(label(self.shown(c["name"]), "caller", xalign=0.5, wrap=True, margin_top=10, margin_bottom=10))
        row = box(spacing=8, homogeneous=True)
        for ic, text, cb in (("call", "Call", lambda: self.call(c["number"])),
                             ("chat", "Message", lambda: self.message(c["number"])))[:2 if self.can_text() else 1]:
            row.append(button(box(icon(ic), label(text, xalign=0.5), v=True, spacing=6), cb, "card"))
        col.append(row)
        col.append(button(box(box(label(pretty(c["number"]), "row1"), label("Mobile", "sub"), v=True,
                                  hexpand=True), icon("call", 20)), lambda: self.call(c["number"]), "card",
                          margin_top=10))
        recent = [x for x in reversed(self.calls) if key(x["number"]) == key(c["number"])][:3]
        if recent:
            col.append(label("Recent activity", "heading", margin_top=12))
            for x in recent:
                col.append(button(box(label({"out": "Outgoing", "in": "Incoming", "missed": "Missed",
                                              "blocked": "Blocked"}[x["way"]] + " call", hexpand=True),
                                      label(ago(x["time"]), "sub")), lambda: self.show("details", c["number"]), "card"))
        col.append(label("Contact settings", "heading", margin_top=12))
        def forget():
            self.send(cmd="contact_delete", id=c["id"])
            self.back()
        for ic, text, cb in (("share", "Share contact", lambda: self.copy(c["name"] + " " + c["number"],
                                                                          "Copied, ready to paste")),
                             ("block", "Unblock number" if self.blocked(c["number"]) else "Block number",
                              lambda: self.block_number(c["number"])),
                             ("delete", "Delete", lambda: self.dialog("Delete this contact?", self.shown(c["name"]),
                                                                      [("CANCEL", None), ("DELETE", forget)])))[
                             :2 if c.get("desktop") else 3]:
            col.append(button(box(icon(ic, 20), label(text), spacing=24), cb, "card"))
        if c.get("desktop"):
            col.append(label("From the address book of this phone. Change it in the Contacts app.", "sub", wrap=True,
                             margin_top=8))
        page.append(scroller(col))

    def copy(self, text, note="Copied to clipboard"):
        self.get_clipboard().set(text)
        self.dialog(note, text, [("OK", None)])

    def edit_contact(self, contact, number):
        name = Gtk.Entry(placeholder_text="Name", text=contact["name"] if contact else "")
        num = Gtk.Entry(placeholder_text="Phone", text=contact["number"] if contact else number,
                        input_purpose=Gtk.InputPurpose.PHONE)
        for e in (name, num):
            e.add_css_class("field")
        def save():
            if name.get_text().strip() and re.search(r"\d", num.get_text()):
                self.send(cmd="contact_save", id=contact["id"] if contact else None, name=name.get_text(),
                          number=num.get_text())
        self.dialog("Edit contact" if contact else "Create new contact", box(name, num, v=True, spacing=10),
                    [("CANCEL", None), ("SAVE", save)])
        name.grab_focus()

    def pick_contact(self, title, cb, own=False):
        rows = box(v=True, spacing=4)
        for c in self.ordered():
            if own and c.get("desktop"):
                continue
            rows.append(self.person_row(self.shown(c["name"]), pretty(c["number"]),
                                        lambda c=c: (self.close_dialog(), cb(c))))
        if not self.contacts:
            rows.append(button(label("Create new contact"), lambda: self.edit_contact(None, ""), "pill"))
        s = scroller(rows)
        s.set_size_request(-1, 420)
        self.dialog(title, s, [("CANCEL", None)])

    def add_to_contact(self, number):
        self.pick_contact("Add to a contact",
                          lambda c: self.send(cmd="contact_save", id=c["id"], name=c["name"], number=number), own=True)

    def can_text(self):
        """Is there an app for text messages, such as Chatty? Without one, its buttons are left out."""
        if not FLATPAK:
            return Gio.AppInfo.get_default_for_uri_scheme("sms") is not None
        if self.texting is None:                        # the sandbox does not show other apps, so ask the desktop
            self.texting = portal.can_open("sms")
        return self.texting

    def message(self, number):
        try:
            Gio.AppInfo.launch_default_for_uri("sms:" + re.sub(r"[^0-9+]", "", number), None)
        except GLib.Error as e:
            self.dialog("Can't send a message", e.message, [("OK", None)])

    def block_number(self, number):
        if self.blocked(number):
            return self.send(cmd="block", number=number, on=False)
        self.dialog("Block %s?" % self.who(number), "You will no longer receive calls from this number.",
                    [("CANCEL", None), ("BLOCK", lambda: self.send(cmd="block", number=number, on=True))])

    # ---- keypad
    def open_pad(self, number=None):
        if number is not None:
            self.typed = number
        self.pad = True
        self.page = "home"
        self.refresh()

    def keypad(self, press):
        grid = Gtk.Grid(row_spacing=8, column_spacing=8, column_homogeneous=True)
        for i, k in enumerate("123456789*0#"):
            face = box(v=True, valign=Gtk.Align.CENTER)
            face.append(label(k, "digit", xalign=0.5))
            if k == "1":
                face.append(icon("voicemail", 14))
            elif k in LETTERS:
                face.append(label(LETTERS[k], "letters", xalign=0.5))
            b = button(face, lambda k=k: press(k), "digitkey", hexpand=True)
            if k == "1" and press == self.press:
                held(b, self.voicemail)
            if k == "0":
                held(b, lambda: press("+"))
            grid.attach(b, i % 3, i // 3, 1, 1)
        return grid

    def keypad_sheet(self):
        sheet = box(v=True, valign=Gtk.Align.FILL, vexpand=True)
        above = box(v=True, spacing=5, vexpand=True, valign=Gtk.Align.START, margin_start=15, margin_end=15,
                    margin_top=8)
        sheet.append(above)
        if self.typed:
            digits = re.sub(r"\D", "", self.typed)
            for c in [c for c in self.ordered() if len(digits) > 2 and digits in re.sub(r"\D", "", c["number"])][:2]:
                above.append(self.person_row(self.shown(c["name"]), pretty(c["number"]),
                                             lambda c=c: self.call(c["number"])))
            n = self.typed
            if not self.contact(n):
                above.append(self.person_row("Create new contact", "", lambda: self.edit_contact(None, n),
                                             badge("person_add")))
                above.append(self.person_row("Add to a contact", "", lambda: self.add_to_contact(n),
                                             badge("person_add")))
            if self.can_text():
                above.append(self.person_row("Send SMS", "", lambda: self.message(n), badge("chat")))
        low = box(v=True, spacing=8, cls="sheet")
        erase = ibutton("backspace", lambda: (setattr(self, "typed", self.typed[:-1]), self.refresh()))
        held(erase, lambda: (setattr(self, "typed", ""), GLib.idle_add(lambda: self.refresh() and False)))
        low.append(box(box(width_request=48), label(pretty(self.typed), "typed", xalign=0.5, hexpand=True,
                                   ellipsize=Pango.EllipsizeMode.START), erase))
        low.append(self.keypad(self.press))
        call = button(icon("call", 30), self.dial_typed, "callpill", halign=Gtk.Align.CENTER,
                      sensitive=self.state["radio"] != "none")
        low.append(box(ibutton("keyboard_arrow_down", self.back), Gtk.Box(hexpand=True), call, Gtk.Box(hexpand=True),
                       box(width_request=48)))
        sheet.append(low)
        sheet.add_css_class("padbg")
        return sheet

    def press(self, k):
        if len(self.typed) < 24 and k in "0123456789*#+":
            self.typed += k
            if k in TONES and self.prefs.get("keypad_tones", True) and self.state["call"] == "idle":
                tone(k)
        self.refresh()

    def dial_typed(self):
        if self.typed:
            self.call(self.typed)
        elif self.calls:                       # like the stock app: brings back the last number
            self.typed = self.calls[-1]["number"]
            self.refresh()

    def call(self, number):
        # tried without a network too: an emergency call may get through on another one
        self.close_dialog()
        self.send(cmd="dial", number=number)
        self.pad = False

    # ---- in a call
    def elapsed(self):
        t = max(0, int(time.time() - self.state["since"]))
        return "%02d:%02d" % (t // 60, t % 60)

    def big_face(self, number=None):
        number = self.state["number"] if number is None else number
        c = self.contact(number) if number else None
        inner = Gtk.Label(label=c["name"][:1].upper()) if c else icon("person", 110)
        inner.set_hexpand(True)
        return box(inner, cls="bigface", halign=Gtk.Align.CENTER, hexpand=False)

    def control(self, ic, text, cb, lit=False):
        b = button(icon(ic, 28), cb, "ctl" + (" on" if lit else ""), halign=Gtk.Align.CENTER)
        return box(b, label(text, "sub", xalign=0.5), v=True, spacing=6)

    def sound_button(self):
        """One button for where the call is heard: it shows the present place, a tap goes to the next."""
        now, all_ = self.state.get("output", "earpiece"), self.state.get("outputs", ["earpiece", "speaker"])
        to = all_[(all_.index(now) + 1) % len(all_)] if now in all_ else all_[0]
        ic, text = {"speaker": ("volume_up", "Speaker"), "bluetooth": ("bluetooth", "Bluetooth"),
                    "headphones": ("headphones", "Headphones")}.get(now, ("call", "Earpiece"))
        return self.control(ic, text, lambda: self.send(cmd="output", to=to), now != "earpiece")

    def fill_call(self):
        s, page = self.state, self.pages["call"]
        clear(page)
        waiting, held_ = s.get("waiting"), s.get("held")
        top = box(v=True, spacing=8, vexpand=True, margin_top=14, margin_start=15, margin_end=15)
        self.timer = label("On hold" if s.get("onhold") else self.elapsed() if s["call"] == "active" else "Calling…", "callstatus", xalign=0.5)
        top.append(self.timer)
        number = s["number"]
        name = self.who(number)
        top.append(label(name, "caller", xalign=0.5, wrap=True))
        if number and self.contact(number):
            top.append(label("Mobile " + pretty(number), "callstatus", xalign=0.5))
        if held_:
            top.append(label("On hold: " + self.who(held_), "callstatus", xalign=0.5))
        if s.get("note"):
            top.append(label(s["note"], "sub", xalign=0.5, wrap=True))
        if s.get("conference"):
            top.append(label("Conference call", "callstatus", xalign=0.5))
        if not self.tones:
            face = self.big_face()
            face.set_margin_top(20)
            top.append(face)
        else:
            top.append(label(self.dtmf, "typed", xalign=0.5, ellipsize=Pango.EllipsizeMode.START))
        page.append(top)
        if self.tones:
            pad = self.keypad(self.send_tone)
            pad.set_margin_start(15); pad.set_margin_end(15); pad.set_margin_bottom(14)
            page.append(pad)
        if waiting:
            page.append(label("Second call: " + self.who(waiting), "row1", xalign=0.5, margin_bottom=14))
            row = box(spacing=10, homogeneous=True, margin_start=10, margin_end=10, margin_bottom=40)
            for cls, ic, text, cmd in (("decline", "call_end_fill", "Decline", "reject"),
                                       ("answer", "call", "End & answer", "answer_end"),
                                       ("answer", "pause", "Hold & answer", "answer")):
                row.append(box(button(icon(ic, 30), lambda cmd=cmd: self.send(cmd=cmd), cls),
                               label(text, "sub", xalign=0.5), v=True, spacing=8))
            page.append(row)
            return
        grid = Gtk.Grid(column_homogeneous=True, row_spacing=16, margin_bottom=26)
        cells = [self.control("mic_off", "Mute", lambda: self.send(cmd="mute", on=not s["muted"]), s["muted"]),
                 self.control("dialpad", "Keypad", self.toggle_tones, self.tones),
                 self.sound_button()]
        if held_:
            cells += [self.control("merge", "Merge", lambda: self.send(cmd="merge")),
                      self.control("swap_calls", "Swap", lambda: self.send(cmd="swap"))]
        elif s["call"] == "active":
            cells += [self.control("add_call", "Add call", self.add_call),
                      self.control("pause", "Hold", lambda: self.send(cmd="hold"), s.get("onhold"))]
        if self.can_text():
            cells.append(self.control("chat", "Message", lambda: self.message(number)))
        for i, w in enumerate(cells):
            grid.attach(w, i % 3, i // 3, 1, 1)
        page.append(grid)
        page.append(button(icon("call_end_fill", 34), self.hang_up, "end",
                           halign=Gtk.Align.CENTER, margin_bottom=34))

    def send_tone(self, k):
        if k != "+":
            self.send(cmd="dtmf", key=k)
            if self.prefs.get("keypad_tones", True):         # the network makes the tone the other side hears
                tone(k)
            self.dtmf += k
            self.refresh()

    def toggle_tones(self):
        self.tones = not self.tones
        self.refresh()

    def add_call(self):
        self.adding, self.typed, self.pad, self.page, self.back_stack = True, "", True, "home", []
        self.refresh()

    def fill_ring(self):
        s, page = self.state, self.pages["ring"]
        clear(page)
        number = s["number"]
        top = box(v=True, spacing=10, vexpand=True, margin_top=60)
        top.append(label("Incoming call", "callstatus", xalign=0.5))
        top.append(label(self.who(number), "caller", xalign=0.5, wrap=True))
        if number and self.contact(number):
            top.append(label("Mobile " + pretty(number), "callstatus", xalign=0.5))
        face = self.big_face()
        face.set_margin_top(30)
        top.append(face)
        page.append(top)
        def reply():
            col = box(v=True)
            for text in self.prefs.get("responses", []):
                col.append(button(label(text, wrap=True), lambda t=text: (self.close_dialog(),
                                  self.send(cmd="reject_text", text=t)), "item"))
            self.dialog("Reply with a message", col, [("CANCEL", None)])
        extra = box(spacing=12, halign=Gtk.Align.CENTER, margin_bottom=30)
        if number and number != "Unknown":
            extra.append(button(box(icon("chat", 20), label("Message"), spacing=10), reply, "soft"))
        page.append(extra)
        row = box(homogeneous=True, margin_bottom=56)
        for cls, ic, text, cmd in (("decline", "call_end_fill", "Decline", {"cmd": "hangup"}),
                                   ("answer", "call", "Answer", {"cmd": "answer"})):
            row.append(box(button(icon(ic, 34), lambda cmd=cmd: self.send(**cmd), cls, halign=Gtk.Align.CENTER),
                           label(text, "sub", xalign=0.5), v=True, spacing=8))
        page.append(row)

    # ---- settings
    def fill_settings(self, page):
        go = lambda p: (lambda: self.show(p))
        self.info_page(page, "Settings", "General",
            self.setting("group", "Display options", cb=go("display")),
            self.setting("volume_up", "Sounds", cb=go("sounds")),
            self.setting("chat", "Quick responses", cb=go("responses")),
            "Calls",
            self.setting("block", "Blocked numbers", cb=go("blocked")),
            self.setting("voicemail", "Voicemail", cb=go("vmsettings")),
            "More",
            self.setting("download", "Import contacts", "Add the people in a vCard file (.vcf)", cb=self.import_file),
            self.setting("tune", "Other settings", cb=go("other")),
            self.setting("info", "About", "%s %s" % (NAME, VERSION), cb=lambda: self.dialog(NAME, "Version %s. Free "
                         "software under the MIT licence. Do not rely on it as your only way to make emergency calls."
                         % VERSION, [("OK", None)])))

    def import_file(self):
        f = Gtk.FileFilter(name="vCard")
        f.add_suffix("vcf")
        chooser = Gtk.FileDialog(title="Import contacts", default_filter=f)
        def chosen(d, result):
            try:
                self.send(cmd="import", path=d.open_finish(result).get_path())
            except GLib.Error:                               # closed without choosing
                pass
        chooser.open(self, None, chosen)

    def fill_display(self, page):
        last, fmt = self.prefs.get("sort_last"), self.prefs.get("last_first")
        self.info_page(page, "Display options",
            self.setting(None, "Sort by", "Last name" if last else "First name",
                         cb=lambda: self.send(cmd="pref", name="sort_last", value=not last)),
            self.setting(None, "Name format", "Last name first" if fmt else "First name first",
                         cb=lambda: self.send(cmd="pref", name="last_first", value=not fmt)))

    def fill_sounds(self, page):
        tune = self.prefs.get("ringtone", "")
        self.info_page(page, "Sounds",
            self.setting(None, "Phone ringtone", os.path.basename(tune) if tune else "Default", cb=self.ringtones),
            self.setting(None, "Keypad tones", "", self.sw("keypad_tones")),
            label("Whether the phone rings or only vibrates follows the settings of the phone.", "sub", wrap=True,
                  margin_top=8))

    def ringtones(self):
        music = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC) or os.path.expanduser("~/Music")
        folder = os.path.join(music, "Ringtones")
        os.makedirs(folder, exist_ok=True)
        col = box(v=True)
        files = [""] + sorted(e.path for e in os.scandir(folder)
                              if e.name.lower().endswith((".wav", ".ogg", ".mp3", ".flac", ".m4a")))
        for path in files:
            col.append(button(label(os.path.basename(path) or "Default"), lambda p=path: (self.close_dialog(),
                              self.send(cmd="pref", name="ringtone", value=p)), "item"))
        col.append(label("Put sound files in %s to add more." % folder, "sub", wrap=True, margin_top=10))
        self.dialog("Phone ringtone", col, [("CANCEL", None)])

    def fill_responses(self, page):
        replies = list(self.prefs.get("responses", []))
        rows = []
        for i, text in enumerate(replies):
            def edit(i=i, text=text):
                e = Gtk.Entry(text=text)
                e.add_css_class("field")
                def save():
                    replies[i] = e.get_text().strip() or text
                    self.send(cmd="pref", name="responses", value=replies)
                self.dialog("Quick response", e, [("CANCEL", None), ("OK", save)])
            rows.append(self.setting(None, text, cb=edit))
        self.info_page(page, "Edit quick responses", *rows)

    def fill_blocked(self, page):
        rows = [self.setting(None, "Numbers not in Contacts", "Block numbers that are not listed in your Contacts",
                             self.sw("block_others")),
                self.setting(None, "Unknown", "Block calls from unidentified callers", self.sw("block_unknown")),
                label("You won't receive calls from blocked numbers. When you make an emergency call, "
                      "blocking is turned off for two days.", "sub", wrap=True, margin_top=8, margin_bottom=8)]
        def add():
            e = Gtk.Entry(input_purpose=Gtk.InputPurpose.PHONE, placeholder_text="Phone number")
            e.add_css_class("field")
            self.dialog("Add a number", e, [("CANCEL", None), ("BLOCK", lambda: re.search(r"\d", e.get_text()) and
                        self.send(cmd="block", number=e.get_text(), on=True))])
            e.grab_focus()
        rows.append(self.setting("add", "Add a number", cb=add))
        for k in self.blocks:
            rows.append(self.setting("block", self.who(k), "Tap to unblock", cb=lambda k=k: self.block_number(k)))
        self.info_page(page, "Blocked numbers", *rows)

    def fill_vmsettings(self, page):
        self.info_page(page, "Voicemail",
            self.setting("voicemail", "Call voicemail", "Listen to your messages", cb=self.voicemail),
            self.setting("dialpad", "Voicemail number", self.prefs.get("voicemail_number") or "Not set",
                         cb=self.voicemail_number))

    def fill_other(self, page):
        on = self.prefs.get("proximity", True)
        self.info_page(page, "Other settings",
            self.setting(None, "Disable proximity sensor",
                         "Do not black out the app while the phone is held to an ear",
                         (not on, lambda v: self.send(cmd="pref", name="proximity", value=not v))))

class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)

    def do_startup(self):
        Gtk.Application.do_startup(self)
        display = Gdk.Display.get_default()
        Gtk.IconTheme.get_for_display(display).add_search_path(M.ICONS)
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(display, css, 800)
        tab = Gio.SimpleAction.new("tab", GLib.VariantType("s"))
        tab.connect("activate", lambda _a, v: self.get_windows() and self.get_windows()[0].show_tab(v.get_string()))
        self.add_action(tab)

    def do_open(self, files, _n, _hint):
        """tel: links put the number on the keypad; calling is left to the user."""
        self.do_activate()
        uri = GLib.Uri.unescape_string(files[0].get_uri()) or ""
        self.get_windows()[0].open_pad(re.sub(r"[^0-9+*#]", "", re.sub(r"^tel:/*", "", uri).split(";")[0])[:24])

    def do_activate(self):
        (self.get_windows() or [Window(self)])[0].present()

def main():
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:
        pass
    return App().run(sys.argv)
