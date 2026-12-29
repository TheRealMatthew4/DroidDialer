"""Stand-ins for ModemManager, feedbackd, the notification service, the proximity sensor and logind on private buses.
They follow the published D-Bus interfaces and the way a GSM modem treats several calls."""
import os, sys
from gi.repository import Gio, GLib

MM = "org.freedesktop.ModemManager1"
XML = """<node>
<interface name="org.freedesktop.DBus.ObjectManager">
 <method name="GetManagedObjects"><arg type="a{oa{sa{sv}}}" direction="out"/></method>
 <signal name="InterfacesAdded"><arg type="o"/><arg type="a{sa{sv}}"/></signal>
 <signal name="InterfacesRemoved"><arg type="o"/><arg type="as"/></signal></interface>
<interface name="org.freedesktop.ModemManager1.Modem">
 <method name="Enable"><arg type="b" direction="in"/></method>
 <property name="State" type="i" access="read"/><property name="OwnNumbers" type="as" access="read"/>
 <property name="Sim" type="o" access="read"/></interface>
<interface name="org.freedesktop.ModemManager1.Sim"><property name="EmergencyNumbers" type="as" access="read"/></interface>
<interface name="org.freedesktop.ModemManager1.Modem.Voice">
 <method name="ListCalls"><arg type="ao" direction="out"/></method>
 <method name="DeleteCall"><arg type="o" direction="in"/></method>
 <method name="CreateCall"><arg type="a{sv}" direction="in"/><arg type="o" direction="out"/></method>
 <method name="HoldAndAccept"/><method name="HangupAndAccept"/><method name="HangupAll"/>
 <signal name="CallAdded"><arg type="o"/></signal><signal name="CallDeleted"><arg type="o"/></signal>
 <property name="Calls" type="ao" access="read"/><property name="EmergencyOnly" type="b" access="read"/></interface>
<interface name="org.freedesktop.ModemManager1.Modem.Messaging">
 <method name="Create"><arg type="a{sv}" direction="in"/><arg type="o" direction="out"/></method></interface>
<interface name="org.freedesktop.ModemManager1.Sms"><method name="Send"/></interface>
<interface name="org.freedesktop.ModemManager1.Call">
 <method name="Start"/><method name="Accept"/><method name="Hangup"/><method name="JoinMultiparty"/>
 <method name="SendDtmf"><arg type="s" direction="in"/></method>
 <signal name="StateChanged"><arg type="i"/><arg type="i"/><arg type="u"/></signal>
 <property name="State" type="i" access="read"/><property name="Direction" type="i" access="read"/>
 <property name="Number" type="s" access="read"/><property name="Multiparty" type="b" access="read"/></interface>
<interface name="org.sigxcpu.Feedback">
 <method name="TriggerFeedback"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="a{sv}" direction="in"/>
  <arg type="i" direction="in"/><arg type="u" direction="out"/></method>
 <method name="EndFeedback"><arg type="u" direction="in"/></method></interface>
<interface name="org.freedesktop.Notifications">
 <method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
  <arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/><arg type="a{sv}" direction="in"/>
  <arg type="i" direction="in"/><arg type="u" direction="out"/></method>
 <method name="CloseNotification"><arg type="u" direction="in"/></method>
 <signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal></interface>
<interface name="net.hadess.SensorProxy"><method name="ClaimProximity"/><method name="ReleaseProximity"/>
 <property name="HasProximity" type="b" access="read"/><property name="ProximityNear" type="b" access="read"/></interface>
</node>"""
INFO = {i.name: i for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces}
V = GLib.Variant
DIALING, RINGING_OUT, RINGING_IN, ACTIVE, HELD, WAITING, TERMINATED = 1, 2, 3, 4, 5, 6, 7

