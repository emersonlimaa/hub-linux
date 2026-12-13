import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const DEFAULT_WAIT_SECONDS = 30;
const DEFAULT_HOLD_SECONDS = 15;
const MAX_FIXES_PER_WINDOW = 25;

const clamp = (value, min, max) => Math.max(min, Math.min(max, Number(value) || 0));

function fractions(rect) {
    if (!Array.isArray(rect) || rect.length !== 4)
        return [0, 0, 1, 1];
    const [x, y] = [clamp(rect[0], 0, 0.95), clamp(rect[1], 0, 0.95)];
    return [x, y, clamp(rect[2], 0.05, 1 - x), clamp(rect[3], 0.05, 1 - y)];
}

export class WindowArranger {
    constructor() {
        this._tracker = Shell.WindowTracker.get_default();
        this._pending = [];
        this._pendingTimer = 0;
        this._held = new Map();
        this._timeouts = new Set();

        global.display.connectObject(
            'window-created', (display, win) => this._windowCreated(win),
            'grab-op-begin', (display, win) => this._release(win),
            'workareas-changed', () => this._workareasChanged(),
            this);
    }

    destroy() {
        global.display.disconnectObject(this);
        for (const win of [...this._held.keys()])
            this._release(win);
        for (const id of this._timeouts)
            GLib.source_remove(id);
        this._timeouts.clear();
        this._pending = [];
    }

    arrange(spec) {
        const wait = clamp(spec.wait ?? DEFAULT_WAIT_SECONDS, 0, 600);
        const hold = clamp(spec.hold ?? DEFAULT_HOLD_SECONDS, 0, 300);
        this._dropPending();

        const taken = new Set();
        const result = [];
        for (const slot of spec.windows ?? []) {
            if (!slot?.app && !slot?.wm_class && !slot?.title) {
                result.push('invalid');
                continue;
            }
            const win = slot.new ? null : this._find(slot, taken);
            if (win) {
                taken.add(win);
                this._place(win, slot, hold);
                result.push('placed');
            } else if (wait > 0) {
                this._pending.push({slot, hold});
                result.push('waiting');
            } else {
                result.push('missing');
            }
        }
        if (this._pending.length)
            this._pendingTimer = this._later(wait * 1000, () => {
                this._pendingTimer = 0;
                this._pending = [];
            });
        return result;
    }

    list() {
        const windows = global.display.get_tab_list(Meta.TabList.NORMAL_ALL, null).map(win => {
            const rect = win.get_frame_rect();
            return {
                app: this._tracker.get_window_app(win)?.get_id() ?? null,
                wm_class: win.get_wm_class(),
                wm_class_instance: win.get_wm_class_instance(),
                title: win.get_title(),
                monitor: win.get_monitor(),
                x: rect.x,
                y: rect.y,
                width: rect.width,
                height: rect.height,
                maximized: Boolean(win.get_maximize_flags()),
                fullscreen: win.is_fullscreen(),
                minimized: win.minimized,
            };
        });
        const monitors = Main.layoutManager.monitors.map(m => {
            const area = Main.layoutManager.getWorkAreaForMonitor(m.index);
            return {
                index: m.index,
                x: m.x,
                y: m.y,
                width: m.width,
                height: m.height,
                work_area: [area.x, area.y, area.width, area.height],
            };
        });
        return {windows, monitors};
    }

    _matches(win, slot) {
        if (win.get_window_type() !== Meta.WindowType.NORMAL || win.is_skip_taskbar() || win.get_transient_for())
            return false;
        if (slot.app && this._tracker.get_window_app(win)?.get_id() !== slot.app)
            return false;
        if (slot.wm_class) {
            const wanted = String(slot.wm_class).toLowerCase();
            const names = [win.get_wm_class(), win.get_wm_class_instance(), win.get_sandboxed_app_id()];
            if (!names.some(name => name?.toLowerCase() === wanted))
                return false;
        }
        if (slot.title && !(win.get_title() ?? '').toLowerCase().includes(String(slot.title).toLowerCase()))
            return false;
        return true;
    }

    _find(slot, taken) {
        return global.display.get_tab_list(Meta.TabList.NORMAL_ALL, null)
            .find(win => !taken.has(win) && this._matches(win, slot)) ?? null;
    }

