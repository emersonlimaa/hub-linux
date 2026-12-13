import AccountsService from 'gi://AccountsService';
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as SystemActions from 'resource:///org/gnome/shell/misc/systemActions.js';
import {Avatar} from 'resource:///org/gnome/shell/ui/userWidget.js';

import {DAYS, DesktopWidget, MONTHS, canvas, drawRing, fetchJson, iconButton, label, progressBar, readFile, setSource} from './base.js';

const WEEKDAY_INITIALS = ['D', 'S', 'T', 'Q', 'Q', 'S', 'S'];
const TEXT_ALIGNMENTS = ['left', 'center', 'right'];
const FONT_WEIGHTS = {thin: 300, normal: 400, bold: 700};

export class CalendarWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        this._title = label('', 'mylinux-calendar-title');
        this._layout = new Clutter.GridLayout({column_homogeneous: true, row_homogeneous: true});
        this._grid = new St.Widget({layout_manager: this._layout, style_class: 'mylinux-calendar-grid'});
        this.actor.add_child(this._title);
        this.actor.add_child(this._grid);
        this._day = '';
        this.every(60, () => this._draw());
    }

    _draw() {
        const now = GLib.DateTime.new_now_local();
        const key = now.format('%F');
        if (key === this._day)
            return;
        this._day = key;

        const month = MONTHS[now.get_month() - 1];
        this._title.text = `${month[0].toUpperCase()}${month.slice(1)} de ${now.get_year()}`;
        this._grid.destroy_all_children();

        WEEKDAY_INITIALS.forEach((name, column) =>
            this._layout.attach(label(name, 'mylinux-calendar-weekday'), column, 0, 1, 1));

        const first = GLib.DateTime.new_local(now.get_year(), now.get_month(), 1, 0, 0, 0);
        const offset = first.get_day_of_week() % 7;
        const days = GLib.Date.get_days_in_month(now.get_month(), now.get_year());
        for (let day = 1; day <= days; day++) {
            const cell = offset + day - 1;
            const today = day === now.get_day_of_month();
            const styleClass = today
                ? 'mylinux-calendar-day mylinux-calendar-today'
                : 'mylinux-calendar-day';
            const actor = label(String(day), styleClass, {x_align: Clutter.ActorAlign.CENTER});
            if (today)
                actor.style = this.accentStyle();
            this._layout.attach(actor, cell % 7, 1 + Math.floor(cell / 7), 1, 1);
        }
    }
}

export class NoteWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        this.actor.add_style_class_name(`note-${this.options.color ?? 'yellow'}`);
        if (this.options.title)
            this.actor.add_child(label(this.options.title, 'mylinux-note-title'));
        this.actor.add_child(label(this.options.text ?? '', 'mylinux-note-text'));
    }
}

const KNOWN_CPU_SENSORS = ['coretemp', 'k10temp', 'zenpower', 'cpu_thermal', 'acpitz'];
const OPTIONAL_METRICS = ['temp', 'battery'];

function childPaths(base) {
    const paths = [];
    try {
        const children = Gio.File.new_for_path(base).enumerate_children('standard::name', 0, null);
        let info;
        while ((info = children.next_file(null)))
            paths.push(`${base}/${info.get_name()}`);
    } catch {}
    return paths;
}

function cpuTemperatureFile() {
    let best = null;
    for (const path of childPaths('/sys/class/hwmon')) {
        const rank = KNOWN_CPU_SENSORS.indexOf(readFile(`${path}/name`).trim());
        const file = `${path}/temp1_input`;
        if (rank >= 0 && (!best || rank < best.rank) && GLib.file_test(file, GLib.FileTest.EXISTS))
            best = {rank, file};
    }
    return best?.file ?? null;
}

function batteryDir() {
    return childPaths('/sys/class/power_supply').find(path => readFile(`${path}/type`).trim() === 'Battery') ?? null;
}

function readMeminfo() {
    const memory = {};
    for (const line of readFile('/proc/meminfo').split('\n')) {
        const [name, value] = line.split(':');
        if (value)
            memory[name] = parseInt(value, 10);
    }
    return memory;
}

const METRICS = [
    ['cpu', 'Processador', 'CPU'],
    ['ram', 'Memória', 'RAM'],
    ['disk', 'Disco', 'Disco'],
    ['temp', 'Temperatura', 'Temp.'],
    ['battery', 'Bateria', 'Bateria'],
];

