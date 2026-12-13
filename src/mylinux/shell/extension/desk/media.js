import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as Signals from 'resource:///org/gnome/shell/misc/signals.js';
import {Slider} from 'resource:///org/gnome/shell/ui/slider.js';

import {appTokens, getAppAudio, releaseAppAudio, sameApp} from './audio.js';
import {DesktopWidget, download, fetchJson, iconButton, label, progressBar} from './base.js';

const MPRIS_PREFIX = 'org.mpris.MediaPlayer2.';
const MPRIS_PATH = '/org/mpris/MediaPlayer2';
const MPRIS_PLAYER = 'org.mpris.MediaPlayer2.Player';
const LYRICS_LEAD_MS = 150;

const PlayerProxy = Gio.DBusProxy.makeProxyWrapper(`
<node>
  <interface name="org.mpris.MediaPlayer2.Player">
    <method name="PlayPause"/>
    <method name="Next"/>
    <method name="Previous"/>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="Metadata" type="a{sv}" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
    <signal name="Seeked">
      <arg type="x" name="Position"/>
    </signal>
  </interface>
</node>`);

function monotonicMs() {
    return GLib.get_monotonic_time() / 1000;
}

class Player {
    constructor(busName, onChange) {
        this.busName = busName;
        this.activeAt = 0;
        this.startedAt = 0;
        this._wasPlaying = false;
        this.identity = busName.slice(MPRIS_PREFIX.length).split('.')[0];
        this._desktopEntry = '';
        for (const [property, store] of [['Identity', v => (this.identity = v)], ['DesktopEntry', v => (this._desktopEntry = v)]]) {
            Gio.DBus.session.call(busName, MPRIS_PATH, 'org.freedesktop.DBus.Properties', 'Get',
                new GLib.Variant('(ss)', ['org.mpris.MediaPlayer2', property]), new GLib.VariantType('(v)'),
                Gio.DBusCallFlags.NONE, 1000, null, (connection, result) => {
                    try {
                        store(String(connection.call_finish(result).deepUnpack()[0].deepUnpack()));
                        onChange();
                    } catch {}
                });
        }
        this._position = {value: 0, at: monotonicMs()};
        this._onChange = onChange;
        this.proxy = null;
        new PlayerProxy(Gio.DBus.session, busName, MPRIS_PATH, (proxy, error) => {
            if (error || this._destroyed)
                return;
            this.proxy = proxy;
            proxy.connectObject('g-properties-changed', () => {
                if (this.playing && !this._wasPlaying)
                    this.startedAt = monotonicMs();
                this._wasPlaying = this.playing;
                if (this.playing)
                    this.activeAt = monotonicMs();
                this.syncPosition();
                this._onChange();
            }, this);
            this._seeked = proxy.connectSignal('Seeked', (_p, _sender, [position]) => {
                this._position = {value: position / 1000, at: monotonicMs()};
                this._onChange();
            });
            this._wasPlaying = this.playing;
            if (this.playing)
                this.activeAt = monotonicMs();
            this.syncPosition();
            this._onChange();
        });
    }

    get status() {
        return this.proxy?.PlaybackStatus ?? 'Stopped';
    }

    get appTokens() {
        return appTokens(this.identity, this._desktopEntry, this.busName.slice(MPRIS_PREFIX.length));
    }

    get playing() {
        return this.status === 'Playing';
    }

    get metadata() {
        try {
            return this.proxy?.get_cached_property('Metadata')?.recursiveUnpack() ?? {};
        } catch {
            return {};
        }
    }

    get track() {
        const meta = this.metadata;
        const artists = meta['xesam:artist'];
        return {
            title: meta['xesam:title'] ?? '',
            artist: Array.isArray(artists) ? artists.join(', ') : (artists ?? ''),
            album: meta['xesam:album'] ?? '',
            length: (meta['mpris:length'] ?? 0) / 1000,
            art: meta['mpris:artUrl'] ?? '',
        };
    }

