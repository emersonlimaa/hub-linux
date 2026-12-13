import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {cliArgv} from './app.js';
import {ShaderLayer} from './aura/shaders.js';
import {SoundListener} from './aura/sound.js';
import {VideoLayer} from './aura/video.js';

const ACTIVE_FILE = GLib.build_filenamev([GLib.get_user_config_dir(), 'mylinux', 'aura', 'active.json']);
const STATE_FILE = GLib.build_filenamev([GLib.get_user_cache_dir(), 'mylinux', 'aura', 'state.json']);
const READ_DELAY_MS = 150;
const PAUSE_CHECK_SECONDS = 1;
const MAX_VIDEO_RESTARTS = 3;
const RELOAD_EVENTS = [
    Gio.FileMonitorEvent.CHANGES_DONE_HINT,
    Gio.FileMonitorEvent.CREATED,
    Gio.FileMonitorEvent.MOVED_IN,
    Gio.FileMonitorEvent.RENAMED,
    Gio.FileMonitorEvent.DELETED,
];

function readActive() {
    try {
        const [, bytes] = GLib.file_get_contents(ACTIVE_FILE);
        const spec = JSON.parse(new TextDecoder().decode(bytes));
        return spec?.type ? spec : null;
    } catch {
        return null;
    }
}

function layerKey(spec) {
    if (!spec)
        return '';
    return JSON.stringify([spec.type, spec.id, spec.glsl, spec.video, spec.image, Boolean(spec.music),
        spec.type === 'video' ? spec.fps : 0]);
}

function isGameWindow(window) {
    return (window.get_wm_class() ?? '').startsWith('steam_app_') && !window.minimized;
}

function isMaximizedOn(window, monitorIndex, workspace) {
    return window.get_monitor() === monitorIndex && !window.minimized && window.located_on_workspace(workspace) &&
        window.get_window_type() === Meta.WindowType.NORMAL && window.showing_on_its_workspace() &&
        (window.is_maximized?.() ?? false);
}

function coveredMonitors(rules, windows) {
    const game = rules.game !== false && windows.some(isGameWindow);
    const workspace = global.workspace_manager.get_active_workspace();
    const covered = new Set();
    let reason = '';
    for (const monitor of Main.layoutManager.monitors) {
        const fullscreen = global.display.get_monitor_in_fullscreen(monitor.index);
        const maximized = rules.maximized !== false && windows.some(w => isMaximizedOn(w, monitor.index, workspace));
        if (game || fullscreen || maximized) {
            covered.add(monitor.index);
            reason = game ? 'jogo aberto' : fullscreen ? 'tela cheia' : 'janela maximizada';
        }
    }
    return {covered, reason};
}

