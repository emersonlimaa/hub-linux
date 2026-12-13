from __future__ import annotations

import json
import logging
import threading

from gi.repository import Gio, GLib

from mylinux.smarthome.providers.base import ACTIONS, SmartHomeError

log = logging.getLogger("mylinux")

BUS_NAME = "io.github.emersonlimaa.MyLinux.SmartHome"
OBJECT_PATH = "/io/github/emersonlimaa/MyLinux/SmartHome"
INTERVAL_S = 120
UNAVAILABLE = "O MyLinux não conseguiu falar com os dispositivos agora"

XML = f"""
<node>
  <interface name="{BUS_NAME}">
    <method name="List">
      <arg type="b" name="fresh" direction="in"/>
      <arg type="s" name="json" direction="out"/>
    </method>
    <method name="Control">
      <arg type="s" name="id" direction="in"/>
      <arg type="s" name="action" direction="in"/>
      <arg type="s" name="value" direction="in"/>
      <arg type="s" name="json" direction="out"/>
    </method>
    <signal name="Changed">
      <arg type="s" name="json"/>
    </signal>
  </interface>
</node>
"""


def respond(smarthome, method: str, args: tuple) -> dict:
    try:
        if method == "List":
            return smarthome.list(fresh=bool(args[0]))
        if method == "Control":
            ident, action, value = args
            if action not in ACTIONS:
                return {"error": f"ação desconhecida: {action}"}
            return {"item": smarthome.control(ident, action, value or None)}
        return {"error": f"método desconhecido: {method}"}
    except SmartHomeError as exc:
        return {"error": str(exc)}
    except Exception as exc:  # noqa: BLE001
        log.error("smarthome bar: %s: %s", method, exc)
        return {"error": UNAVAILABLE}


class SmartHomePanel:
    def __init__(self, smarthome=None, module_enabled=None) -> None:
        self._smarthome = smarthome
        self._module_enabled = module_enabled
        self._connection: Gio.DBusConnection | None = None
        self._owner = 0

    @property
    def smarthome(self):
        if self._smarthome is None:
            from mylinux.smarthome.registry import shared

            self._smarthome = shared()
        return self._smarthome

    def _is_module_enabled(self) -> bool:
        if self._module_enabled is not None:
            return self._module_enabled()
        from mylinux.bar import model

        return model.enabled("smarthome")

    def start(self, connection: Gio.DBusConnection | None = None) -> None:
        if connection is not None:
            self._acquired(connection, BUS_NAME)
            return
        self._owner = Gio.bus_own_name(Gio.BusType.SESSION, BUS_NAME, Gio.BusNameOwnerFlags.NONE,
                                       self._acquired, None, None)

    def _acquired(self, connection: Gio.DBusConnection, _name: str) -> None:
        if self._connection is not None:
            return
        self._connection = connection
        info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
        connection.register_object(OBJECT_PATH, info, self._call, None, None)
        GLib.timeout_add_seconds(INTERVAL_S, self._periodic)

    def _call(self, _connection, _sender, _path, _interface, method, parameters, invocation) -> None:
        args = tuple(parameters.unpack())

        def work() -> None:
            reply = respond(self.smarthome, method, args)
            text = json.dumps(reply, ensure_ascii=False)

            def give_back() -> bool:
                invocation.return_value(GLib.Variant("(s)", (text,)))
                return GLib.SOURCE_REMOVE

            GLib.idle_add(give_back)
            if method == "Control" and "item" in reply:
                self._notify(fresh=False)

        threading.Thread(target=work, name=f"smarthome-{method}", daemon=True).start()

    def _notify(self, fresh: bool) -> None:
        text = json.dumps(respond(self.smarthome, "List", (fresh,)), ensure_ascii=False)

        def emit() -> bool:
            if self._connection is not None:
                self._connection.emit_signal(None, OBJECT_PATH, BUS_NAME, "Changed", GLib.Variant("(s)", (text,)))
            return GLib.SOURCE_REMOVE

        GLib.idle_add(emit)

    def _periodic(self) -> bool:
        try:
            if self._is_module_enabled() and self.smarthome.is_linked():
                threading.Thread(target=self._notify, args=(False,), name="smarthome-periodic", daemon=True).start()
        except Exception as exc:  # noqa: BLE001
            log.error("smarthome bar: %s", exc)
        return GLib.SOURCE_CONTINUE
