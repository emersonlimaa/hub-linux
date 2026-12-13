import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as Dialog from 'resource:///org/gnome/shell/ui/dialog.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as ModalDialog from 'resource:///org/gnome/shell/ui/modalDialog.js';

import {DesktopWidget, canvas, decoder, drawRing, iconButton, label, setSource} from './base.js';

export const TODO_FILE = GLib.build_filenamev([GLib.get_user_data_dir(), 'mylinux', 'todo.json']);

export function readTodo() {
    try {
        const [ok, bytes] = GLib.file_get_contents(TODO_FILE);
        const items = ok ? JSON.parse(decoder.decode(bytes)) : [];
        return Array.isArray(items) ? items.filter(item => item && typeof item.text === 'string') : [];
    } catch {
        return [];
    }
}

export function writeTodo(items) {
    GLib.mkdir_with_parents(GLib.path_get_dirname(TODO_FILE), 0o700);
    GLib.file_set_contents(TODO_FILE, JSON.stringify(items, null, 2));
}

function askText(title, hint, onText) {
    const dialog = new ModalDialog.ModalDialog({styleClass: 'mylinux-dialog'});
    const content = new Dialog.MessageDialogContent({title});
    const entry = new St.Entry({style_class: 'mylinux-dialog-entry', hint_text: hint, can_focus: true, x_expand: true});
    content.add_child(entry);
    dialog.contentLayout.add_child(content);

    const done = () => {
        const text = entry.get_text().trim();
        dialog.close();
        if (text)
            onText(text);
    };
    entry.clutter_text.connect('activate', done);
    dialog.setButtons([
        {label: 'Cancelar', action: () => dialog.close(), key: Clutter.KEY_Escape},
        {label: 'Adicionar', action: done, default: true},
    ]);
    dialog.setInitialKeyFocus(entry);
    dialog.open();
}

export class TodoWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        const header = new St.BoxLayout({style_class: 'mylinux-todo-header'});
        header.add_child(label(this.options.title || 'Tarefas', 'mylinux-todo-title', {x_expand: true, y_align: Clutter.ActorAlign.CENTER}));
        this._count = label('', 'mylinux-todo-count', {y_align: Clutter.ActorAlign.CENTER});
        header.add_child(this._count);
        const add = iconButton('list-add-symbolic', () => askText('Nova tarefa', 'O que precisa fazer?', text => this._add(text)),
            'mylinux-button mylinux-round mylinux-primary', 'Nova tarefa');
        add.style = this.accentStyle();
        header.add_child(add);
        this.actor.add_child(header);

        this._list = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-todo-list'});
        this.actor.add_child(this._list);

        this._monitor = Gio.File.new_for_path(TODO_FILE).monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._monitor.connect('changed', (_m, _f, _o, event) => {
            if (event === Gio.FileMonitorEvent.CHANGES_DONE_HINT || event === Gio.FileMonitorEvent.DELETED ||
                event === Gio.FileMonitorEvent.CREATED)
                this._draw();
        });
        this._draw();
    }

    _add(text) {
        const items = readTodo();
        items.push({id: GLib.uuid_string_random().slice(0, 8), text, done: false});
        writeTodo(items);
        this._draw();
    }

    _toggle(id) {
        const items = readTodo();
        const item = items.find(i => i.id === id);
        if (item)
            item.done = !item.done;
        writeTodo(items);
        this._draw();
    }

    _remove(id) {
        writeTodo(readTodo().filter(i => i.id !== id));
        this._draw();
    }

    _draw() {
        const items = readTodo();
        this._list.destroy_all_children();
        const done = items.filter(i => i.done).length;
        this._count.text = items.length ? `${done} de ${items.length}` : '';

        const visible = this.options.hideDone ? items.filter(i => !i.done) : items;
        if (visible.length === 0) {
            this._list.add_child(label(items.length ? 'Tudo feito!' : 'Nenhuma tarefa', 'mylinux-muted'));
            return;
        }
        const limit = Math.max(1, this.options.limit ?? 8);
        const ordered = [...visible.filter(i => !i.done), ...visible.filter(i => i.done)].slice(0, limit);
        for (const item of ordered) {
            const row = new St.BoxLayout({style_class: `mylinux-todo-row${item.done ? ' done' : ''}`});
            const check = new St.Button({
                style_class: `mylinux-check${item.done ? ' checked' : ''}`,
                child: new St.Icon({icon_name: item.done ? 'object-select-symbolic' : null, style_class: 'mylinux-check-icon'}),
                y_align: Clutter.ActorAlign.CENTER,
                accessible_name: item.done ? 'Desmarcar' : 'Marcar como feita',
            });
            if (item.done)
                check.style = this.accentStyle();
            check.connect('clicked', () => this._toggle(item.id));
            row.add_child(check);
            row.add_child(label(item.text, 'mylinux-todo-text', {x_expand: true, y_align: Clutter.ActorAlign.CENTER}));
            if (item.done) {
                row.add_child(iconButton('window-close-symbolic', () => this._remove(item.id),
                    'mylinux-button mylinux-small', 'Remover'));
            }
            this._list.add_child(row);
        }
        if (visible.length > ordered.length)
            this._list.add_child(label(`e mais ${visible.length - ordered.length}`, 'mylinux-muted'));
    }

    destroy() {
        this._monitor?.cancel();
        super.destroy();
    }
}

