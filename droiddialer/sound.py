"""Where a call is heard, muting, and ringing, with the programs Linux phones already have.

Switching the sound card to its phone call setup is done by WirePlumber 0.5.11 or later, or by callaudiod on older
systems. The choice between earpiece and speaker is made here: through callaudiod where it is running, otherwise
by choosing the output port with pactl, which works with PipeWire and PulseAudio."""
import array, json, math, os, shutil, subprocess, tempfile, wave
from gi.repository import Gio, GLib
from . import APP_ID

PORTS = {"earpiece": "earpiece", "handset": "earpiece", "speaker": "speaker", "headphones": "headphones",
         "headset": "headphones"}

def log(*a):
    print(*a, flush=True)

def on_bus(bus, name, start=False):
    """Is this program there? With start, one that the bus can start counts as well."""
    try:
        call = lambda m, a, t: bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", m, a,
                                             GLib.VariantType(t), 0, 2000, None).unpack()[0]
        return call("NameHasOwner", GLib.Variant("(s)", (name,)), "(b)") or \
            (start and name in call("ListActivatableNames", None, "(as)"))
    except GLib.Error:
        return False

def pactl(*args):
    return subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=4,
                          env=dict(os.environ, LC_ALL="C.UTF-8"))

def port_kind(port):
    kind = PORTS.get(str(port.get("type", "")).lower())
    if kind:
        return kind
    words = (port.get("name", "") + " " + port.get("description", "")).lower()
    return next((v for k, v in PORTS.items() if k in words), None)

class CallAudiod:
    NAME, PATH = "org.mobian_project.CallAudio", "/org/mobian_project/CallAudio"

    def __init__(self, bus):
        self.bus = bus

    def call(self, method, kind, value):
        try:
            return self.bus.call_sync(self.NAME, self.PATH, self.NAME, method, GLib.Variant("(%s)" % kind, (value,)),
                                      GLib.VariantType("(b)"), 0, 5000, None).unpack()[0]
        except GLib.Error as e:
            log("callaudiod:", method, e.message)
            return False

    def begin(self):
        self.call("SelectMode", "u", 1)

    def end(self):
        self.call("EnableSpeaker", "b", False)
        self.call("MuteMic", "b", False)
        self.call("SelectMode", "u", 0)

    def outputs(self):
        return ["earpiece", "speaker"]

    def choose(self, to):
        return self.call("EnableSpeaker", "b", to == "speaker")

    def current(self):
        return None                                     # follows what was asked for

    def mute(self, on):
        return self.call("MuteMic", "b", on)

class Ports:
    """The output ports of the sound card."""
    def __init__(self):
        self.was = None                                 # (sink, port) and microphone before the call
        self.muted_before = False

    def sinks(self):
        try:
            r = pactl("-f", "json", "list", "sinks")
            return json.loads(r.stdout) if r.returncode == 0 else []
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            log("pactl:", e)
            return []

    def found(self):
        """{place: (sink, port)}, and the place in use."""
        try:
            default = pactl("get-default-sink").stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return {}, None
        places, now = {}, None
        for s in sorted(self.sinks(), key=lambda s: s["name"] != default):
            for p in s.get("ports", []):
                kind = port_kind(p)
                if not kind or p.get("availability") == "not available":
                    continue
                places.setdefault(kind, (s["name"], p["name"]))
                if s["name"] == default and p["name"] == s.get("active_port"):
                    now = kind
        return places, now

    def begin(self):
        places, now = self.found()
        self.was = places.get(now)
        try:
            self.muted_before = "yes" in pactl("get-source-mute", "@DEFAULT_SOURCE@").stdout
        except (OSError, subprocess.SubprocessError):
            self.muted_before = False

    def end(self):
        self.mute(self.muted_before)
        if self.was and self.found()[0].get("speaker") == self.was:
            self.choose("speaker")                      # music plays there again
        self.was = None

    def outputs(self):
        places = self.found()[0]
        return [p for p in ("earpiece", "speaker", "headphones") if p in places]

    def current(self):
        return self.found()[1]

    def choose(self, to):
        place = self.found()[0].get(to)
        if not place:
            return False
        try:
            ok = pactl("set-default-sink", place[0]).returncode == 0
            return pactl("set-sink-port", *place).returncode == 0 and ok
        except (OSError, subprocess.SubprocessError) as e:
            log("pactl:", e)
            return False

    def mute(self, on):
        try:
            return pactl("set-source-mute", "@DEFAULT_SOURCE@", "1" if on else "0").returncode == 0
        except (OSError, subprocess.SubprocessError) as e:
            log("pactl:", e)
            return False

def player():
    return next((p for p in ("pw-play", "paplay") if shutil.which(p)), None)

def make_ring():
    """Our own ringtone, for systems without feedbackd: three rising notes, then a pause."""
    path = os.path.join(tempfile.gettempdir() if not os.environ.get("XDG_RUNTIME_DIR") else os.environ["XDG_RUNTIME_DIR"],
                        "droiddialer-ring.wav")
    out = array.array("h")
    for freq, dur in ((659, .18), (831, .18), (988, .36), (0, 1.2)):
        n = int(48000 * dur)
        for i in range(n):
            env = min(1.0, i / 480, (n - i) / 2400)
            out.append(int(9000 * env * math.sin(2 * math.pi * freq * i / 48000)) if freq else 0)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(out.tobytes())
    return path

class Ringer:
    """Rings and vibrates through feedbackd, which knows the phone's silent mode. Without it, plays a sound."""
    NAME, PATH = "org.sigxcpu.Feedback", "/org/sigxcpu/Feedback"

    def __init__(self, bus):
        self.bus, self.on, self.id, self.proc, self.timer = bus, False, None, None, 0

    def start(self, tone=""):
        if self.on:
            return
        self.on = True
        tone = tone if tone and os.path.isfile(tone) else ""
        if on_bus(self.bus, self.NAME, start=True):
            hints = {"sound-file": GLib.Variant("s", tone)} if tone else {}
            self.bus.call(self.NAME, self.PATH, self.NAME, "TriggerFeedback",
                          GLib.Variant("(ssa{sv}i)", (APP_ID, "phone-incoming-call", hints, 0)),
                          GLib.VariantType("(u)"), 0, 5000, None, self.started)
        else:
            self.play(tone)

    def started(self, bus, result):
        try:
            self.id = bus.call_finish(result).unpack()[0]
        except GLib.Error as e:
            log("feedbackd:", e.message)
            if self.on:
                self.play("")
            return
        if not self.on:                                 # answered in the meantime
            self.stop_feedback()

    def stop_feedback(self):
        if self.id is not None:
            self.bus.call(self.NAME, self.PATH, self.NAME, "EndFeedback", GLib.Variant("(u)", (self.id,)), None, 0, 5000,
                          None, None)
            self.id = None

    def play(self, tone):
        if player():
            path = tone or make_ring()
            def again():
                if not self.proc or self.proc.poll() is not None:
                    self.proc = subprocess.Popen([player(), path], stderr=subprocess.DEVNULL)
                return True
            again()
            self.timer = GLib.timeout_add(300, again)

    def stop(self):
        if not self.on:
            return
        self.on = False
        self.stop_feedback()
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.proc:
            self.proc.terminate(); self.proc.wait()
            self.proc = None

def backend(bus):
    return CallAudiod(bus) if on_bus(bus, CallAudiod.NAME, start=True) else Ports()
