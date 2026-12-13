import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import St from 'gi://St';

import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {BarModule, cacheFile, nowSeconds, readJsonFile} from './module.js';

const GAMES_FILE = cacheFile('games.json');
const STALE_SECONDS = 60;
const REFRESH_SECONDS = 5;

function duration(seconds) {
    const minutes = Math.max(0, Math.floor(seconds / 60));
    return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, '0')}`;
}

function hasFraction(download) {
    return download.fraction !== null && download.fraction !== undefined;
}

function percent(fraction) {
    return `${Math.round(fraction * 100)}%`;
}

function playtime(minutes) {
    const value = Number(minutes);
    if (value >= 60)
        return `${Math.floor(value / 60)} h`;
    return value > 0 ? `${value} min` : '';
}

function openUri(uri) {
    try {
        Gio.AppInfo.launch_default_for_uri(uri, global.create_app_launch_context(0, -1));
    } catch (e) {
        console.error(`MyLinux: jogos: ${uri}: ${e.message}`);
    }
}

function liveActivity(data, now) {
    const alive = Boolean(data) && now - (Number(data.updated) || 0) < STALE_SECONDS;
    return {
        playing: alive ? data.playing ?? null : null,
        downloading: alive && Array.isArray(data.downloading) ? data.downloading : [],
    };
}

function barText({playing, downloading}, now) {
    if (playing)
        return `${playing.name} · ${duration(now - (Number(playing.since) || now))}`;
    if (!downloading.length)
        return '';
    const [first] = downloading;
    const extra = downloading.length > 1 ? ` +${downloading.length - 1}` : '';
    return `${first.name}${hasFraction(first) ? ` ${percent(first.fraction)}` : ''}${extra}`;
}

export class GamesModule extends BarModule {
    constructor(config, context) {
        super(config, context);
        this.icon('input-gaming-symbolic');
        this._label = this.label('', 'mylinux-bar-label mylinux-bar-numbers');
        this._label.visible = false;
        this._data = null;
        this.button.menu.connect('open-state-changed', (_menu, open) => {
            if (open)
                this._fillMenu();
        });
        this.watchFile(GAMES_FILE, () => this._sync());
        this.every(REFRESH_SECONDS, () => this._sync());
    }

    _sync() {
        this._data = readJsonFile(GAMES_FILE);
        const now = nowSeconds();
        const text = barText(liveActivity(this._data, now), now);
        this._label.text = text;
        this._label.visible = text !== '';
        this.button.visible = this.options.always !== false || text !== '';
        this.button.accessible_name = text ? `Jogos: ${text}` : 'Jogos';
        if (!this.button.menu.isOpen)
            this._fillMenu();
    }

    _addItem(text, detail, onActivate) {
        const item = new PopupMenu.PopupMenuItem(text, {reactive: Boolean(onActivate), can_focus: Boolean(onActivate)});
        if (detail) {
            item.add_child(new St.Label({
                text: detail, x_expand: true, x_align: Clutter.ActorAlign.END, y_align: Clutter.ActorAlign.CENTER,
                style_class: 'mylinux-bar-menu-dim',
            }));
        }
        if (onActivate)
            item.connect('activate', onActivate);
        this.button.menu.addMenuItem(item);
    }

    _addSection(title) {
        this.button.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem(title));
    }

    _fillMenu() {
        this.button.menu.removeAll();
        const data = this._data;
        if (!data) {
            this._addItem('O serviço do MyLinux ainda não leu a Steam', null, null);
            return;
        }
        if (data.steam === false)
            this._addItem('A Steam não foi achada neste PC', null, null);
        const now = nowSeconds();
        const {playing, downloading} = liveActivity(data, now);
        if (playing) {
            this._addSection('Jogando agora');
            this._addItem(playing.name, `há ${duration(now - (Number(playing.since) || now))}`, null);
        }
        if (downloading.length) {
            this._addSection('Baixando');
            for (const download of downloading)
                this._addItem(download.name, hasFraction(download) ? percent(download.fraction) : 'na fila', null);
        }
        const recent = (Array.isArray(data.recent) ? data.recent : []).filter(game => game.id !== data.playing?.id);
        if (recent.length) {
            this._addSection('Continuar jogando');
            for (const game of recent)
                this._addItem(game.name, playtime(game.minutes), () => openUri(`steam://rungameid/${game.id}`));
        }
        this.button.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._addItem('Abrir a Steam', null, () => openUri('steam://open/main'));
    }
}
