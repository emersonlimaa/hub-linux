import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {ClockWidget, WorldClockWidget} from './desk/clock.js';
import {Glass} from './desk/glass.js';
import {CalendarWidget, NoteWidget, PhotoWidget, SystemWidget, TextWidget, UserWidget, WeatherWidget} from './desk/info.js';
import {MediaWidget} from './desk/media.js';
import {TimerWidget, TodoWidget} from './desk/tasks.js';
import {interfaceSettings, paletteRoles, readJson} from './settings.js';

const TYPES = {
    clock: ClockWidget,
    worldclock: WorldClockWidget,
    calendar: CalendarWidget,
    note: NoteWidget,
    system: SystemWidget,
    weather: WeatherWidget,
    photo: PhotoWidget,
    text: TextWidget,
    user: UserWidget,
    todo: TodoWidget,
    timer: TimerWidget,
    media: MediaWidget,
};

const DRAG_THRESHOLD = 6;

const WIDGET_STATES = new Map();

export class WidgetManager {
    constructor(settings) {
        this._settings = settings;
        this._widgets = [];
        this._states = WIDGET_STATES;
        this._group = Main.layoutManager._backgroundGroup;
        this._hosts = new Map();
        this._pending = 0;
        this._drag = null;
        this._written = null;
        this._interface = interfaceSettings();
        this._backgroundWatches = new Map();

        this._settings.connectObject(
            'changed::widgets', () => {
                if (this._settings.get_string('widgets') !== this._written)
                    this._rebuild();
            },
            'changed::palette', () => this._rebuild(),
            'changed::widget-prefs', () => this._loadPrefs(),
            this);
        this._interface.connectObject('changed::color-scheme', () => this._rebuild(), this);
        Main.layoutManager.connectObject('monitors-changed', () => this._place(), this);
        this._group.connectObject('child-added', (_group, child) => {
            if (!this._widgets.some(w => w.actor === child))
                this._raise();
        }, this);
        this._retries = [];
        global.display.connectObject('window-created', () => this._retryPlace(), this);

        this._loadPrefs();
        this._rebuild();
        this._retryPlace();
    }

    destroy() {
        for (const [manager, id] of this._backgroundWatches)
            manager.disconnect(id);
        this._backgroundWatches.clear();
        this._settings.disconnectObject(this);
        this._interface.disconnectObject(this);
        Main.layoutManager.disconnectObject(this);
        this._group.disconnectObject(this);
        global.display.disconnectObject(this);
        if (this._pending)
            GLib.source_remove(this._pending);
        this._pending = 0;
        this._retries.forEach(id => GLib.source_remove(id));
        this._retries = [];
        this._endDrag();
        this._clear();
        for (const [actor, window] of this._hosts) {
            actor.disconnectObject(this);
            window.disconnectObject(this);
        }
        this._hosts.clear();
    }

    sizes() {
        const sizes = {};
        for (const widget of this._widgets)
            sizes[widget.config.id] = [Math.round(widget.actor.width), Math.round(widget.actor.height)];
        return sizes;
    }

    _loadPrefs() {
        this._prefs = readJson(this._settings, 'widget-prefs', {});
    }

    _clear() {
        this._widgets.forEach(w => {
            w.glass?.destroy();
            w.destroy();
        });
        this._widgets = [];
    }

    _rebuild() {
        this._endDrag();
        this._clear();
        const configs = readJson(this._settings, 'widgets', []);
        const roles = paletteRoles(this._settings, this._interface);
        this._forgetRemovedStates(configs);
        for (const config of configs.filter(c => TYPES[c.type])) {
            try {
                this._widgets.push(this._createWidget(config, roles));
            } catch (e) {
                console.error(`MyLinux: widget ${config.type}: ${e.message}`);
            }
        }
        this._place();
    }

    _forgetRemovedStates(configs) {
        const ids = new Set(configs.map(c => c.id));
        for (const id of this._states.keys()) {
            if (!ids.has(id))
                this._states.delete(id);
        }
    }