    _windowCreated(win) {
        if (!this._pending.length)
            return;
        const actor = win.get_compositor_private();
        if (!actor)
            return;
        const id = actor.connect('first-frame', () => {
            actor.disconnect(id);
            this._later(50, () => this._offer(win));
        });
    }

    _offer(win) {
        if (!win.get_compositor_private())
            return;
        const index = this._pending.findIndex(({slot}) => this._matches(win, slot));
        if (index < 0)
            return;
        const [{slot, hold}] = this._pending.splice(index, 1);
        this._place(win, slot, hold);
        if (!this._pending.length)
            this._dropPending();
    }

    _dropPending() {
        this._pending = [];
        this._cancel(this._pendingTimer);
        this._pendingTimer = 0;
    }

    _monitorIndex(name) {
        const count = global.display.get_n_monitors();
        if (typeof name === 'string' && name) {
            const index = global.backend.get_monitor_manager().get_monitor_for_connector(name);
            if (index >= 0 && index < count)
                return index;
        }
        if (Number.isInteger(name) && name >= 0 && name < count)
            return name;
        return global.display.get_primary_monitor();
    }

    _target(slot) {
        const monitor = this._monitorIndex(slot.monitor);
        const area = Main.layoutManager.getWorkAreaForMonitor(monitor);
        const [fx, fy, fw, fh] = fractions(slot.rect);
        const x = area.x + Math.round(fx * area.width);
        const y = area.y + Math.round(fy * area.height);
        return {
            monitor,
            x,
            y,
            width: area.x + Math.round((fx + fw) * area.width) - x,
            height: area.y + Math.round((fy + fh) * area.height) - y,
        };
    }

    _place(win, slot, hold) {
        const target = this._target(slot);
        const workspace = global.workspace_manager.get_active_workspace();
        if (!win.is_on_all_workspaces() && win.get_workspace() !== workspace)
            win.change_workspace(workspace);
        if (win.minimized)
            win.unminimize();
        this._apply(win, target);
        if (slot.focus)
            Main.activateWindow(win);
        this._hold(win, slot, target, hold);
    }

    _apply(win, target) {
        if (win.is_fullscreen())
            win.unmake_fullscreen();
        if (win.get_maximize_flags())
            win.unmaximize();
        if (win.get_monitor() !== target.monitor)
            win.move_to_monitor(target.monitor);
        win.move_resize_frame(false, target.x, target.y, target.width, target.height);
    }

    _hold(win, slot, target, seconds) {
        this._release(win);
        if (seconds <= 0)
            return;
        const held = {slot, target, fixes: 0, timer: 0, end: 0};
        const check = () => {
            if (held.timer)
                return;
            held.timer = this._later(120, () => {
                held.timer = 0;
                const rect = win.get_frame_rect();
                const {x, y, width, height} = held.target;
                const off = rect.x !== x || rect.y !== y || rect.width !== width || rect.height !== height ||
                    Boolean(win.get_maximize_flags()) || win.is_fullscreen();
                if (!off)
                    return;
                if (++held.fixes > MAX_FIXES_PER_WINDOW) {
                    this._release(win);
                    return;
                }
                this._apply(win, held.target);
            });
        };
        win.connectObject(
            'size-changed', check,
            'position-changed', check,
            'unmanaged', () => this._release(win),
            this);
        held.end = this._later(seconds * 1000, () => {
            held.end = 0;
            this._release(win);
        });
        this._held.set(win, held);
        check();
    }

    _workareasChanged() {
        for (const [win, held] of this._held) {
            held.target = this._target(held.slot);
            this._apply(win, held.target);
        }
    }

    _release(win) {
        const held = win ? this._held.get(win) : null;
        if (!held)
            return;
        this._held.delete(win);
        win.disconnectObject(this);
        this._cancel(held.timer);
        this._cancel(held.end);
    }

    _later(ms, callback) {
        const id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            this._timeouts.delete(id);
            callback();
            return GLib.SOURCE_REMOVE;
        });
        this._timeouts.add(id);
        return id;
    }

    _cancel(id) {
        if (id && this._timeouts.delete(id))
            GLib.source_remove(id);
    }
}
