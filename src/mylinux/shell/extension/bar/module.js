import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Pango from 'gi://Pango';
import St from 'gi://St';

import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {readFile} from '../desk/base.js';

export function cacheFile(name) {
    return GLib.build_filenamev([GLib.get_user_cache_dir(), 'mylinux', name]);
}

export function parseJson(text) {
    try {
        return JSON.parse(text);
    } catch {
        return null;
    }
}

export function readJsonFile(path) {
    return parseJson(readFile(path));
}

export function nowSeconds() {
    return GLib.get_real_time() / 1e6;
}

export function formatSpeed(bytesPerSecond) {
    if (bytesPerSecond >= 1e6)
        return `${(bytesPerSecond / 1e6).toFixed(1).replace('.', ',')} MB/s`;
    return `${Math.round(bytesPerSecond / 1e3)} kB/s`;
}

export function onPress(button, callback) {
    button.connect('button-press-event', () => {
        callback();
        return Clutter.EVENT_STOP;
    });
    button.connect('touch-event', (_actor, event) => {
        if (event.type() === Clutter.EventType.TOUCH_BEGIN)
            callback();
        return Clutter.EVENT_STOP;
    });
}

export class BarModule {
    constructor(config, context, {menu = true} = {}) {
        this.config = config;
        this.options = config.options ?? {};
        this.context = context;
        this.button = new PanelMenu.Button(0.5, `MyLinux: ${config.type}`, !menu);
        this.box = new St.BoxLayout({style_class: 'mylinux-bar-module'});
        this.button.add_child(this.box);
        this._timers = [];
        this._widgets = [];
        this._fileMonitors = [];
    }

    icon(name) {
        const icon = new St.Icon({icon_name: name, style_class: 'system-status-icon'});
        this.box.add_child(icon);
        return icon;
    }

    label(text = '', styleClass = 'mylinux-bar-label', ellipsize = false) {
        const label = new St.Label({text, style_class: styleClass, y_align: Clutter.ActorAlign.CENTER});
        label.clutter_text.ellipsize = ellipsize ? Pango.EllipsizeMode.END : Pango.EllipsizeMode.NONE;
        this.box.add_child(label);
        return label;
    }

    embed(Type, config) {
        const widget = new Type({id: `bar-${this.config.type}`, style: 'menu', scale: 1, ...config}, this.context);
        const item = new PopupMenu.PopupBaseMenuItem({reactive: false, can_focus: false, style_class: 'mylinux-bar-popup'});
        item.add_child(widget.actor);
        this.button.menu.addMenuItem(item);
        this._widgets.push(widget);
        return widget;
    }

    every(seconds, callback) {
        callback();
        this._timers.push(GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, seconds, () => {
            callback();
            return GLib.SOURCE_CONTINUE;
        }));
    }

    watchFile(path, callback) {
        const monitor = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, null);
        monitor.connect('changed', () => callback());
        this._fileMonitors.push(monitor);
    }

    destroy() {
        this._fileMonitors.forEach(monitor => monitor.cancel());
        this._fileMonitors = [];
        this._timers.forEach(id => GLib.source_remove(id));
        this._timers = [];
        this._widgets.forEach(w => w.destroy());
        this._widgets = [];
        this.button.destroy();
    }
}