    get position() {
        const {value, at} = this._position;
        return this.playing ? value + (monotonicMs() - at) : value;
    }

    syncPosition() {
        Gio.DBus.session.call(this.busName, MPRIS_PATH, 'org.freedesktop.DBus.Properties', 'Get',
            new GLib.Variant('(ss)', [MPRIS_PLAYER, 'Position']), new GLib.VariantType('(v)'),
            Gio.DBusCallFlags.NONE, 1000, null, (connection, result) => {
                try {
                    const [variant] = connection.call_finish(result).deepUnpack();
                    this._position = {value: Number(variant.deepUnpack()) / 1000, at: monotonicMs()};
                } catch {}
            });
    }

    call(method) {
        this.proxy?.[`${method}Remote`]?.(() => {});
    }

    destroy() {
        this._destroyed = true;
        if (this._seeked)
            this.proxy?.disconnectSignal(this._seeked);
        this.proxy?.disconnectObject(this);
        this.proxy = null;
    }
}

class Mpris extends Signals.EventEmitter {
    constructor() {
        super();
        this.players = new Map();
        this._changed = 0;
        this._watch = Gio.DBus.session.signal_subscribe('org.freedesktop.DBus', 'org.freedesktop.DBus',
            'NameOwnerChanged', '/org/freedesktop/DBus', null, Gio.DBusSignalFlags.NONE,
            (_c, _s, _p, _i, _signal, parameters) => {
                const [name, oldOwner, newOwner] = parameters.deepUnpack();
                if (!name.startsWith(MPRIS_PREFIX))
                    return;
                if (oldOwner)
                    this._remove(name);
                if (newOwner)
                    this._add(name);
            });
        Gio.DBus.session.call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'ListNames',
            null, new GLib.VariantType('(as)'), Gio.DBusCallFlags.NONE, -1, null, (connection, result) => {
                try {
                    const [names] = connection.call_finish(result).deepUnpack();
                    names.filter(n => n.startsWith(MPRIS_PREFIX)).forEach(n => this._add(n));
                } catch {}
            });
    }

    _add(name) {
        if (this.players.has(name) || name.endsWith('.playerctld'))
            return;
        this.players.set(name, new Player(name, () => this._emitChanged()));
    }

    _remove(name) {
        this.players.get(name)?.destroy();
        this.players.delete(name);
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

    get list() {
        return [...this.players.values()].filter(p => p.proxy && p.track.title)
            .sort((a, b) => (b.playing - a.playing) || (b.activeAt - a.activeAt));
    }

    get active() {
        const ready = [...this.players.values()].filter(p => p.proxy && p.track.title);
        const playing = ready.filter(p => p.playing).sort((a, b) => b.activeAt - a.activeAt);
        if (playing.length)
            return playing[0];
        return ready.sort((a, b) => b.activeAt - a.activeAt)[0] ?? null;
    }

    destroy() {
        Gio.DBus.session.signal_unsubscribe(this._watch);
        if (this._changed)
            GLib.source_remove(this._changed);
        this.players.forEach(p => p.destroy());
        this.players.clear();
    }
}

let mpris = null;
let users = 0;

export function getMpris() {
    mpris ??= new Mpris();
    users++;
    return mpris;
}

export function releaseMpris() {
    users = Math.max(0, users - 1);
    if (users === 0 && mpris) {
        mpris.destroy();
        mpris = null;
    }
}

const lyricsCache = new Map();

export function parseLrc(text) {
    const lines = [];
    for (const raw of (text ?? '').split('\n')) {
        const stamps = [...raw.matchAll(/\[(\d+):(\d+(?:[.:]\d+)?)\]/g)];
        if (!stamps.length)
            continue;
        const content = raw.replace(/\[[^\]]*\]/g, '').trim();
        for (const [, minutes, seconds] of stamps)
            lines.push({time: (parseInt(minutes, 10) * 60 + parseFloat(seconds.replace(':', '.'))) * 1000, text: content});
    }
    return lines.sort((a, b) => a.time - b.time);
}

