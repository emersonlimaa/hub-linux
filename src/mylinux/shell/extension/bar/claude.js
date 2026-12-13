import GLib from 'gi://GLib';

import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {BarModule, cacheFile, readJsonFile} from './module.js';

const USAGE_FILE = cacheFile('claude-usage.json');
const STALE_MICROSECONDS = 5 * 60 * 1e6;
const REFRESH_SECONDS = 60;
const DETAIL_ROWS = ['tokens', 'detail', 'sessions', 'models'];

function compact(tokens) {
    if (tokens >= 1e6)
        return `${(tokens / 1e6).toFixed(1).replace('.', ',')} M`;
    if (tokens >= 1e3)
        return `${Math.round(tokens / 1e3)} mil`;
    return String(tokens);
}

function clock(iso) {
    const date = GLib.DateTime.new_from_iso8601(iso, null);
    return date ? date.to_local().format('%H:%M') : '';
}

function isFresh(data) {
    const updated = data?.updated ? GLib.DateTime.new_from_iso8601(data.updated, null) : null;
    return Boolean(updated) && GLib.DateTime.new_now_utc().difference(updated) <= STALE_MICROSECONDS;
}

export class ClaudeModule extends BarModule {
    constructor(config, context) {
        super(config, context);
        this._label = this.label('Claude', 'mylinux-bar-label mylinux-bar-numbers');
        this._rows = {};
        for (const key of ['window', ...DETAIL_ROWS]) {
            const item = new PopupMenu.PopupMenuItem('', {reactive: false, can_focus: false});
            item.label.clutter_text.line_wrap = true;
            this.button.menu.addMenuItem(item);
            this._rows[key] = item;
        }
        this.watchFile(USAGE_FILE, () => this._sync());
        this.every(REFRESH_SECONDS, () => this._sync());
    }

    _setDetailsVisible(visible) {
        DETAIL_ROWS.forEach(key => (this._rows[key].visible = visible));
    }

    _sync() {
        const data = readJsonFile(USAGE_FILE);
        if (!isFresh(data)) {
            this._label.text = 'Claude –';
            this._rows.window.label.text = 'Sem dados: o serviço do MyLinux calcula o uso enquanto este módulo está ligado';
            this._setDetailsVisible(false);
            return;
        }
        this._setDetailsVisible(true);
        this._showUsage(data, Number(this.options.limit) || 0);
    }

    _showUsage(data, limit) {
        const tokens = data.tokens ?? 0;
        const percent = limit > 0 ? Math.round(tokens / limit * 100) : 0;
        this._label.text = limit > 0 ? `Claude ${Math.min(999, percent)}%` : `Claude ${compact(tokens)}`;
        this._rows.window.label.text = data.reset
            ? `Janela de 5 horas: das ${clock(data.start)} às ${clock(data.reset)}`
            : 'Nenhuma janela aberta agora';
        this._rows.tokens.label.text = limit > 0
            ? `${compact(tokens)} de ${compact(limit)} tokens (${percent}%)`
            : `${compact(tokens)} tokens em ${data.messages ?? 0} respostas`;
        this._rows.detail.label.text =
            `Entrada ${compact(data.input ?? 0)} · saída ${compact(data.output ?? 0)} · cache novo ${compact(data.cache_creation ?? 0)}`;
        const sessions = data.sessions ?? 0;
        this._rows.sessions.label.text = sessions === 1 ? '1 sessão aberta' : `${sessions} sessões abertas`;
        const models = Object.entries(data.models ?? {}).map(([name, n]) => `${name.replace(/^claude-/, '')} ${compact(n)}`);
        this._rows.models.label.text = models.join(' · ');
        this._rows.models.visible = models.length > 0;
    }
}