export class AuraManager {
    constructor() {
        this._spec = null;
        this._layer = null;
        this._sound = new SoundListener();
        this._state = {};
        this._pausedMonitors = new Set();
        this._videoRestarts = 0;

        GLib.mkdir_with_parents(GLib.path_get_dirname(ACTIVE_FILE), 0o755);
        GLib.mkdir_with_parents(GLib.path_get_dirname(STATE_FILE), 0o755);
        this._fileMonitor = Gio.File.new_for_path(ACTIVE_FILE).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, null);
        this._fileMonitor.connect('changed', (_monitor, _file, _otherFile, event) => {
            if (RELOAD_EVENTS.includes(event))
                this._scheduleRead();
        });
        Main.layoutManager.connectObject('monitors-changed', () => this._build(), this);
        Main.layoutManager._backgroundGroup.connectObject('child-added', (_group, child) => {
            if (!this._layer?.actors.includes(child))
                this._raise();
        }, this);
        this._pauseCheckId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, PAUSE_CHECK_SECONDS, () => {
            this._checkPause();
            return GLib.SOURCE_CONTINUE;
        });
        this._writeState({active: false});
        this._read();
    }

    destroy() {
        if (this._readId)
            GLib.source_remove(this._readId);
        if (this._pauseCheckId)
            GLib.source_remove(this._pauseCheckId);
        this._readId = this._pauseCheckId = 0;
        this._fileMonitor?.cancel();
        this._fileMonitor = null;
        Main.layoutManager.disconnectObject(this);
        Main.layoutManager._backgroundGroup.disconnectObject(this);
        this._clear();
        this._writeState({active: false, reason: 'extensão desligada'});
    }

    _scheduleRead() {
        if (this._readId)
            GLib.source_remove(this._readId);
        this._readId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, READ_DELAY_MS, () => {
            this._readId = 0;
            this._read();
            return GLib.SOURCE_REMOVE;
        });
    }

    _read() {
        const spec = readActive();
        const sameLayer = layerKey(spec) === layerKey(this._spec);
        this._spec = spec;
        if (!sameLayer) {
            this._videoRestarts = 0;
            this._build();
            return;
        }
        this._layer?.update(spec);
        this._checkPause();
    }

    _build() {
        this._clear();
        const spec = this._spec;
        if (!spec) {
            this._writeState({active: false});
            return;
        }
        const description = {type: spec.type, name: spec.name ?? ''};
        try {
            this._layer = this._createLayer(spec);
            this._raise();
            if (spec.music)
                this._sound.start(cliArgv('aura', 'listen'));
            this._writeState({active: true, ...description, error: ''});
        } catch (e) {
            logError(e, 'Aura');
            this._clear();
            this._writeState({active: false, ...description, error: String(e.message ?? e)});
        }
        this._checkPause();
    }

    _createLayer(spec) {
        if (spec.type === 'video')
            return new VideoLayer(spec, {onExit: () => this._videoExited(spec), onClonesAdded: () => this._raise()});
        if (spec.type === 'shader' || spec.type === 'photo3d')
            return new ShaderLayer(spec, this._sound, index => this._pausedMonitors.has(index));
        throw new Error(`tipo desconhecido: ${spec.type}`);
    }

    _videoExited(spec) {
        this._videoRestarts++;
        if (this._videoRestarts <= MAX_VIDEO_RESTARTS) {
            this._build();
            return;
        }
        this._clear();
        this._writeState({active: false, type: 'video', name: spec.name ?? '', error: 'o mpv fechou várias vezes seguidas'});
    }

    _clear() {
        this._layer?.destroy();
        this._layer = null;
        this._sound.stop();
        this._pausedMonitors.clear();
    }

    _raise() {
        const group = Main.layoutManager._backgroundGroup;
        const lastBackground = group.get_children().filter(c => c instanceof Meta.BackgroundActor).at(-1) ?? null;
        for (const actor of [...this._layer?.actors ?? []].reverse()) {
            if (actor.get_parent() !== group)
                continue;
            if (lastBackground)
                group.set_child_above_sibling(actor, lastBackground);
            else
                group.set_child_at_index(actor, 0);
        }
    }

    _checkPause() {
        const spec = this._spec;
        if (!spec)
            return;
        const windows = global.get_window_actors().map(a => a.meta_window)
            .filter(w => w && !this._layer?.ownsWindow?.(w));
        const {covered, reason} = coveredMonitors(spec.pause ?? {}, windows);
        this._pausedMonitors = covered;
        const allCovered = covered.size >= Main.layoutManager.monitors.length;
        this._layer?.setPaused(allCovered);
        this._writeState({paused: allCovered, reason: allCovered ? reason : ''});
    }

    _writeState(changes) {
        const state = {...this._state, ...changes};
        if (!state.active) {
            state.paused = false;
            state.reason = changes.reason ?? '';
        }
        if (JSON.stringify(state) === JSON.stringify(this._state))
            return;
        this._state = state;
        try {
            const temp = `${STATE_FILE}.tmp`;
            GLib.file_set_contents(temp, JSON.stringify({...state, updated: Date.now()}));
            Gio.File.new_for_path(temp).move(Gio.File.new_for_path(STATE_FILE), Gio.FileCopyFlags.OVERWRITE, null, null);
        } catch (e) {
            logError(e, 'Aura: estado');
        }
    }
}