export class SystemWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        this._tiles = (this.options.look ?? 'bars') === 'blocks';
        this._rows = {};
        this.values = {};
        this._temperatureFile = this.options.temp ? cpuTemperatureFile() : null;
        this._battery = this.options.battery ? batteryDir() : null;

        const container = this._tiles
            ? new St.BoxLayout({style_class: 'mylinux-tiles'})
            : this.actor;
        if (this._tiles)
            this.actor.add_child(container);

        for (const [key, name, short] of METRICS) {
            if (this._showsMetric(key))
                this._rows[key] = this._tiles ? this._tile(container, short) : this._bar(name);
        }
        this._cpu = null;
        this.every(2, () => this._update());
    }

    _showsMetric(key) {
        const option = this.options[key];
        if (option === false || (option === undefined && OPTIONAL_METRICS.includes(key)))
            return false;
        if (key === 'temp')
            return Boolean(this._temperatureFile);
        if (key === 'battery')
            return Boolean(this._battery);
        return true;
    }

    _bar(name) {
        const row = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-system-row'});
        const header = new St.BoxLayout();
        header.add_child(label(name, 'mylinux-system-name', {x_expand: true}));
        const value = label('…', 'mylinux-system-value');
        header.add_child(value);
        const bar = progressBar(this);
        row.add_child(header);
        row.add_child(bar.actor);
        this.actor.add_child(row);
        return {
            set: (fraction, text) => {
                value.text = text;
                bar.set(fraction);
            },
        };
    }

    _tile(container, name) {
        const tile = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-tile'});
        const size = this.px(76);
        const data = {fraction: 0, text: '…'};
        const ring = canvas(size, size, (cr, w, h) => {
            const colors = this.colors();
            const stroke = w * 0.1;
            drawRing(cr, w / 2, h / 2, w / 2 - stroke, stroke, data.fraction, colors);
            setSource(cr, colors.fg);
            cr.selectFontFace('Sans', 0, 1);
            cr.setFontSize(w * 0.2);
            const extents = cr.textExtents(data.text);
            cr.moveTo(w / 2 - extents.width / 2 - extents.xBearing, h / 2 - extents.height / 2 - extents.yBearing);
            cr.showText(data.text);
        });
        tile.add_child(ring);
        tile.add_child(label(name, 'mylinux-tile-name', {x_align: Clutter.ActorAlign.CENTER}));
        container.add_child(tile);
        return {
            set: (fraction, text) => {
                data.fraction = fraction;
                data.text = text;
                ring.queue_repaint();
            },
        };
    }

    _set(key, fraction, text) {
        this._rows[key]?.set(fraction, text);
        this.values[key] = {fraction, text};
        this.changed();
    }

    _update() {
        this._updateCpu();
        this._updateMemory();
        this._updateDisk();
        this._updateTemperature();
        this._updateBattery();
    }

    _percentOr(used, text) {
        return this._tiles ? `${Math.round(used * 100)}%` : text;
    }

    _updateCpu() {
        const fields = readFile('/proc/stat').split('\n')[0].trim().split(/\s+/).slice(1).map(Number);
        if (fields.length < 5)
            return;
        const idle = fields[3] + (fields[4] ?? 0);
        const total = fields.reduce((a, b) => a + b, 0);
        if (this._cpu) {
            const used = 1 - (idle - this._cpu.idle) / Math.max(1, total - this._cpu.total);
            this._set('cpu', used, `${Math.round(used * 100)}%`);
        }
        this._cpu = {idle, total};
    }

    _updateMemory() {
        const memory = readMeminfo();
        if (!memory.MemTotal)
            return;
        const used = 1 - (memory.MemAvailable ?? memory.MemFree) / memory.MemTotal;
        const gib = kb => (kb / 1048576).toFixed(1);
        this._set('ram', used, this._percentOr(used, `${gib(memory.MemTotal - memory.MemAvailable)} de ${gib(memory.MemTotal)} GB`));
    }

    _updateDisk() {
        try {
            const info = Gio.File.new_for_path('/').query_filesystem_info('filesystem::size,filesystem::free', null);
            const size = info.get_attribute_uint64('filesystem::size');
            const free = info.get_attribute_uint64('filesystem::free');
            if (size > 0) {
                const used = 1 - free / size;
                this._set('disk', used, this._percentOr(used, `${Math.round(free / 1e9)} GB livres`));
            }
        } catch {}
    }

    _updateTemperature() {
        if (!this._temperatureFile)
            return;
        const celsius = parseInt(readFile(this._temperatureFile), 10) / 1000;
        if (Number.isFinite(celsius))
            this._set('temp', celsius / 100, `${Math.round(celsius)}°C`);
    }

    _updateBattery() {
        if (!this._battery)
            return;
        const capacity = parseInt(readFile(`${this._battery}/capacity`), 10);
        if (!Number.isFinite(capacity))
            return;
        const charging = readFile(`${this._battery}/status`).trim() === 'Charging' ? ' carregando' : '';
        this._set('battery', capacity / 100, this._tiles ? `${capacity}%` : `${capacity}%${charging}`);
    }
}