export function currentLine(lines, position) {
    let low = 0;
    let high = lines.length - 1;
    let found = -1;
    while (low <= high) {
        const middle = (low + high) >> 1;
        if (lines[middle].time <= position + LYRICS_LEAD_MS) {
            found = middle;
            low = middle + 1;
        } else {
            high = middle - 1;
        }
    }
    return found;
}

export function lyricsFor(track, cancellable, onDone) {
    const key = `${track.artist}\n${track.title}`;
    if (lyricsCache.has(key)) {
        onDone(lyricsCache.get(key));
        return;
    }
    const finish = result => {
        lyricsCache.set(key, result);
        onDone(result);
    };
    const query = params => Object.entries(params)
        .filter(([, v]) => v !== '' && v !== null && v !== undefined)
        .map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&');
    const fromItem = item => ({lines: parseLrc(item?.syncedLyrics), plain: item?.plainLyrics ?? ''});

    const exact = {track_name: track.title, artist_name: track.artist, album_name: track.album};
    if (track.length > 0)
        exact.duration = Math.round(track.length / 1000);
    fetchJson(`https://lrclib.net/api/get?${query(exact)}`, cancellable, (data, error) => {
        if (error) {
            onDone({lines: [], plain: '', error: true});
            return;
        }
        if (data?.syncedLyrics) {
            finish(fromItem(data));
            return;
        }
        fetchJson(`https://lrclib.net/api/search?${query({track_name: track.title, artist_name: track.artist})}`,
            cancellable, (results, searchError) => {
                if (searchError) {
                    onDone({lines: [], plain: '', error: true});
                    return;
                }
                const list = Array.isArray(results) ? results : [];
                finish(fromItem(list.find(item => item.syncedLyrics) ?? data ?? list[0]));
            });
    });
}

function artPath(url, cancellable, onPath) {
    if (url.startsWith('file://')) {
        onPath(Gio.File.new_for_uri(url).get_path());
    } else if (url.startsWith('http')) {
        const name = GLib.compute_checksum_for_string(GLib.ChecksumType.SHA1, url, -1);
        const path = GLib.build_filenamev([GLib.get_user_cache_dir(), 'mylinux', 'covers', name]);
        if (GLib.file_test(path, GLib.FileTest.EXISTS))
            onPath(path);
        else
            download(url, path, cancellable, saved => onPath(saved));
    } else {
        onPath(null);
    }
}

function volumeSlider(value, name) {
    const slider = new Slider(value);
    slider.held = false;
    slider.accessible_name = name;
    slider.y_align = Clutter.ActorAlign.CENTER;
    slider.connect('drag-begin', () => (slider.held = true));
    slider.connect('drag-end', () => (slider.held = false));
    return slider;
}

function showLevel(slider, level) {
    if (slider.held || Math.abs(slider.value - level) <= 0.005)
        return;
    slider.quiet = true;
    slider.value = level;
    slider.quiet = false;
}

function artStyle(path) {
    return path ? `background-image: url("${Gio.File.new_for_path(path).get_uri()}");` : '';
}

function minutesText(ms) {
    const total = Math.max(0, Math.floor(ms / 1000));
    return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}

