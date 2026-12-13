import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as Slider from 'resource:///org/gnome/shell/ui/slider.js';

export function roundButton(iconName, accessibleName, {iconSize = 16, large = false} = {}) {
    return new St.Button({
        style_class: large ? 'mylinux-popover-round large' : 'mylinux-popover-round',
        can_focus: true,
        y_align: Clutter.ActorAlign.CENTER,
        child: new St.Icon({icon_name: iconName, icon_size: iconSize}),
        accessible_name: accessibleName,
    });
}

export function pillButton(text, {toggle = false} = {}) {
    return new St.Button({style_class: 'mylinux-popover-pill', label: text, toggle_mode: toggle, can_focus: true, x_expand: true});
}

export function popoverSlider(value, accessibleName) {
    const slider = new Slider.Slider(value);
    slider.add_style_class_name('mylinux-popover-slider');
    slider.accessible_name = accessibleName;
    return slider;
}

export function wrappedLabel(styleClass, extra = {}) {
    const label = new St.Label({style_class: styleClass, ...extra});
    label.clutter_text.line_wrap = true;
    return label;
}

export function popoverItem(button) {
    const item = new PopupMenu.PopupBaseMenuItem({reactive: false, can_focus: false, style_class: 'mylinux-popover-item'});
    item.remove_style_class_name('popup-inactive-menu-item');
    button.menu.addMenuItem(item);
    button.menu.box.add_style_class_name('mylinux-popover-menu');
    return item;
}

export function popoverHeader(iconName, title, action) {
    const header = new St.BoxLayout({style_class: 'mylinux-popover-header'});
    header.add_child(new St.Bin({style_class: 'mylinux-popover-badge', child: new St.Icon({icon_name: iconName, icon_size: 20})}));
    const texts = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, x_expand: true, y_align: Clutter.ActorAlign.CENTER});
    const titleLabel = new St.Label({text: title, style_class: 'mylinux-popover-title'});
    const subtitleLabel = new St.Label({text: '', style_class: 'mylinux-popover-subtitle'});
    texts.add_child(titleLabel);
    texts.add_child(subtitleLabel);
    header.add_child(texts);
    header.add_child(action);
    return {actor: header, title: titleLabel, subtitle: subtitleLabel};
}

export class Debouncer {
    constructor() {
        this._sources = new Map();
    }

    run(key, ms, callback) {
        const previous = this._sources.get(key);
        if (previous)
            GLib.source_remove(previous);
        this._sources.set(key, GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            this._sources.delete(key);
            callback();
            return GLib.SOURCE_REMOVE;
        }));
    }

    clear() {
        this._sources.forEach(id => GLib.source_remove(id));
        this._sources.clear();
    }
}

export class ServiceProxy {
    constructor(ProxyWrapper, busName, objectPath, {onChanged, onOwnerChanged}) {
        this.proxy = null;
        new ProxyWrapper(Gio.DBus.session, busName, objectPath, (proxy, error) => {
            if (error) {
                console.error(`MyLinux: ${busName}: ${error.message}`);
                return;
            }
            if (this._destroyed)
                return;
            this.proxy = proxy;
            this._signalId = proxy.connectSignal('Changed', (_proxy, _sender, [json]) => onChanged(json));
            this._ownerId = proxy.connect('notify::g-name-owner', () => onOwnerChanged());
            onOwnerChanged();
        }, null, Gio.DBusProxyFlags.DO_NOT_AUTO_START);
    }

    get running() {
        return Boolean(this.proxy?.g_name_owner);
    }

    destroy() {
        this._destroyed = true;
        if (this._signalId)
            this.proxy.disconnectSignal(this._signalId);
        if (this._ownerId)
            this.proxy.disconnect(this._ownerId);
        this.proxy = null;
    }
}