const WEATHER = [
    [[0], 'Céu limpo', 'weather-clear'],
    [[1], 'Quase limpo', 'weather-clear'],
    [[2], 'Parcialmente nublado', 'weather-few-clouds'],
    [[3], 'Nublado', 'weather-overcast'],
    [[45, 48], 'Neblina', 'weather-fog'],
    [[51, 53, 55, 56, 57], 'Garoa', 'weather-showers-scattered'],
    [[61, 63, 65, 66, 67, 80, 81, 82], 'Chuva', 'weather-showers'],
    [[71, 73, 75, 77, 85, 86], 'Neve', 'weather-snow'],
    [[95, 96, 99], 'Trovoada', 'weather-storm'],
];

export function weatherInfo(code) {
    return WEATHER.find(([codes]) => codes.includes(code)) ?? WEATHER[0];
}

export class WeatherWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        this._place = label(this.options.city || 'Clima', 'mylinux-weather-place');
        const line = new St.BoxLayout({style_class: 'mylinux-weather-line'});
        this._icon = new St.Icon({icon_name: 'weather-clear-symbolic', style_class: 'mylinux-weather-icon'});
        this._temperature = label('--°', 'mylinux-weather-temp');
        line.add_child(this._icon);
        line.add_child(this._temperature);
        this._summary = label('', 'mylinux-weather-summary');
        this.actor.add_child(this._place);
        this.actor.add_child(line);
        this.actor.add_child(this._summary);
        this._days = new St.BoxLayout({style_class: 'mylinux-forecast'});
        if (this.options.forecast)
            this.actor.add_child(this._days);

        if (this.options.lat === undefined || this.options.lat === null) {
            this._summary.text = 'Escolha a cidade no MyLinux';
            return;
        }
        this._cancellable = new Gio.Cancellable();
        this.every(30 * 60, () => this._fetch());
    }

    _fetch() {
        const {lat, lon} = this.options;
        const days = this.options.forecast ? 5 : 1;
        const url = 'https://api.open-meteo.com/v1/forecast' +
            `?latitude=${lat}&longitude=${lon}&current=temperature_2m,weather_code,is_day` +
            `&daily=weather_code,temperature_2m_max,temperature_2m_min&timezone=auto&forecast_days=${days}`;
        fetchJson(url, this._cancellable, (data, error) => {
            if (error || !data)
                this._summary.text = 'Sem conexão com o serviço do clima';
            else
                this._show(data);
        });
    }

    _show(data) {
        const current = data.current ?? {};
        const [, text, icon] = weatherInfo(current.weather_code ?? 0);
        const night = current.is_day === 0 && icon === 'weather-clear' ? '-night' : '';
        this._icon.icon_name = `${icon}${night}-symbolic`;
        this._temperature.text = `${Math.round(current.temperature_2m)}°`;
        const daily = data.daily ?? {};
        const max = daily.temperature_2m_max?.[0];
        const min = daily.temperature_2m_min?.[0];
        this._summary.text = max !== undefined ? `${text} · ${Math.round(max)}° / ${Math.round(min)}°` : text;
        this.current = {temperature: this._temperature.text, icon: this._icon.icon_name, summary: text};
        this.changed();

        this._days.destroy_all_children();
        if (!this.options.forecast)
            return;
        (daily.time ?? []).slice(1).forEach((day, index) => {
            const [year, month, dayOfMonth] = day.split('-').map(Number);
            const date = GLib.DateTime.new_local(year, month, dayOfMonth, 12, 0, 0);
            const column = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-forecast-day'});
            column.add_child(label(DAYS[date.get_day_of_week() % 7].slice(0, 3), 'mylinux-forecast-name', {x_align: Clutter.ActorAlign.CENTER}));
            const [, , dayIcon] = weatherInfo(daily.weather_code?.[index + 1] ?? 0);
            column.add_child(new St.Icon({icon_name: `${dayIcon}-symbolic`, style_class: 'mylinux-forecast-icon', x_align: Clutter.ActorAlign.CENTER}));
            const high = Math.round(daily.temperature_2m_max?.[index + 1]);
            const low = Math.round(daily.temperature_2m_min?.[index + 1]);
            column.add_child(label(`${high}° ${low}°`, 'mylinux-forecast-temp', {x_align: Clutter.ActorAlign.CENTER}));
            this._days.add_child(column);
        });
    }

    destroy() {
        this._cancellable?.cancel();
        super.destroy();
    }
}

