import GLib from 'gi://GLib';
import Gvc from 'gi://Gvc';

import * as Signals from 'resource:///org/gnome/shell/misc/signals.js';
import {getMixerControl} from 'resource:///org/gnome/shell/ui/status/volume.js';

const GENERIC_WORDS = new Set(['google', 'mozilla', 'media', 'player', 'playback', 'audio', 'the', 'desktop', 'app']);
const SHARED_PREFIX = 5;

function identifiesApp(word) {
    return word.length >= 3 && !GENERIC_WORDS.has(word) && !/^instance\d*$/.test(word) && !/^\d+$/.test(word);
}

export function appTokens(...names) {
    const tokens = new Set();
    for (const name of names) {
        for (const word of (name ?? '').toLowerCase().split(/[^a-z0-9]+/)) {
            if (identifiesApp(word))
                tokens.add(word);
        }
    }
    return tokens;
}

function sameWord(a, b) {
    return a === b || (a.length >= SHARED_PREFIX && b.length >= SHARED_PREFIX && a.slice(0, SHARED_PREFIX) === b.slice(0, SHARED_PREFIX));
}

export function sameApp(a, b) {
    return [...a].some(x => [...b].some(y => sameWord(x, y)));
}

class AppAudio extends Signals.EventEmitter {
    constructor() {
        super();
        this._control = getMixerControl();
        this._changed = 0;
        this._watched = new Set();
        this._control.connectObject(
            'stream-added', () => this._sync(),
            'stream-removed', () => this._sync(),
            'default-sink-changed', () => this._sync(),
            'state-changed', () => this._sync(),
            this);
        this._sync();
    }

    get ready() {
        return this._control.get_state() === Gvc.MixerControlState.READY;
    }

    get streams() {
        if (!this.ready)
            return [];
        return this._control.get_sink_inputs().filter(s => !s.is_event_stream && !s.is_virtual);
    }

    get defaultSink() {
        return this.ready ? this._control.get_default_sink() : null;
    }

    get norm() {
        return this._control.get_vol_max_norm();
    }

    streamsFor(tokens) {
        return this.streams.filter(s => sameApp(tokens, appTokens(s.name, s.application_id, s.icon_name)));
    }

    level(streams) {
        if (!streams.length)
            return null;
        return streams.reduce((sum, s) => sum + (s.is_muted ? 0 : s.volume), 0) / streams.length / this.norm;
    }

    setLevel(streams, value) {
        const volume = Math.round(Math.max(0, Math.min(1, value)) * this.norm);
        for (const stream of streams) {
            stream.volume = volume;
            if (stream.is_muted && volume > 0)
                stream.change_is_muted(false);
            stream.push_volume();
        }
    }

    toggleMute(streams) {
        const mute = !streams.every(s => s.is_muted);
        streams.forEach(s => s.change_is_muted(mute));
    }

    _sync() {
        const current = new Set([...this.streams, this.defaultSink].filter(Boolean));
        for (const stream of this._watched) {
            if (!current.has(stream)) {
                stream.disconnectObject(this);
                this._watched.delete(stream);
            }
        }
        for (const stream of current) {
            if (!this._watched.has(stream)) {
                stream.connectObject('notify::volume', () => this._emitChanged(), 'notify::is-muted', () => this._emitChanged(), this);
                this._watched.add(stream);
            }
        }
        this._emitChanged();
    }

    _emitChanged() {
        if (this._changed)
            return;
        this._changed = GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            this._changed = 0;
            this.emit('changed');
            return GLib.SOURCE_REMOVE;
        });
    }

    destroy() {
        if (this._changed)
            GLib.source_remove(this._changed);
        this._watched.forEach(stream => stream.disconnectObject(this));
        this._watched.clear();
        this._control.disconnectObject(this);
    }
}

let audio = null;
let users = 0;

export function getAppAudio() {
    audio ??= new AppAudio();
    users++;
    return audio;
}

export function releaseAppAudio() {
    users = Math.max(0, users - 1);
    if (users === 0 && audio) {
        audio.destroy();
        audio = null;
    }
}
