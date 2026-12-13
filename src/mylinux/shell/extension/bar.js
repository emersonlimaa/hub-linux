import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {CaffeineModule, releaseCaffeine} from './bar/caffeine.js';
import {ClaudeModule} from './bar/claude.js';
import {DownloadsModule} from './bar/downloads.js';
import {GamesModule} from './bar/games.js';
import {PhoneModule} from './bar/phone.js';
import {SmartHomeModule} from './bar/smarthome.js';
import {MediaModule, NetSpeedModule, ResourcesModule, WeatherModule} from './bar/system.js';
import {TodayModule} from './bar/today.js';
import {interfaceSettings, paletteRoles, readJson} from './settings.js';

const TYPES = {
    media: MediaModule,
    resources: ResourcesModule,
    weather: WeatherModule,
    netspeed: NetSpeedModule,
    caffeine: CaffeineModule,
    claude: ClaudeModule,
    downloads: DownloadsModule,
    games: GamesModule,
    smarthome: SmartHomeModule,
    today: TodayModule,
    phone: PhoneModule,
};

const FIRST_POSITION = {left: 1, center: 1, right: 0};
const DEFAULT_BOX = 'right';

export class BarManager {
    constructor(settings) {
        this._settings = settings;
        this._modules = [];
        this._interface = interfaceSettings();
        this._settings.connectObject('changed::bar', () => this._rebuild(), 'changed::palette', () => this._rebuild(), this);
        this._interface.connectObject('changed::color-scheme', () => this._rebuild(), this);
        this._rebuild();
    }

    destroy() {
        this._settings.disconnectObject(this);
        this._interface.disconnectObject(this);
        this._clear();
        releaseCaffeine();
    }

    _clear() {
        this._modules.forEach(m => m.destroy());
        this._modules = [];
    }

    _rebuild() {
        this._clear();
        const modules = readJson(this._settings, 'bar', {}).modules;
        const roles = paletteRoles(this._settings, this._interface);
        const nextPosition = {...FIRST_POSITION};
        for (const config of Array.isArray(modules) ? modules : []) {
            const Type = TYPES[config.type];
            if (!config.enabled || !Type)
                continue;
            const box = Object.hasOwn(FIRST_POSITION, config.box) ? config.box : DEFAULT_BOX;
            try {
                const module = new Type(config, {roles, state: {}});
                Main.panel.addToStatusArea(`mylinux-${config.type}`, module.button, nextPosition[box]++, box);
                this._modules.push(module);
            } catch (e) {
                console.error(`MyLinux: módulo da barra ${config.type}: ${e.message}`);
            }
        }
    }
}
