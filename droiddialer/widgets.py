"""The look and the small building blocks."""
import locale, os, re, time

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango
from .numbers import key, pretty

ICONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
CSS = """
window.msg { background: #0e0f13; color: #e3e2e9; font-family: "Google Sans", Roboto, "Noto Sans", sans-serif; }
.msg button { background: none; border: none; box-shadow: none; outline: none; color: #e3e2e9; padding: 0;
              min-height: 0; min-width: 0; font-weight: normal; }
.head { background: #17191f; min-height: 72px; padding: 0 6px; }
.head.sel { background: #1d2028; }
.title { font-size: 27px; }
.name { font-size: 21px; }
.msg button.icon { min-width: 48px; min-height: 48px; border-radius: 24px; }
.msg button.icon:active { background: rgba(255,255,255,0.12); }
.msg button.card { background: #17191f; border-radius: 24px; padding: 13px 15px 13px 14px; }
.msg button.card.picked { background: #343a4c; }
.avatar { min-width: 56px; min-height: 56px; border-radius: 28px; background: #3e4e5c; color: #fff;
          border: 1px solid #5d6e7e; font-size: 24px; }
.avatar.small { min-width: 44px; min-height: 44px; border-radius: 22px; }
.avatar.tick { background: #b7c6ee; color: #22305a; border-color: #b7c6ee; }
.who { font-size: 19px; }
.snippet { font-size: 17px; color: #c8c7ce; }
.time { font-size: 13px; color: #a9a9b0; }
.unread .who, .unread .snippet { font-weight: bold; color: #e9e8ef; }
.draft .who, .draft .snippet, .draft .time { font-style: italic; color: #a9a9b0; }
.failed { color: #ffb4ab; }
.msg button.fab { background: #435274; border-radius: 20px; padding: 20px 24px; font-size: 17px; color: #dbe2ff; }
.bubble { background: #1d1f26; border-radius: 24px; padding: 11px 18px 9px 18px; }
.bubble.out { background: #435274; }
.bubble.picked { background: #e5ccff; }
.bubble.picked label { color: #4a3a66; }
.body { font-size: 19px; }
.msg button.bare { padding: 0; }
.field { background: #1d1f26; border-radius: 27px; min-height: 54px; padding: 0 20px; font-size: 19px;
         border: none; box-shadow: none; outline: none; color: #e3e2e9; }
.msg button.round { min-width: 50px; min-height: 50px; border-radius: 25px; background: #1d1f26; }
.msg button.send { min-width: 54px; min-height: 54px; border-radius: 27px; background: #b7c6ee; color: #22305a; }
.tray { background: #17191f; }
.msg button.tab { min-width: 64px; min-height: 44px; border-radius: 22px; color: #8d8e96; }
.msg button.tab.on { background: #343a4c; color: #b7c6ee; }
.msg button.shutter { min-width: 66px; min-height: 66px; border-radius: 33px; background: #fff;
                      border: 6px solid #000; outline: 3px solid #fff; }
.msg button.big { min-width: 88px; min-height: 88px; border-radius: 44px; background: #23262e; color: #b7c6ee; }
.msg button.big.rec { background: #b3261e; color: #fff; }
.hint { font-size: 17px; color: #a9a9b0; }
.popup { background: #17191f; border-radius: 18px; padding: 6px 0; }
popover.menu-like > contents { background: #17191f; border-radius: 18px; padding: 6px 0; border: none; }
.msg button.item { padding: 16px 20px; font-size: 18px; min-width: 190px; border-radius: 0; }
.msg button.dim { background: rgba(0,0,0,0.65); border-radius: 0; }
.dialog { background: #1d1f27; border-radius: 28px; padding: 24px; }
.dtitle { font-size: 23px; }
.dtext { font-size: 17px; color: #e3e2e9; }
.msg button.flat { padding: 12px 14px; font-size: 16px; font-weight: bold; color: #b7c6ee; }
.section { font-size: 15px; color: #b7c6ee; }
.row1 { font-size: 18px; }
.row2 { font-size: 15px; color: #a9a9b0; }
.badge { background: #435274; border-radius: 14px; min-width: 44px; min-height: 44px; color: #dbe2ff; }
switch { background: #45474f; border: none; }
switch:checked { background: #56679a; }
switch slider { background: #c4c6d0; }
switch:checked slider { background: #b7c6ee; }
.chip, .msg button.chip { background: #343a4c; border-radius: 18px; padding: 6px 12px; font-size: 17px; }
.msg button.tabtext { padding: 16px; font-size: 16px; color: #a9a9b0; border-bottom: 3px solid transparent;
                      border-radius: 0; }
.msg button.tabtext.on { color: #b7c6ee; border-bottom-color: #b7c6ee; }
.empty { min-width: 110px; min-height: 110px; border-radius: 55px; background: #435274; color: #dbe2ff; }
.viewer { background: #000; }
"""

def clock(t):
    """In the 12 or 24 hour form of the user's language."""
    f = locale.nl_langinfo(locale.T_FMT)
    twelve = any(x in f for x in ("%r", "%I", "%l", "%p"))
    return time.strftime("%I:%M %p", time.localtime(t)).lstrip("0") if twelve else time.strftime("%H:%M", time.localtime(t))

def stamp(t):
    now, then = time.localtime(), time.localtime(t)
    if time.time() - t < 60:
        return "Just now"
    if now[:3] == then[:3]:
        return clock(t)
    if time.time() - t < 6 * 86400:
        return time.strftime("%a ", then) + clock(t)
    return time.strftime("%b %d", then).replace(" 0", " ")

def icon(name, px=24):
    i = Gtk.Image.new_from_icon_name("md-%s-symbolic" % name)
    i.set_pixel_size(px)
    return i