class Phone:
    MODEM = "/org/freedesktop/ModemManager1/Modem/0"

    def __init__(self, system, session, state=8):
        self.sys, self.ses, self.calls, self.n, self.log = system, session, {}, 0, []
        self.modem = {"State": V("i", state), "OwnNumbers": V("as", ["+15555550100"]),
                      "Sim": V("o", "/org/freedesktop/ModemManager1/SIM/0")}
        self.sim = {"EmergencyNumbers": V("as", ["555911"])}
        self.present, self.refuse, self.near = True, "", False
        self.why = "refused by the network"
        self.put(system, "/org/freedesktop/ModemManager1", "org.freedesktop.DBus.ObjectManager")
        for iface in (MM + ".Modem", MM + ".Modem.Voice", MM + ".Modem.Messaging"):
            self.put(system, self.MODEM, iface)
        self.put(system, "/org/freedesktop/ModemManager1/SMS/1", MM + ".Sms")
        self.put(system, "/net/hadess/SensorProxy", "net.hadess.SensorProxy")
        self.put(session, "/org/sigxcpu/Feedback", "org.sigxcpu.Feedback")
        self.put(session, "/org/freedesktop/Notifications", "org.freedesktop.Notifications")
        for bus, name in ((system, MM), (system, "net.hadess.SensorProxy"), (session, "org.sigxcpu.Feedback"),
                          (session, "org.freedesktop.Notifications")):
            Gio.bus_own_name_on_connection(bus, name, 0, None, None)

    def put(self, bus, path, iface):
        return bus.register_object(path, INFO[iface], self.method, self.prop, None)

    def managed(self):
        m = self.MODEM
        return {m: {MM + ".Modem": self.modem, MM + ".Modem.Voice": {"Calls": V("ao", list(self.calls)),
                    "EmergencyOnly": V("b", False)}}, "/org/freedesktop/ModemManager1/SIM/0": {MM + ".Sim": self.sim}} \
            if self.present else {}

    def prop(self, _c, _s, path, iface, name):
        if iface.endswith(".Call"):
            return self.calls.get(path, {}).get(name) or V("i" if name in ("State", "Direction") else "s", 0 if name in ("State", "Direction") else "")
        return {"HasProximity": V("b", True), "ProximityNear": V("b", self.near)}.get(name) or \
            self.managed().get(path, {}).get(iface, {}).get(name)

    # ---- what the network and the world do
    def changed(self, bus, path, iface, **kw):
        bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged", V("(sa{sv}as)", (iface, kw, [])))

    def modem_state(self, s):
        self.modem["State"] = V("i", s)
        self.changed(self.sys, self.MODEM, MM + ".Modem", State=self.modem["State"])

    def unplug(self, back=False):
        self.present = back
        root = "/org/freedesktop/ModemManager1"
        if back:
            self.sys.emit_signal(None, root, "org.freedesktop.DBus.ObjectManager", "InterfacesAdded",
                                 V("(oa{sa{sv}})", (self.MODEM, self.managed()[self.MODEM])))
        else:
            self.calls = {}
            self.sys.emit_signal(None, root, "org.freedesktop.DBus.ObjectManager", "InterfacesRemoved",
                                 V("(oas)", (self.MODEM, [MM + ".Modem", MM + ".Modem.Voice"])))

    def new(self, number, direction, state):
        self.n += 1
        path = "/org/freedesktop/ModemManager1/Call/%d" % self.n
        self.calls[path] = {"State": V("i", state), "Direction": V("i", direction), "Number": V("s", number),
                            "Multiparty": V("b", False)}
        self.put(self.sys, path, MM + ".Call")
        self.sys.emit_signal(None, self.MODEM, MM + ".Modem.Voice", "CallAdded", V("(o)", (path,)))
        return path

    def ring(self, number):
        busy = any(self.st(p) in (ACTIVE, HELD, DIALING, RINGING_OUT) for p in self.calls)
        return self.new(number, 1, WAITING if busy else RINGING_IN)

    def st(self, path):
        return self.calls[path]["State"].unpack()

    def go(self, path, state):
        old = self.st(path)
        if old != state:
            self.calls[path]["State"] = V("i", state)
            self.changed(self.sys, path, MM + ".Call", State=V("i", state))
            self.sys.emit_signal(None, path, MM + ".Call", "StateChanged", V("(iiu)", (old, state, 0)))

    def named(self, path, number):
        self.calls[path]["Number"] = V("s", number)
        self.changed(self.sys, path, MM + ".Call", Number=V("s", number))

    def ear(self, near):
        self.near = near
        self.changed(self.sys, "/net/hadess/SensorProxy", "net.hadess.SensorProxy", ProximityNear=V("b", near))

    def press(self, ident, action):
        self.ses.emit_signal(None, "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "ActionInvoked",
                             V("(us)", (ident, action)))

    # ---- what the programs ask for
    def method(self, _c, _s, path, iface, name, args, inv):
        a = args.unpack()
        self.log.append((name,) + tuple(a))
        now = lambda *states: [p for p in self.calls if self.st(p) in states]
        out = None
        if self.refuse == name:
            return inv.return_dbus_error(MM + ".Error.Core.Failed", self.why)
        if name == "GetManagedObjects":
            out = V("(a{oa{sa{sv}}})", (self.managed(),))
        elif name == "ListCalls":
            out = V("(ao)", (list(self.calls),))
        elif name == "CreateCall":
            out = V("(o)", (self.new(a[0]["number"], 2, 0),))
        elif name == "DeleteCall":
            if self.calls.pop(a[0], None):
                self.sys.emit_signal(None, self.MODEM, MM + ".Modem.Voice", "CallDeleted", V("(o)", (a[0],)))
        elif name == "Start":
            for p in now(ACTIVE):
                self.go(p, HELD)
            self.go(path, DIALING)
        elif name == "Accept":
            if self.st(path) != RINGING_IN:
                return inv.return_dbus_error(MM + ".Error.Core.WrongState", "not ringing")
            self.go(path, ACTIVE)
        elif name == "Hangup":
            self.go(path, TERMINATED)
        elif name == "HangupAll":
            for p in now(DIALING, RINGING_OUT, ACTIVE, HELD, RINGING_IN):
                self.go(p, TERMINATED)
        elif name in ("HoldAndAccept", "HangupAndAccept"):
            active, following = now(ACTIVE), now(WAITING) or now(HELD)
            for p in active:
                self.go(p, HELD if name == "HoldAndAccept" else TERMINATED)
            for p in following:
                self.go(p, ACTIVE)
        elif name == "JoinMultiparty":
            for p in now(HELD):
                self.go(p, ACTIVE)
        elif name == "Create":
            out = V("(o)", ("/org/freedesktop/ModemManager1/SMS/1",))
        elif name == "Enable":
            self.modem_state(8)
        elif name in ("TriggerFeedback", "Notify"):
            self.n += 1
            out = V("(u)", (a[1] or self.n if name == "Notify" else self.n,))
        inv.return_value(out)