export class MediaWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        this._mpris = getMpris();
        this._audio = getAppAudio();
        this._cancellable = new Gio.Cancellable();
        this._trackKey = '';
        this._lyrics = null;

        const top = new St.BoxLayout({style_class: 'mylinux-media-top'});
        const size = this.px(72);
        this._art = new St.Widget({style_class: 'mylinux-media-art', width: size, height: size});
        this._artIcon = new St.Icon({icon_name: 'audio-x-generic-symbolic', style_class: 'mylinux-media-art-icon'});
        this._art.layout_manager = new Clutter.BinLayout();
        this._art.add_child(this._artIcon);
        top.add_child(this._art);
        const texts = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, y_align: Clutter.ActorAlign.CENTER, x_expand: true});
        this._title = label('Nada tocando', 'mylinux-media-title');
        this._artist = label('', 'mylinux-media-artist');
        texts.add_child(this._title);
        texts.add_child(this._artist);
        top.add_child(texts);
        this.actor.add_child(top);

        this._progress = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-media-progress'});
        this._bar = progressBar(this, 5);
        const times = new St.BoxLayout();
        this._elapsed = label('', 'mylinux-media-time', {x_expand: true});
        this._length = label('', 'mylinux-media-time');
        times.add_child(this._elapsed);
        times.add_child(this._length);
        this._progress.add_child(this._bar.actor);
        this._progress.add_child(times);
        this.actor.add_child(this._progress);

        this._controls = new St.BoxLayout({style_class: 'mylinux-media-controls', x_align: Clutter.ActorAlign.CENTER});
        this._previous = iconButton('media-skip-backward-symbolic', () => this._player?.call('Previous'),
            'mylinux-button mylinux-round', 'Anterior');
        this._play = iconButton('media-playback-start-symbolic', () => this._player?.call('PlayPause'),
            'mylinux-button mylinux-round mylinux-primary mylinux-big', 'Tocar ou pausar');
        this._play.style = this.accentStyle();
        this._next = iconButton('media-skip-forward-symbolic', () => this._player?.call('Next'),
            'mylinux-button mylinux-round', 'Próxima');
        this._controls.add_child(this._previous);
        this._controls.add_child(this._play);
        this._controls.add_child(this._next);
        this.actor.add_child(this._controls);

        this._volumeRow = new St.BoxLayout({style_class: 'mylinux-media-volume'});
        this._mute = iconButton('audio-volume-high-symbolic', () => this._toggleMute(), 'mylinux-button mylinux-small', 'Mudo');
        this._slider = volumeSlider(0, 'Volume');
        this._slider.x_expand = true;
        this._slider.connect('notify::value', () => {
            if (!this._slider.quiet)
                this._audio.setLevel(this._volumeStreams(), this._slider.value);
        });
        this._volumeLabel = label('', 'mylinux-media-time mylinux-media-volume-label');
        this._volumeRow.add_child(this._mute);
        this._volumeRow.add_child(this._slider);
        this._volumeRow.add_child(this._volumeLabel);
        if (this.options.volume !== false)
            this.actor.add_child(this._volumeRow);

        this._lyricsBox = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-lyrics'});
        this._lines = ['mylinux-lyrics-line', 'mylinux-lyrics-line mylinux-lyrics-current', 'mylinux-lyrics-line']
            .map(styleClass => label('', styleClass, {x_align: Clutter.ActorAlign.CENTER}));
        this._lines.forEach(line => this._lyricsBox.add_child(line));
        if (this.options.lyrics !== false)
            this.actor.add_child(this._lyricsBox);

        this._others = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-media-others'});
        this._othersKey = '';
        if (this.options.others !== false)
            this.actor.add_child(this._others);

        this._mpris.connectObject('changed', () => this._sync(), this);
        this._audio.connectObject('changed', () => this._syncAudio(), this);
        this._sync();
        this.everyMs(400, () => this._tick());
        this.every(4, () => this._player?.syncPosition());
    }

    get player() {
        return this._player ?? null;
    }

    get lyricLine() {
        return this._lyricLine ?? '';
    }

    _choose() {
        const pinned = this.state.pinned;
        if (pinned) {
            const player = this._mpris.list.find(p => p.busName === pinned.busName);
            const newer = this._mpris.list.some(p => p !== player && p.playing && p.startedAt > pinned.at);
            if (player && !newer)
                return player;
            this.state.pinned = null;
        }
        return this._mpris.active;
    }

    _pick(player) {
        this.state.pinned = {busName: player.busName, at: GLib.get_monotonic_time() / 1000};
        this._sync();
    }

    _sync() {
        const player = this._choose();
        this._player = player;
        const show = !!player;
        this._progress.visible = show;
        this._controls.visible = show;
        this._lyricsBox.visible = show && this.options.lyrics !== false;
        this._syncAudio();
        if (!player) {
            this._title.text = 'Nada tocando';
            this._artist.text = '';
            this._lyricLine = '';
            this._setArt('');
            this.changed();
            return;
        }
        const track = player.track;
        this._title.text = track.title;
        this._artist.text = track.artist;
        this._play.child.icon_name = player.playing ? 'media-playback-pause-symbolic' : 'media-playback-start-symbolic';
        this._setArt(track.art);

        const key = `${player.busName}\n${track.artist}\n${track.title}`;
        if (key !== this._trackKey) {
            this._trackKey = key;
            this._lyrics = null;
            this._lyricLine = '';
            this._lineIndex = undefined;
            this._showLines(['', '', '']);
            if (this.options.lyrics !== false && track.title) {
                this._showLines(['', 'procurando a letra…', '']);
                lyricsFor(track, this._cancellable, result => {
                    if (key !== this._trackKey)
                        return;
                    this._lyrics = result;
                    this._lineIndex = undefined;
                    if (!result.lines.length)
                        this._showLines(['', result.error ? 'sem conexão para a letra' : 'letra não encontrada', '']);
                    this._tick();
                });
            }
        }
        this._tick();
        this.changed();
    }

    _setArt(url) {
        if (url === this._artUrl)
            return;
        this._artUrl = url;
        artPath(url, this._cancellable, path => {
            if (this._artUrl !== url)
                return;
            this._art.style = artStyle(path);
            this._artIcon.visible = !path;
        });
    }

    _volumeStreams() {
        const own = this._player ? this._audio.streamsFor(this._player.appTokens) : [];
        if (own.length)
            return own;
        const sink = this._audio.defaultSink;
        return sink ? [sink] : [];
    }

    _toggleMute() {
        this._audio.toggleMute(this._volumeStreams());
    }

    _syncAudio() {
        const own = this._player ? this._audio.streamsFor(this._player.appTokens) : [];
        const streams = this._volumeStreams();
        const level = this._audio.level(streams);
        this._volumeRow.visible = this.options.volume !== false && level !== null;
        if (level !== null) {
            showLevel(this._slider, level);
            const muted = streams.every(s => s.is_muted) || level === 0;
            this._mute.child.icon_name = muted ? 'audio-volume-muted-symbolic'
                : level < 0.34 ? 'audio-volume-low-symbolic' : level < 0.67 ? 'audio-volume-medium-symbolic' : 'audio-volume-high-symbolic';
            const who = own.length ? this._player.identity : 'Geral';
            this._volumeLabel.text = `${who} · ${Math.round(level * 100)}%`;
        }
        this._syncOthers();
    }

    _syncOthers() {
        if (this.options.others === false)
            return;
        const players = this._mpris.list.filter(p => p !== this._player);
        const known = this._mpris.list.map(p => p.appTokens);
        const loose = [];
        for (const stream of this._audio.streams) {
            const tokens = appTokens(stream.name, stream.application_id, stream.icon_name);
            if (known.some(k => sameApp(k, tokens)))
                continue;
            if (!loose.some(s => s.name === stream.name))
                loose.push(stream);
        }

        const key = [...players.map(p => `${p.busName}|${p.track.title}|${p.playing}`), ...loose.map(s => `sound|${s.name}`)].join('\n');
        if (key !== this._othersKey) {
            this._othersKey = key;
            this._others.destroy_all_children();
            this._looseSliders = [];
            if (players.length || loose.length)
                this._others.add_child(label('Também tocando', 'mylinux-media-others-title'));
            players.slice(0, 4).forEach(p => this._others.add_child(this._playerRow(p)));
            loose.slice(0, 4).forEach(s => this._others.add_child(this._soundRow(s)));
        }
        for (const {slider, name} of this._looseSliders ?? []) {
            const level = this._audio.level(this._audio.streams.filter(s => s.name === name));
            if (level !== null)
                showLevel(slider, level);
        }
    }

    _playerRow(player) {
        const row = new St.Button({style_class: 'mylinux-media-other', can_focus: false, x_expand: true, accessible_name: `Mostrar ${player.track.title}`});
        const box = new St.BoxLayout({x_expand: true});
        const size = this.px(34);
        const art = new St.Widget({style_class: 'mylinux-media-art mylinux-media-art-small', width: size, height: size, layout_manager: new Clutter.BinLayout()});
        const icon = new St.Icon({icon_name: 'audio-x-generic-symbolic', style_class: 'mylinux-media-art-icon-small'});
        art.add_child(icon);
        artPath(player.track.art, this._cancellable, path => {
            art.style = artStyle(path);
            icon.visible = !path;
        });
        const texts = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, x_expand: true, y_align: Clutter.ActorAlign.CENTER});
        const {title, artist} = player.track;
        texts.add_child(new St.Label({text: title, style_class: 'mylinux-media-other-title'}));
        texts.add_child(new St.Label({text: [player.identity, artist].filter(Boolean).join(' · '), style_class: 'mylinux-media-other-sub'}));
        const toggle = iconButton(player.playing ? 'media-playback-pause-symbolic' : 'media-playback-start-symbolic',
            () => player.call('PlayPause'), 'mylinux-button mylinux-small', 'Tocar ou pausar');
        box.add_child(art);
        box.add_child(texts);
        box.add_child(toggle);
        row.child = box;
        row.connect('clicked', () => this._pick(player));
        return row;
    }

    _soundRow(stream) {
        const box = new St.BoxLayout({style_class: 'mylinux-media-other'});
        box.add_child(new St.Icon({icon_name: stream.icon_name || 'audio-x-generic-symbolic', style_class: 'mylinux-media-other-icon', y_align: Clutter.ActorAlign.CENTER}));
        box.add_child(new St.Label({text: stream.name, style_class: 'mylinux-media-other-title', y_align: Clutter.ActorAlign.CENTER, x_expand: true}));
        const slider = volumeSlider(this._audio.level([stream]) ?? 0, `Volume de ${stream.name}`);
        slider.width = this.px(110);
        slider.connect('notify::value', () => {
            if (!slider.quiet)
                this._audio.setLevel(this._audio.streams.filter(s => s.name === stream.name), slider.value);
        });
        box.add_child(slider);
        this._looseSliders.push({slider, name: stream.name});
        return box;
    }

    _tick() {
        const player = this._player;
        if (!player)
            return;
        const {length} = player.track;
        const position = player.position;
        if (length > 0) {
            this._bar.set(position / length);
            this._elapsed.text = minutesText(position);
            this._length.text = minutesText(length);
        } else {
            this._bar.set(0);
            this._elapsed.text = '';
            this._length.text = '';
        }

        const lines = this._lyrics?.lines ?? [];
        if (!lines.length)
            return;
        const index = currentLine(lines, position);
        if (index === this._lineIndex)
            return;
        this._lineIndex = index;
        const text = i => (i >= 0 && i < lines.length ? lines[i].text || '♪' : '');
        this._showLines([text(index - 1), index < 0 ? '♪' : text(index), text(index + 1)]);
        this._lyricLine = index >= 0 ? lines[index].text : '';
        this.changed();
    }

    _showLines(texts) {
        this._lines.forEach((line, i) => {
            line.text = texts[i];
        });
        if (this.roles)
            this._lines[1].style = `color: ${this.roles.primary};`;
    }

    destroy() {
        this._cancellable.cancel();
        this._mpris.disconnectObject(this);
        this._audio.disconnectObject(this);
        releaseMpris();
        releaseAppAudio();
        super.destroy();
    }
}