export class PhotoWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        const path = this.options.render || this.options.path || '';
        const file = Gio.File.new_for_path(path);
        const photo = new St.Widget({
            style_class: this.options.render ? 'mylinux-photo-shaped' : 'mylinux-photo-image',
            width: this.px(this.options.width ?? 300),
            height: this.px(this.options.height ?? 200),
        });
        if (path && file.query_exists(null))
            photo.style = `background-image: url("${file.get_uri()}");`;
        else
            this.actor.add_child(label('Escolha a foto no MyLinux', 'mylinux-photo-empty'));
        this.actor.add_child(photo);
    }
}

export class TextWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        const align = TEXT_ALIGNMENTS.includes(this.options.align) ? this.options.align : 'left';
        const weight = FONT_WEIGHTS[this.options.weight] ?? FONT_WEIGHTS.normal;
        let style = `font-size: ${this.options.size ?? 2}em; font-weight: ${weight}; text-align: ${align};`;
        if (this.options.accent && this.roles)
            style += `color: ${this.roles.primary};`;
        else if (this.options.accent)
            this.actor.add_style_class_name('mylinux-text-accent');
        const text = label(this.options.text ?? '', 'mylinux-text-content', {style});
        this.actor.add_child(text);
    }
}

function uptimeText() {
    const seconds = parseFloat(readFile('/proc/uptime').split(' ')[0]);
    if (!Number.isFinite(seconds))
        return '';
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor(seconds % 86400 / 3600);
    const minutes = Math.floor(seconds % 3600 / 60);
    if (days > 0)
        return `ligado há ${days} d ${hours} h`;
    if (hours > 0)
        return `ligado há ${hours} h ${minutes} min`;
    return `ligado há ${minutes} min`;
}

export class UserWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        const manager = AccountsService.UserManager.get_default();
        this._user = manager.get_user(GLib.get_user_name());

        const top = new St.BoxLayout({style_class: 'mylinux-user-top'});
        this._avatar = new Avatar(this._user, {iconSize: this.px(64), styleClass: 'mylinux-user-avatar'});
        top.add_child(this._avatar);
        const names = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, y_align: Clutter.ActorAlign.CENTER});
        this._name = label('', 'mylinux-user-name');
        names.add_child(this._name);
        names.add_child(label(`${GLib.get_user_name()}@${GLib.get_host_name()}`, 'mylinux-user-host'));
        this._uptime = label('', 'mylinux-user-uptime');
        names.add_child(this._uptime);
        top.add_child(names);
        this.actor.add_child(top);

        const actions = SystemActions.getDefault();
        const buttons = new St.BoxLayout({style_class: 'mylinux-user-buttons', x_align: Clutter.ActorAlign.CENTER});
        buttons.add_child(iconButton('system-lock-screen-symbolic', () => actions.activateLockScreen(),
            'mylinux-button mylinux-pill', 'Bloquear'));
        buttons.add_child(iconButton('org.gnome.Settings-symbolic', () => {
            Shell.AppSystem.get_default().lookup_app('org.gnome.Settings.desktop')?.activate();
        }, 'mylinux-button mylinux-pill', 'Configurações'));
        const power = iconButton('system-shutdown-symbolic', () => actions.activatePowerOff(),
            'mylinux-button mylinux-pill mylinux-primary', 'Desligar');
        power.style = this.accentStyle();
        buttons.add_child(power);
        this.actor.add_child(buttons);

        this._user.connectObject('notify::is-loaded', () => this._sync(), 'changed', () => this._sync(), this);
        this._sync();
        this.every(60, () => {
            this._uptime.text = uptimeText();
        });
    }

    _sync() {
        if (!this._user.is_loaded)
            return;
        this._name.text = this._user.get_real_name() || GLib.get_user_name();
        this._avatar.update();
    }

    destroy() {
        this._user.disconnectObject(this);
        super.destroy();
    }
}
