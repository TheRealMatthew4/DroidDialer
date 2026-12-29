"""What is kept on disk: call history, contacts, settings and blocked numbers. All of it in one private folder."""
import json, os, re, time
from . import data_dir, numbers

PREFS = {"ringtone": "", "keypad_tones": True, "block_unknown": False, "block_others": False, "sort_last": False,
         "last_first": False, "voicemail_number": "", "proximity": True,
         "responses": ["Can't talk now. What's up?", "I'll call you right back.", "I'll call you later.",
                       "Can't talk now. Call me later?"]}

def load(name, empty):
    try:
        with open(os.path.join(data_dir(), name)) as f:
            d = json.load(f)
        return d if isinstance(d, type(empty)) else empty
    except FileNotFoundError:
        return empty
    except (OSError, ValueError) as e:
        print("cannot read %s: %s" % (name, e), flush=True)
        try:                                            # keep the damaged file, do not write over it
            os.replace(os.path.join(data_dir(), name), os.path.join(data_dir(), name + ".damaged"))
        except OSError:
            pass
        return empty

def save(name, data):
    os.makedirs(data_dir(), mode=0o700, exist_ok=True)
    path = os.path.join(data_dir(), name)
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
        f.flush(); os.fsync(f.fileno())
    os.replace(path + ".new", path)

class Settings:
    def __init__(self):
        self.d = load("settings.json", {})

    def prefs(self):
        return dict(PREFS, **{k: v for k, v in self.d.get("prefs", {}).items() if k in PREFS})

    def set(self, name, value):
        if name not in PREFS or type(value) is not type(PREFS[name]):
            return False
        self.d.setdefault("prefs", {})[name] = value
        save("settings.json", self.d)
        return True

    def remember(self, **kw):
        self.d.update(kw)
        save("settings.json", self.d)

    def blocked(self):
        return list(self.d.get("blocked", []))

    def block(self, number, on):
        kept = [b for b in self.blocked() if not numbers.same(b, number) and b != number]
        self.remember(blocked=kept + ([number] if on else []))

    def unwanted(self, number, known):
        """Should this caller be turned away? Not for two days after an emergency call, so they can ring back."""
        if 0 <= time.time() - self.d.get("emergency", 0) < 172800:
            return False
        p = self.prefs()
        if not number:
            return p["block_unknown"] or p["block_others"]
        return any(numbers.same(b, number) for b in self.blocked()) or (p["block_others"] and not known)

class History:
    """One entry per finished call: number, way (out, in, missed, blocked), start, length."""
    def __init__(self):
        self.all = load("calls.json", [])

    def add(self, number, way, start, length):
        self.all.append({"number": number or "Unknown", "way": way, "time": int(start), "length": int(length),
                         "new": way == "missed"})
        del self.all[:-500]
        self.write()

    def seen(self):
        if any(c.get("new") for c in self.all):
            for c in self.all:
                c["new"] = False
            self.write()

    def delete(self, times=None):
        self.all = [] if times is None else [c for c in self.all if c["time"] not in times]
        self.write()

    def write(self):
        save("calls.json", self.all)

class Contacts:
    """The app's own contacts, together with those of the desktop's address book, which are only read."""
    def __init__(self):
        self.own = load("contacts.json", [])
        self.stars = load("stars.json", [])
        self.desktop = []

    @property
    def all(self):
        return [dict(c, favorite=c["id"] in self.stars) for c in self.own + self.desktop]

    def name(self, number):
        return next((c["name"] for c in self.own + self.desktop if numbers.same(c["number"], number)), "")

    def put(self, cid, name, number):
        name, number = " ".join(str(name).split())[:60], numbers.clean(number)[:24]
        if not name or not number:
            return False
        old = next((c for c in self.own if c["id"] == cid), None)
        if old:
            old.update(name=name, number=number)
        else:
            new = max([c["id"] for c in self.own], default=0) + 1
            self.own.append({"id": new, "name": name, "number": number})
        save("contacts.json", self.own)
        return True

    def delete(self, cid):
        self.own = [c for c in self.own if c["id"] != cid]
        save("contacts.json", self.own)
        self.star(cid, False)

    def star(self, cid, on):
        self.stars = [s for s in self.stars if s != cid] + ([cid] if on else [])
        save("stars.json", self.stars)

    def bring_in(self, text):
        """Add the people in a vCard file. Returns how many were new."""
        n = 0
        for name, number in vcards(text):
            if not any(c["name"] == name and numbers.same(c["number"], number) for c in self.own):
                n += self.put(None, name, number)
        return n

def vcards(text):
    """(name, number) for each number in a vCard file, versions 2.1 to 4.0."""
    import quopri
    text = re.sub(r"\r\n?", "\n", text)
    lines = []
    for line in text.split("\n"):
        if line[:1] in (" ", "\t") and lines:           # a long line goes on
            lines[-1] += line[1:]
        elif lines and lines[-1].endswith("=") and "QUOTED-PRINTABLE" in lines[-1].split(":")[0].upper():
            lines[-1] = lines[-1][:-1] + line
        else:
            lines.append(line)
    out, name, plain, tels = [], "", "", []
    for line in lines:
        head, _, value = line.partition(":")
        what = head.split(";")[0].split(".")[-1].upper()
        if "QUOTED-PRINTABLE" in head.upper():
            value = quopri.decodestring(value.encode()).decode("utf-8", "replace")
        value = value.strip()
        if what == "BEGIN":
            name, plain, tels = "", "", []
        elif what == "FN":
            name = re.sub(r"\\(.)", r"\1", value)
        elif what == "N":
            p = [re.sub(r"\\(.)", r"\1", x).strip() for x in re.split(r"(?<!\\);", value)] + ["", ""]
            plain = (p[1] + " " + p[0]).strip()
        elif what == "TEL":
            tels.append(re.sub(r"^tel:", "", value).split(";")[0])
        elif what == "END":
            out += [(name or plain, numbers.clean(t)) for t in tels if (name or plain) and re.search(r"\d", t)]
    return out
