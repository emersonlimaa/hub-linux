import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import St from 'gi://St';

import {openAppPage} from '../app.js';
import {BarModule, parseJson} from './module.js';
import {Debouncer, ServiceProxy, popoverHeader, popoverItem, roundButton, wrappedLabel} from './popover.js';
import {ClimateCard, DeviceTile, degrees} from './smarthome-views.js';

const BUS_NAME = 'io.github.emersonlimaa.MyLinux.SmartHome';
const OBJECT_PATH = '/io/github/emersonlimaa/MyLinux/SmartHome';
const SmartHomeProxy = Gio.DBusProxy.makeProxyWrapper(`
<node>
  <interface name="${BUS_NAME}">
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
</node>`);

const KIND_ORDER = {AIR_CONDITIONER: 0, THERMOSTAT: 0, LIGHT: 1, SMARTPLUG: 2, SWITCH: 2};
const LAST_KIND_ORDER = 3;
const NO_REPLY = 'O serviço do MyLinux não respondeu';
const SERVICE_OFF = 'O serviço do MyLinux está desligado';

function isReachable(device) {
    return device.reachable !== false;
}

function hasClimateControl(device) {
    return Boolean(device.capabilities?.temperature && device.temperature);
}

function byKindThenName(a, b) {
    return (KIND_ORDER[a.type] ?? LAST_KIND_ORDER) - (KIND_ORDER[b.type] ?? LAST_KIND_ORDER) ||
        String(a.name).localeCompare(String(b.name));
}

function deviceShape(device) {
    const modes = Array.isArray(device.modes) ? device.modes : [];
    return [device.id, device.type, device.name, isReachable(device), hasClimateControl(device),
        Boolean(device.capabilities?.brightness),
        modes.map(m => [m.id, m.name, (Array.isArray(m.options) ? m.options : []).map(o => [o.id, o.name])])];
}

function summaryText(devices) {
    const parts = [];
    for (const device of devices.filter(isReachable)) {
        const target = device.temperature?.target;
        if (device.on && target !== null && target !== undefined)
            parts.push(degrees(target));
    }
    const lights = devices.filter(d => d.type === 'LIGHT' && d.on && isReachable(d)).length;
    if (lights)
        parts.push(lights === 1 ? '1 luz' : `${lights} luzes`);
    return parts.join(' · ');
}

export class SmartHomeModule extends BarModule {
    constructor(config, context) {
        super(config, context);
        this.icon('go-home-symbolic');
        this._label = this.label('', 'mylinux-bar-label mylinux-bar-numbers');
        this._label.visible = false;
        this._data = null;
        this._serviceRunning = false;
        this._error = null;
        this._touched = false;
        this._dirty = false;
        this._debouncer = new Debouncer();
        this._item = popoverItem(this.button);
        this._buildPanel();
        this.button.menu.connect('open-state-changed', (_menu, open) => this._menuToggled(open));
        this._service = new ServiceProxy(SmartHomeProxy, BUS_NAME, OBJECT_PATH, {
            onChanged: json => this._receive(json),
            onOwnerChanged: () => this._ownerChanged(),
        });
    }

    touched() {
        this._touched = true;
    }

    debounce(key, ms, callback) {
        this._debouncer.run(key, ms, callback);
    }

    colorChoices() {
        return {colors: this._data?.colors ?? [], whites: this._data?.whites ?? []};
    }

    refreshSummary() {
        const summary = summaryText(this._devices());
        const text = this.options.summary !== false ? summary : '';
        this._label.text = text;
        this._label.visible = text !== '';
        this.button.accessible_name = text ? `Casa: ${text}` : 'Casa';
        if (this._header)
            this._header.subtitle.text = this._subtitle(summary);
    }

    control(device, action, value, undo) {
        if (!this._service.running) {
            undo?.();
            this._showError(SERVICE_OFF);
            return;
        }
        this._service.proxy.ControlRemote(device.id, action, value, (result, error) => {
            if (this._destroyed)
                return;
            const reply = error ? null : parseJson(result[0]);
            if (!reply?.item) {
                this._error = reply?.error ?? NO_REPLY;
                undo?.();
                this._showError(this._error);
                return;
            }
            this._error = null;
            this._showError(null);
            this._replaceDevice(reply.item);
            this._lastJson = null;
            this.refreshSummary();
            if (this.button.menu.isOpen)
                this._dirty = true;
            else
                this._apply();
        });
    }

    _menuToggled(open) {
        if (open) {
            this._touched = false;
            this._error = null;
            this._requestList(false);
        } else if (this._dirty) {
            this._dirty = false;
            this._buildPanel();
        }
    }

