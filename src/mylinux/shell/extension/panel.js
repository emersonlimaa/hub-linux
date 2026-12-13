import GLib from 'gi://GLib';
import Shell from 'gi://Shell';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {interfaceSettings, prefersDark, readJson} from './settings.js';

const BLUR_EFFECT = 'mylinux-blur';
const GLASS_OPACITY = 0.35;

function rgba(hex, opacity) {
    const value = /^#[0-9a-f]{6}$/i.test(hex ?? '') ? hex : '#000000';
    const [r, g, b] = [1, 3, 5].map(i => parseInt(value.slice(i, i + 2), 16));
    return `rgba(${r}, ${g}, ${b}, ${Math.max(0, Math.min(1, opacity ?? 1))})`;
}

function panelStyle(config, color) {
    switch (config.style) {
    case 'color':
        return `background-color: ${rgba(color, config.opacity)};`;
    case 'transparent':
        return 'background-color: transparent;';
    case 'floating':
        return `background-color: ${rgba(color, config.opacity)}; margin: 6px 10px 0 10px; border-radius: 14px;`;
    case 'glass':
        return `background-color: ${rgba(color, (config.opacity ?? 1) * GLASS_OPACITY)};`;
    default:
        return null;
    }
}

export class PanelStyler {
    constructor(settings) {
        this._settings = settings;
        this._interface = interfaceSettings();
        this._settings.connectObject('changed::panel', () => this._apply(), this);
        this._interface.connectObject('changed::color-scheme', () => this._apply(), this);
        Main.overview.connectObject('hidden', () => this._applyAfterOverview(), this);
        this._apply();
    }

    destroy() {
        this._settings.disconnectObject(this);
        this._interface.disconnectObject(this);
        Main.overview.disconnectObject(this);
        if (this._idleId) {
            GLib.source_remove(this._idleId);
            this._idleId = 0;
        }
        this._settings = null;
        this._interface = null;
        Main.panel.style = null;
        this._setBlur(false);
    }

    _applyAfterOverview() {
        if (this._idleId)
            return;
        this._idleId = GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this._idleId = 0;
            this._apply();
            return GLib.SOURCE_REMOVE;
        });
    }

    _apply() {
        const config = readJson(this._settings, 'panel', {});
        const color = prefersDark(this._interface) ? config.color_dark : config.color_light;
        Main.panel.style = panelStyle(config, color);
        this._setBlur(config.style === 'glass');
    }

    _setBlur(on) {
        const current = Main.panel.get_effect(BLUR_EFFECT);
        if (on && !current)
            Main.panel.add_effect_with_name(BLUR_EFFECT, new Shell.BlurEffect({mode: Shell.BlurMode.BACKGROUND, radius: 40, brightness: 0.9}));
        else if (!on && current)
            Main.panel.remove_effect(current);
    }
}