const FOCUS = 'focus';
const STOPWATCH = 'stopwatch';
const COUNTDOWN = 'countdown';
const MODE_TITLES = {[FOCUS]: 'Foco', [STOPWATCH]: 'Cronômetro', [COUNTDOWN]: 'Contagem'};

const PAUSE = 'pause';
const LONG_PAUSE = 'long-pause';
const PHASE_TITLES = {[PAUSE]: 'Pausa', [LONG_PAUSE]: 'Pausa longa'};
const MAX_LAPS = 5;

function clockText(ms, tenths = false) {
    const total = Math.max(0, ms);
    const hours = Math.floor(total / 3600000);
    const minutes = Math.floor(total % 3600000 / 60000);
    const seconds = Math.floor(total % 60000 / 1000);
    const pad = n => String(n).padStart(2, '0');
    let text = hours ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`;
    if (tenths)
        text += `,${Math.floor(total % 1000 / 100)}`;
    return text;
}

function nowMs() {
    return GLib.get_monotonic_time() / 1000;
}

function notifyDone(title, body) {
    Main.notify(title, body);
    global.display.get_sound_player().play_from_theme('complete', title, null);
}

export class TimerWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        this._mode = MODE_TITLES[this.options.mode] ? this.options.mode : FOCUS;
        if (this.state.mode !== this._mode)
            this._reset();
        else if (!this.state.running && this.state.elapsed === 0 && this._mode !== STOPWATCH)
            this.state.duration = this._phaseDuration(this.state.phase);

        this.actor.add_child(label(MODE_TITLES[this._mode], 'mylinux-timer-mode'));
        if (this._mode === STOPWATCH) {
            this._time = label('', 'mylinux-timer-time');
            this.actor.add_child(this._time);
        } else {
            const size = this.px(170);
            this._ring = canvas(size, size, (cr, w, h) => this._drawRing(cr, w, h));
            this.actor.add_child(this._ring);
        }
        this._phase = label('', 'mylinux-timer-phase', {x_align: Clutter.ActorAlign.CENTER});
        this.actor.add_child(this._phase);
        this.actor.add_child(this._buttons());

        this._laps = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-timer-laps'});
        if (this._mode === STOPWATCH)
            this.actor.add_child(this._laps);

        this._ticker = null;
        this._refresh();
    }

    _buttons() {
        const buttons = new St.BoxLayout({style_class: 'mylinux-timer-buttons', x_align: Clutter.ActorAlign.CENTER});
        this._play = iconButton('media-playback-start-symbolic', () => this._toggle(),
            'mylinux-button mylinux-round mylinux-primary', 'Começar');
        this._play.style = this.accentStyle();
        buttons.add_child(iconButton('view-refresh-symbolic', () => {
            this._reset();
            this._refresh();
        }, 'mylinux-button mylinux-round', 'Zerar'));
        buttons.add_child(this._play);
        if (this._mode === COUNTDOWN) {
            buttons.add_child(this._textButton('+1 min', () => this._addTime(60000)));
            buttons.add_child(this._textButton('+5 min', () => this._addTime(300000)));
        } else if (this._mode === STOPWATCH) {
            buttons.add_child(iconButton('flag-outline-thin-symbolic', () => this._lap(),
                'mylinux-button mylinux-round', 'Volta'));
        }
        return buttons;
    }

    _textButton(text, callback) {
        const button = new St.Button({style_class: 'mylinux-button mylinux-pill', label: text, can_focus: false});
        button.connect('clicked', () => callback());
        return button;
    }

    _minutes(name, fallback) {
        const value = Number(this.options[name]);
        return (Number.isFinite(value) && value > 0 ? value : fallback) * 60000;
    }

    _cycles() {
        return Math.max(1, this.options.cycles ?? 4);
    }

    _phaseDuration(phase) {
        if (this._mode === COUNTDOWN)
            return this._minutes('countdown', 5);
        if (phase === PAUSE)
            return this._minutes('pause', 5);
        if (phase === LONG_PAUSE)
            return this._minutes('longPause', 15);
        return this._minutes('focus', 25);
    }

    _reset() {
        Object.keys(this.state).forEach(key => delete this.state[key]);
        Object.assign(this.state, {mode: this._mode, running: false, since: 0, elapsed: 0, phase: FOCUS, cycle: 1, laps: []});
        this.state.duration = this._mode === STOPWATCH ? 0 : this._phaseDuration(FOCUS);
    }

    _elapsed() {
        return this.state.elapsed + (this.state.running ? nowMs() - this.state.since : 0);
    }

    _toggle() {
        if (this.state.running) {
            this.state.elapsed = this._elapsed();
            this.state.running = false;
        } else {
            this.state.since = nowMs();
            this.state.running = true;
        }
        this._refresh();
    }

    _addTime(ms) {
        this.state.duration += ms;
        this._refresh();
    }

    _lap() {
        if (!this.state.running && this._elapsed() === 0)
            return;
        this.state.laps = [this._elapsed(), ...this.state.laps].slice(0, MAX_LAPS);
        this._refresh();
    }

    _finishCountdown() {
        notifyDone('Tempo esgotado', `A contagem de ${clockText(this.state.duration)} terminou`);
        const duration = this.state.duration;
        this._reset();
        this.state.duration = duration;
    }

    _finishPhase() {
        if (this._mode === COUNTDOWN) {
            this._finishCountdown();
            return;
        }
        const cycles = this._cycles();
        const {phase, cycle} = this.state;
        let next;
        if (phase === FOCUS) {
            next = cycle >= cycles ? LONG_PAUSE : PAUSE;
            notifyDone('Hora da pausa', next === LONG_PAUSE ? 'Ciclo completo: pausa longa' : `Foco ${cycle} de ${cycles} feito`);
        } else {
            next = FOCUS;
            notifyDone('De volta ao foco', phase === LONG_PAUSE ? 'Começando um ciclo novo' : `Foco ${cycle + 1} de ${cycles}`);
        }
        const nextCycle = next === FOCUS ? (phase === LONG_PAUSE ? 1 : cycle + 1) : cycle;
        Object.assign(this.state, {phase: next, cycle: nextCycle, elapsed: 0, since: nowMs(), duration: this._phaseDuration(next)});
        this.state.running = phase !== LONG_PAUSE;
    }

    _refresh() {
        if (this.state.running && this._mode !== STOPWATCH && this._elapsed() >= this.state.duration)
            this._finishPhase();

        this._play.child.icon_name = this.state.running ? 'media-playback-pause-symbolic' : 'media-playback-start-symbolic';
        if (this._mode === STOPWATCH)
            this._showLaps();
        else
            this._ring.queue_repaint();
        this._phase.text = this._phaseText();
        this._syncTicker();
    }

    _showLaps() {
        this._time.text = clockText(this._elapsed(), true);
        this._laps.destroy_all_children();
        const laps = this.state.laps ?? [];
        laps.forEach((lap, index) =>
            this._laps.add_child(label(`Volta ${laps.length - index}   ${clockText(lap, true)}`, 'mylinux-timer-lap')));
    }

    _phaseText() {
        if (this._mode === FOCUS)
            return this.state.phase === FOCUS ? `Foco ${this.state.cycle} de ${this._cycles()}` : PHASE_TITLES[this.state.phase];
        if (this.state.running)
            return 'Contando';
        return this._elapsed() > 0 ? 'Pausado' : '';
    }

    _syncTicker() {
        if (this.state.running && !this._ticker) {
            this._ticker = this.everyMs(this._mode === STOPWATCH ? 100 : 250, () => this._refresh());
        } else if (!this.state.running && this._ticker) {
            this.stopTimer(this._ticker);
            this._ticker = null;
        }
    }

    _drawRing(cr, width, height) {
        const colors = this.colors();
        const stroke = width * 0.07;
        const left = this.state.duration - this._elapsed();
        const fraction = this.state.duration > 0 ? left / this.state.duration : 0;
        drawRing(cr, width / 2, height / 2, width / 2 - stroke, stroke, fraction, colors);

        const text = clockText(Math.ceil(left / 1000) * 1000);
        setSource(cr, colors.fg);
        cr.selectFontFace('Sans', 0, 0);
        cr.setFontSize(width * (text.length > 5 ? 0.17 : 0.22));
        const extents = cr.textExtents(text);
        cr.moveTo(width / 2 - extents.width / 2 - extents.xBearing, height / 2 - extents.height / 2 - extents.yBearing);
        cr.showText(text);
    }
}