    _ownerChanged() {
        this._serviceRunning = this._service.running;
        if (this._serviceRunning)
            this._requestList(false);
        else
            this._apply();
    }

    _requestList(fresh) {
        if (!this._serviceRunning || this._requesting)
            return;
        this._requesting = true;
        this._service.proxy.ListRemote(fresh, (result, error) => {
            this._requesting = false;
            if (this._destroyed)
                return;
            if (error) {
                this._error = NO_REPLY;
                this._apply();
                return;
            }
            this._receive(result[0]);
        });
    }

    _receive(json) {
        if (json === this._lastJson)
            return;
        const data = parseJson(json);
        if (!data)
            return;
        this._data = data;
        this._lastJson = json;
        this._apply();
    }

    _replaceDevice(item) {
        const devices = this._data?.devices;
        const index = Array.isArray(devices) ? devices.findIndex(d => d.id === item.id) : -1;
        if (index >= 0)
            devices[index] = item;
    }

    _devices() {
        return Array.isArray(this._data?.devices) ? this._data.devices : [];
    }

    _isReady() {
        return this._serviceRunning && Boolean(this._data?.account?.linked);
    }

    _structure() {
        return JSON.stringify([[this._serviceRunning, Boolean(this._data), this._isReady()], this._devices().map(deviceShape)]);
    }

    _apply() {
        this.refreshSummary();
        if (this.button.menu.isOpen && this._touched) {
            this._dirty = true;
            return;
        }
        if (this._panel && this._structure() === this._shownStructure) {
            this._showError(this._error || this._data?.error);
            for (const device of this._devices())
                this._views.get(device.id)?.update(device);
            return;
        }
        this._buildPanel();
    }

    _subtitle(summary) {
        if (!this._serviceRunning)
            return SERVICE_OFF;
        if (!this._data)
            return 'Lendo a Casa…';
        if (!this._data.account?.linked)
            return 'Adicione um dispositivo pela página Casa do MyLinux';
        return summary ? `Ligado agora: ${summary}` : 'Tudo desligado';
    }

    _showError(text) {
        if (!this._errorLabel)
            return;
        this._errorLabel.text = text || '';
        this._errorLabel.visible = Boolean(text);
    }

    _settingsButton() {
        const button = roundButton('emblem-system-symbolic', 'Abrir a Casa no MyLinux');
        button.connect('clicked', () => {
            this.button.menu.close();
            openAppPage('smarthome');
        });
        return button;
    }

    _buildPanel() {
        this._item.remove_all_children();
        this._views = new Map();
        this._shownStructure = this._structure();
        this._panel = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-popover', x_expand: true,
            name: 'mylinux-smarthome-popover'});
        this._item.add_child(this._panel);

        this._header = popoverHeader('go-home-symbolic', 'Casa', this._settingsButton());
        this._header.subtitle.text = this._subtitle(summaryText(this._devices()));
        this._panel.add_child(this._header.actor);
        this._errorLabel = wrappedLabel('mylinux-popover-error', {visible: false});
        this._panel.add_child(this._errorLabel);
        this._showError(this._error || this._data?.error);
        if (this._isReady())
            this._addDevices();
    }

    _addView(view) {
        this._views.set(view.id, view);
        return view.actor;
    }

    _addDevices() {
        const devices = this._devices();
        const reachable = devices.filter(isReachable);
        for (const device of reachable.filter(hasClimateControl))
            this._panel.add_child(this._addView(new ClimateCard(device, this)));

        const tiles = reachable.filter(d => !hasClimateControl(d)).sort(byKindThenName);
        if (tiles.length)
            this._panel.add_child(this._tileGrid(tiles));

        const unresponsive = devices.filter(d => !isReachable(d)).map(d => d.name);
        if (unresponsive.length)
            this._panel.add_child(wrappedLabel('mylinux-smarthome-unresponsive', {text: `Sem resposta: ${unresponsive.join(', ')}`}));
    }

    _tileGrid(devices) {
        const layout = new Clutter.GridLayout({column_spacing: 10, row_spacing: 10, column_homogeneous: true});
        const grid = new St.Widget({layout_manager: layout, style_class: 'mylinux-smarthome-grid', x_expand: true});
        devices.forEach((device, i) => layout.attach(this._addView(new DeviceTile(device, this)), i % 2, Math.floor(i / 2), 1, 1));
        return grid;
    }

    destroy() {
        this._destroyed = true;
        this._debouncer.clear();
        this._service.destroy();
        super.destroy();
    }
}