def label(text, cls=None, **kw):
    kw.setdefault("xalign", 0)
    if kw.get("wrap"):                                  # one long word must not make the window wider than the screen
        kw.setdefault("wrap_mode", Pango.WrapMode.WORD_CHAR)
        kw.setdefault("natural_wrap_mode", Gtk.NaturalWrapMode.WORD)
    w = Gtk.Label(label=text, **kw)
    for c in (cls or "").split():
        w.add_css_class(c)
    return w

def button(child, cb, cls="", **kw):
    b = Gtk.Button(child=child, focusable=False, **kw)
    for c in cls.split():
        b.add_css_class(c)
    if cb:
        b.connect("clicked", lambda _b: cb())
    return b

def ibutton(name, cb, cls="icon", px=24, **kw):
    kw.setdefault("valign", Gtk.Align.CENTER)
    return button(icon(name, px), cb, cls, **kw)

def box(*children, v=False, spacing=0, cls="", **kw):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if v else Gtk.Orientation.HORIZONTAL, spacing=spacing, **kw)
    for c in cls.split():
        b.add_css_class(c)
    for c in children:
        b.append(c)
    return b

def clear(w):
    while w.get_first_child():
        w.remove(w.get_first_child())

def held(widget, cb):
    g = Gtk.GestureLongPress(propagation_phase=Gtk.PropagationPhase.CAPTURE)
    def pressed(g, _x, _y):
        g.set_state(Gtk.EventSequenceState.CLAIMED)
        cb()
    g.connect("pressed", pressed)
    widget.add_controller(g)

def scroller(child):
    return Gtk.ScrolledWindow(vexpand=True, child=child, hscrollbar_policy=Gtk.PolicyType.NEVER)

def avatar(name="", small=False, ticked=False, group=False):
    if ticked:
        inner = icon("check", 28)
    elif name and name[0].isalpha():
        inner = Gtk.Label(label=name[0].upper())
    else:
        inner = icon("group" if group else "person", 26 if small else 32)
    inner.set_hexpand(True)
    return box(inner, cls="avatar" + (" small" if small else "") + (" tick" if ticked else ""),
               valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER, hexpand=False)

class Base(Gtk.ApplicationWindow):
    """Headers, menus, dialogs and rows."""
    def header(self, *children, title=None, back=True):
        h = box(cls="head")
        if back:
            h.append(ibutton("arrow_back", self.back))
        if title is not None:
            h.append(label(title, "title" if not back else "name", hexpand=True, ellipsize=Pango.EllipsizeMode.END,
                           margin_start=20 if not back else 14))
        for c in children:
            h.append(c)
        return h

    def menu(self, items):
        b = ibutton("more_vert", None)
        pop = Gtk.Popover(has_arrow=False, position=Gtk.PositionType.BOTTOM)
        pop.add_css_class("menu-like")
        col = box(v=True)
        for text, cb in items:
            col.append(button(label(text), lambda cb=cb: (pop.popdown(), cb()), "item"))
        pop.set_child(col)
        pop.set_parent(b)
        b.connect("clicked", lambda _b: pop.popup())
        b.connect("unrealize", lambda _b: pop.unparent())
        return b

    def dialog(self, title, content, actions=()):
        self.close_dialog()
        card = box(v=True, spacing=14, cls="dialog", valign=Gtk.Align.CENTER, margin_start=20, margin_end=20)
        card.append(label(title, "dtitle", wrap=True))
        card.append(label(content, "dtext", wrap=True, max_width_chars=36) if isinstance(content, str) else content)
        if actions:
            row = box(spacing=6, halign=Gtk.Align.END)
            for text, cb in actions:
                row.append(button(label(text), lambda cb=cb: (self.close_dialog(), cb and cb()), "flat"))
            card.append(row)
        shade = button(None, self.close_dialog, "dim")
        layer = Gtk.Overlay(child=shade)
        layer.add_overlay(card)
        self.dialog_layer = layer
        self.root.add_overlay(layer)

    def close_dialog(self):
        if self.dialog_layer:
            self.root.remove_overlay(self.dialog_layer)
            self.dialog_layer = None

    def person_row(self, title, sub, cb, lead=None):
        words = box(label(title, "row1", ellipsize=Pango.EllipsizeMode.END), v=True, valign=Gtk.Align.CENTER, hexpand=True)
        if sub:
            words.append(label(sub, "row2"))
        return button(box(lead or avatar(title, small=True), words, spacing=16), cb, "card")

    def setting(self, ic, title, sub="", switch=None, cb=None):
        words = box(label(title, "row1", wrap=True), v=True, hexpand=True, valign=Gtk.Align.CENTER, spacing=2)
        if sub:
            words.append(label(sub, "row2", wrap=True, max_width_chars=30))
        row = box(spacing=18)
        if ic:
            row.append(box(icon(ic, 22), cls="badge", valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER, hexpand=False))
            row.get_first_child().get_first_child().set_hexpand(True)
        row.append(words)
        if switch is not None:
            s = Gtk.Switch(active=switch[0], valign=Gtk.Align.CENTER, can_target=False, focusable=False)
            row.append(s)
            cb = lambda: switch[1](not switch[0])
        return button(row, cb, "card")

    def sw(self, name):
        return (bool(self.prefs.get(name)), lambda v: self.send(cmd="pref", name=name, value=v))

    def info_page(self, page, title, *rows, menu=None):
        clear(page)
        page.append(self.header(*([menu] if menu else []), title=title))
        col = box(v=True, spacing=5, margin_start=15, margin_end=15, margin_top=12, margin_bottom=20)
        for r in rows:
            col.append(label(r, "section", margin_top=14, margin_bottom=6, margin_start=6) if isinstance(r, str) else r)
        page.append(scroller(col))