    _createWidget(config, roles) {
        if (!this._states.has(config.id))
            this._states.set(config.id, {});
        const widget = new TYPES[config.type](config, {roles, state: this._states.get(config.id)});
        this._group.add_child(widget.actor);
        if (widget.style === 'glass') {
            widget.glass = new Glass();
            widget.glass.attach(widget.actor);
        }
        this._attachDrag(widget);
        return widget;
    }

    _queuePlace(delay) {
        if (this._pending)
            GLib.source_remove(this._pending);
        this._pending = GLib.timeout_add(GLib.PRIORITY_DEFAULT, delay, () => {
            this._pending = 0;
            this._place();
            return GLib.SOURCE_REMOVE;
        });
    }

    _retryPlace() {
        if (this._widgets.every(w => w.actor.get_parent() !== this._group))
            return;
        this._retries.forEach(id => GLib.source_remove(id));
        this._retries = [500, 1500, 4000].map(delay => {
            const id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, delay, () => {
                this._retries = this._retries.filter(r => r !== id);
                this._place();
                return GLib.SOURCE_REMOVE;
            });
            return id;
        });
    }

    _hostFor(monitor) {
        const cx = monitor.x + monitor.width / 2;
        const cy = monitor.y + monitor.height / 2;
        for (const window of global.display.list_all_windows()) {
            const actor = window.get_compositor_private();
            if (!actor || window.get_window_type() !== Meta.WindowType.DESKTOP || !actor.visible)
                continue;
            const rect = window.get_frame_rect();
            if (cx >= rect.x && cx < rect.x + rect.width && cy >= rect.y && cy < rect.y + rect.height) {
                this._hook(actor, window);
                return actor;
            }
        }
        return null;
    }

    _hook(actor, window) {
        if (this._hosts.has(actor))
            return;
        this._hosts.set(actor, window);
        actor.connectObject('destroy', () => this._evacuate(actor), this);
        window.connectObject(
            'unmanaging', () => this._evacuate(actor),
            'position-changed', () => this._queuePlace(100),
            'size-changed', () => this._queuePlace(100),
            this);
    }

    _evacuate(actor) {
        const window = this._hosts.get(actor);
        if (!window)
            return;
        this._hosts.delete(actor);
        actor.disconnectObject(this);
        window.disconnectObject(this);
        for (const widget of this._widgets) {
            if (widget.actor.get_parent() === actor) {
                actor.remove_child(widget.actor);
                this._group.add_child(widget.actor);
            }
        }
        this._retryPlace();
    }

    _place() {
        this._widgets.forEach(widget => this._placeWidget(widget));
        this._watchBackgrounds();
    }

    _monitorOf(widget) {
        const connector = widget.config.monitor;
        const index = connector ? global.backend.get_monitor_manager().get_monitor_for_connector(connector) : -1;
        return Main.layoutManager.monitors[index] ?? Main.layoutManager.primaryMonitor;
    }

    _placeWidget(widget) {
        const monitor = this._monitorOf(widget);
        if (!monitor)
            return;
        const host = this._hostFor(monitor) ?? this._group;
        const parent = widget.actor.get_parent();
        if (parent !== host) {
            parent?.remove_child(widget.actor);
            host.add_child(widget.actor);
        }

        const {x = 40, y = 40} = widget.config;
        const [width, height] = widget.actor.get_preferred_size().slice(2);
        const left = Math.max(0, Math.min(x, monitor.width - width));
        const top = Math.max(0, Math.min(y, monitor.height - height));
        const [hostX, hostY] = host === this._group ? [0, 0] : host.get_position();
        widget.actor.set_position(monitor.x + left - hostX, monitor.y + top - hostY);
        widget.glass?.follow();
    }

    _watchBackgrounds() {
        const managers = Main.layoutManager._bgManagers ?? [];
        for (const [manager, id] of this._backgroundWatches) {
            if (!managers.includes(manager)) {
                manager.disconnect(id);
                this._backgroundWatches.delete(manager);
            }
        }
        for (const manager of managers) {
            if (!this._backgroundWatches.has(manager))
                this._backgroundWatches.set(manager, manager.connect('changed', () => this._widgets.forEach(w => w.glass?.follow())));
        }
    }

    _raise() {
        for (const widget of this._widgets) {
            if (widget.actor.get_parent() === this._group)
                this._group.set_child_above_sibling(widget.actor, null);
        }
    }

    _attachDrag(widget) {
        widget.actor.connectObject(
            'button-press-event', (_actor, event) => this._pressed(widget, event),
            'motion-event', (_actor, event) => this._motion(widget, event),
            'button-release-event', () => this._released(widget),
            this);
    }

    _pressed(widget, event) {
        if (this._prefs.locked || event.get_button() !== Clutter.BUTTON_PRIMARY)
            return Clutter.EVENT_PROPAGATE;
        for (let actor = global.stage.get_event_actor(event); actor && actor !== widget.actor; actor = actor.get_parent()) {
            if (actor.reactive)
                return Clutter.EVENT_PROPAGATE;
        }
        const [x, y] = event.get_coords();
        this._endDrag();
        this._drag = {
            widget,
            x,
            y,
            start: widget.actor.get_position(),
            moved: false,
            grab: global.stage.grab(widget.actor),
        };
        return Clutter.EVENT_STOP;
    }

    _motion(widget, event) {
        const drag = this._drag;
        if (!drag || drag.widget !== widget)
            return Clutter.EVENT_PROPAGATE;
        const [x, y] = event.get_coords();
        const dx = x - drag.x;
        const dy = y - drag.y;
        if (!drag.moved && Math.hypot(dx, dy) < DRAG_THRESHOLD)
            return Clutter.EVENT_STOP;
        if (!drag.moved) {
            drag.moved = true;
            widget.actor.add_style_class_name('mylinux-dragging');
        }
        widget.actor.set_position(drag.start[0] + dx, drag.start[1] + dy);
        widget.glass?.follow();
        return Clutter.EVENT_STOP;
    }

    _released(widget) {
        const drag = this._drag;
        if (!drag || drag.widget !== widget)
            return Clutter.EVENT_PROPAGATE;
        this._endDrag();
        if (drag.moved)
            this._dropped(widget);
        return Clutter.EVENT_STOP;
    }

    _endDrag() {
        if (!this._drag)
            return;
        this._drag.grab?.dismiss();
        this._drag.widget.actor.remove_style_class_name('mylinux-dragging');
        this._drag = null;
    }

    _connector(index) {
        const logical = global.backend.get_monitor_manager().get_logical_monitors()
            .find(l => l.get_number() === index);
        return logical?.get_monitors()[0]?.get_connector() ?? null;
    }

    _dropped(widget) {
        const [sx, sy] = widget.actor.get_transformed_position();
        const [width, height] = widget.actor.get_transformed_size();
        const cx = sx + width / 2;
        const cy = sy + height / 2;
        const monitors = Main.layoutManager.monitors;
        let index = monitors.findIndex(m => cx >= m.x && cx < m.x + m.width && cy >= m.y && cy < m.y + m.height);
        if (index < 0)
            index = Main.layoutManager.primaryIndex;
        const monitor = monitors[index];
        const config = widget.config;
        config.monitor = this._connector(index) ?? config.monitor;
        config.x = Math.round(Math.max(0, Math.min(sx - monitor.x, monitor.width - width)));
        config.y = Math.round(Math.max(0, Math.min(sy - monitor.y, monitor.height - height)));

        const configs = readJson(this._settings, 'widgets', []);
        const saved = configs.find(c => c.id === config.id);
        if (saved) {
            Object.assign(saved, {monitor: config.monitor, x: config.x, y: config.y});
            this._written = JSON.stringify(configs);
            this._settings.set_string('widgets', this._written);
        }
        this._place();
    }
}
