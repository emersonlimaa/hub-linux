import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

import {Extension, InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';

import {AuraManager} from './aura.js';
import {BarManager} from './bar.js';
import {ClipboardBridge} from './clipboard.js';
import {ScreenCorners} from './corners.js';
import {FolderManager} from './folders.js';
import {PanelStyler} from './panel.js';
import {ScreenCastScanout} from './screencast.js';
import {WidgetManager} from './widgets.js';
import {WindowArranger} from './windows.js';

const BUS_PATH = '/io/github/emersonlimaa/MyLinux';
const BUS_INTERFACE = `
<node>
  <interface name="io.github.emersonlimaa.MyLinux">
    <method name="ShowFolder">
      <arg type="s" direction="in" name="id"/>
    </method>
    <method name="GetWidgetSizes">
      <arg type="s" direction="out" name="sizes"/>
    </method>
    <method name="ArrangeWindows">
      <arg type="s" direction="in" name="layout"/>
      <arg type="s" direction="out" name="result"/>
    </method>
    <method name="ListWindows">
      <arg type="s" direction="out" name="windows"/>
    </method>
    <method name="GetClipboard">
      <arg type="s" direction="in" name="mimetype"/>
      <arg type="ay" direction="out" name="data"/>
    </method>
    <method name="SetClipboard">
      <arg type="s" direction="in" name="mimetype"/>
      <arg type="ay" direction="in" name="data"/>
    </method>
    <signal name="ClipboardChanged">
      <arg type="as" name="mimetypes"/>
    </signal>
    <property name="Version" type="u" access="read"/>
  </interface>
</node>`;

export default class MyLinuxExtension extends Extension {
    enable() {
        this._settings = this.getSettings();
        this._injections = new InjectionManager();

        this._folders = new FolderManager(this._settings, this._injections);
        this._widgets = new WidgetManager(this._settings);
        this._panel = new PanelStyler(this._settings);
        this._bar = new BarManager(this._settings);
        this._corners = new ScreenCorners(this._settings);
        this._windows = new WindowArranger();
        this._aura = new AuraManager();
        this._screencast = new ScreenCastScanout();

        this._dbus = Gio.DBusExportedObject.wrapJSObject(BUS_INTERFACE, this);
        this._dbus.export(Gio.DBus.session, BUS_PATH);
        this._clipboard = new ClipboardBridge(mimeTypes => this._emitClipboardChanged(mimeTypes));
    }

    disable() {
        this._clipboard.destroy();
        this._dbus.unexport();
        for (const part of [this._screencast, this._aura, this._windows, this._corners, this._bar, this._panel,
            this._widgets, this._folders])
            part.destroy();
        this._injections.clear();

        this._clipboard = this._dbus = this._screencast = this._aura = this._windows = null;
        this._corners = this._bar = this._panel = this._widgets = this._folders = null;
        this._injections = this._settings = null;
    }

    _emitClipboardChanged(mimeTypes) {
        this._dbus?.emit_signal('ClipboardChanged', new GLib.Variant('(as)', [mimeTypes]));
    }

    ShowFolder(id) {
        this._folders.show(id);
    }

    GetWidgetSizes() {
        return JSON.stringify(this._widgets.sizes());
    }

    ArrangeWindows(layout) {
        return JSON.stringify(this._windows.arrange(JSON.parse(layout)));
    }

    ListWindows() {
        return JSON.stringify(this._windows.list());
    }

    GetClipboardAsync([mimetype], invocation) {
        this._clipboard.read(mimetype, data => {
            invocation.return_value(new GLib.Variant('(ay)', [data]));
        });
    }

    SetClipboard(mimetype, data) {
        this._clipboard.write(mimetype, data);
    }

    get Version() {
        return this.metadata.version;
    }
}
