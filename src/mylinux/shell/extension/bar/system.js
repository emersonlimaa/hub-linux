import GLib from 'gi://GLib';

import {readFile} from '../desk/base.js';
import {SystemWidget, WeatherWidget} from '../desk/info.js';
import {MediaWidget} from '../desk/media.js';
import {BarModule, formatSpeed} from './module.js';

const VIRTUAL_INTERFACES = /^(lo|veth|docker|br-|virbr|vmnet|tun|tap|wg)/;
const NET_SAMPLE_SECONDS = 2;

export class MediaModule extends BarModule {
    constructor(config, context) {
        super(config, context);
        this._icon = this.icon('audio-x-generic-symbolic');
        this._label = this.label('', 'mylinux-bar-label', true);
        this._label.style = `max-width: ${Math.max(6, this.options.maxWidth ?? 20)}em;`;
        this._widget = this.embed(MediaWidget, {type: 'media', options: {lyrics: this.options.lyrics !== false}});
        this._widget.onChange = () => this._sync();
        this._sync();
    }

    _sync() {
        const player = this._widget.player;
        this.button.visible = Boolean(player);
        if (!player)
            return;
        const {title, artist} = player.track;
        const lyricLine = this.options.lyricsInBar !== false && player.playing ? this._widget.lyricLine : '';
        this._label.text = lyricLine || (artist ? `${title} · ${artist}` : title);
        this._icon.icon_name = player.playing ? 'media-playback-start-symbolic' : 'media-playback-pause-symbolic';
    }
}

export class ResourcesModule extends BarModule {
    constructor(config, context) {
        super(config, context);
        this._label = this.label('', 'mylinux-bar-label mylinux-bar-numbers');
        this._widget = this.embed(SystemWidget, {
            type: 'system',
            options: {look: 'bars', cpu: true, ram: true, disk: true, temp: true, battery: true},
        });
        this._widget.onChange = () => this._sync();
    }

    _sync() {
        const values = this._widget.values;
        const percent = key => `${Math.round((values[key]?.fraction ?? 0) * 100)}%`;
        const parts = [];
        if (this.options.cpu !== false && values.cpu)
            parts.push(`CPU ${percent('cpu')}`);
        if (this.options.ram !== false && values.ram)
            parts.push(`RAM ${percent('ram')}`);
        if (this.options.temp && values.temp)
            parts.push(values.temp.text);
        this._label.text = parts.join('  ');
    }
}

export class WeatherModule extends BarModule {
    constructor(config, context) {
        super(config, context);
        this._icon = this.icon('weather-clear-symbolic');
        this._label = this.label('--°');
        const {city, lat, lon} = this.options;
        this._widget = this.embed(WeatherWidget, {type: 'weather', options: {city, lat, lon, forecast: true}});
        this._widget.onChange = () => {
            const current = this._widget.current;
            this._icon.icon_name = current.icon;
            this._label.text = current.temperature;
        };
    }
}

function networkTotals() {
    let received = 0;
    let sent = 0;
    for (const line of readFile('/proc/net/dev').split('\n').slice(2)) {
        const [name, rest] = line.split(':');
        if (!rest || VIRTUAL_INTERFACES.test(name.trim()))
            continue;
        const fields = rest.trim().split(/\s+/).map(Number);
        received += fields[0];
        sent += fields[8];
    }
    return {received, sent};
}

export class NetSpeedModule extends BarModule {
    constructor(config, context) {
        super(config, context, {menu: false});
        this._label = this.label('', 'mylinux-bar-label mylinux-bar-numbers mylinux-bar-net');
        this._last = null;
        this.every(NET_SAMPLE_SECONDS, () => this._update());
    }

    _update() {
        const {received, sent} = networkTotals();
        const now = GLib.get_monotonic_time() / 1e6;
        if (this._last) {
            const seconds = Math.max(0.5, now - this._last.at);
            const down = formatSpeed(Math.max(0, received - this._last.received) / seconds);
            const up = formatSpeed(Math.max(0, sent - this._last.sent) / seconds);
            this._label.text = `↓ ${down}  ↑ ${up}`;
        }
        this._last = {received, sent, at: now};
    }
}
