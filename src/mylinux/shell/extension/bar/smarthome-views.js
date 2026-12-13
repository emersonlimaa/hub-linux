import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Pango from 'gi://Pango';
import St from 'gi://St';

import {pillButton, popoverSlider, roundButton} from './popover.js';

const EXTENSION_DIR = GLib.path_get_dirname(GLib.path_get_dirname(GLib.filename_from_uri(import.meta.url)[0]));
const BUNDLED_ICON_PREFIX = 'smarthome-';
const DEFAULT_TARGET = 22;
const DEFAULT_MIN = 16;
const DEFAULT_MAX = 30;
const TEMPERATURE_DELAY_MS = 700;
const BRIGHTNESS_DELAY_MS = 600;
const SWATCHES_PER_ROW = 6;
const MODE_COLUMNS = 3;

export function degrees(value) {
    const number = Number(value);
    return `${Number.isInteger(number) ? number : number.toFixed(1).replace('.', ',')} °C`;
}

function isSet(value) {
    return value !== null && value !== undefined;
}

function deviceIcon(name, size) {
    if (!name.startsWith(BUNDLED_ICON_PREFIX))
        return new St.Icon({icon_name: name, icon_size: size});
    const file = Gio.File.new_for_path(GLib.build_filenamev([EXTENSION_DIR, 'icons', `${name}.svg`]));
    return new St.Icon({gicon: Gio.FileIcon.new(file), icon_size: size});
}

function lampColor(device) {
    if (typeof device.color === 'string' && /^#[0-9a-f]{6}$/i.test(device.color))
        return device.color;
    const kelvin = Number(device.kelvin);
    if (kelvin >= 5000)
        return '#9cc9ff';
    if (kelvin >= 3800)
        return '#ffe1a8';
    return '#ffb347';
}

function tileIconName(device) {
    if (device.type === 'LIGHT')
        return 'smarthome-bulb-symbolic';
    return device.type === 'TV' ? 'tv-symbolic' : 'smarthome-plug-symbolic';
}

function setClass(actor, styleClass, on) {
    if (on)
        actor.add_style_class_name(styleClass);
    else
        actor.remove_style_class_name(styleClass);
}

class ModeSelector {
    constructor(device, mode, host) {
        this.id = mode.id;
        this._mode = mode;
        this.actor = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-popover-group'});
        const title = new St.BoxLayout({style_class: 'mylinux-smarthome-mode-title'});
        title.add_child(deviceIcon(/fan/i.test(String(mode.id)) ? 'smarthome-fan-symbolic' : 'weather-snow-symbolic', 12));
        title.add_child(new St.Label({text: String(mode.name).toUpperCase(), y_align: Clutter.ActorAlign.CENTER}));
        this.actor.add_child(title);

        const layout = new Clutter.GridLayout({column_spacing: 6, row_spacing: 6, column_homogeneous: true});
        const grid = new St.Widget({layout_manager: layout, x_expand: true});
        const options = Array.isArray(mode.options) ? mode.options : [];
        this._pills = options.map((option, i) => {
            const pill = pillButton(option.name, {toggle: true});
            pill.checked = option.id === mode.current;
            pill.connect('clicked', () => this._choose(option, pill, device, host));
            layout.attach(pill, i % MODE_COLUMNS, Math.floor(i / MODE_COLUMNS), 1, 1);
            return {option, pill};
        });
        this.actor.add_child(grid);
    }

    select(id) {
        this._mode.current = id;
        this._pills.forEach(({option, pill}) => (pill.checked = option.id === id));
    }

    _choose(option, pill, device, host) {
        if (option.id === this._mode.current) {
            pill.checked = true;
            return;
        }
        host.touched();
        const before = this._mode.current;
        this.select(option.id);
        host.control(device, 'mode', option.id, () => this.select(before));
    }
}

export class ClimateCard {
    constructor(device, host) {
        this.id = device.id;
        this._device = device;
        this._temperature = device.temperature;
        this._host = host;
        this.actor = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-smarthome-climate',
            reactive: true, x_expand: true});
        this.actor.add_child(this._header());
        this.actor.add_child(this._temperatureControls());
        this._modes = (Array.isArray(device.modes) ? device.modes : []).map(mode => new ModeSelector(device, mode, host));
        this._modes.forEach(selector => this.actor.add_child(selector.actor));
        this._paint();
    }

    update(fresh) {
        this._device.on = fresh.on;
        Object.assign(this._temperature, fresh.temperature ?? {});
        this._paint();
        for (const mode of Array.isArray(fresh.modes) ? fresh.modes : [])
            this._modes.find(selector => selector.id === mode.id)?.select(mode.current);
    }

    _header() {
        const header = new St.BoxLayout({style_class: 'mylinux-smarthome-climate-header'});
        header.add_child(new St.Bin({style_class: 'mylinux-smarthome-climate-icon', child: deviceIcon('smarthome-ac-symbolic', 20),
            y_align: Clutter.ActorAlign.CENTER}));
        const texts = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, x_expand: true, y_align: Clutter.ActorAlign.CENTER});
        texts.add_child(new St.Label({text: this._device.name, style_class: 'mylinux-popover-name'}));
        this._status = new St.Label({style_class: 'mylinux-popover-detail'});
        texts.add_child(this._status);
        header.add_child(texts);
        this._power = new St.Button({style_class: 'mylinux-smarthome-power', can_focus: true, toggle_mode: true,
            y_align: Clutter.ActorAlign.CENTER, child: new St.Icon({icon_name: 'system-shutdown-symbolic', icon_size: 16}),
            accessible_name: `Ligar ou desligar ${this._device.name}`});
        this._power.connect('clicked', () => this._togglePower());
        header.add_child(this._power);
        return header;
    }

    _temperatureControls() {
        const center = new St.BoxLayout({style_class: 'mylinux-smarthome-climate-center', x_align: Clutter.ActorAlign.CENTER});
        const colder = roundButton('list-remove-symbolic', 'Esfriar um grau', {iconSize: 18, large: true});
        const warmer = roundButton('list-add-symbolic', 'Esquentar um grau', {iconSize: 18, large: true});
        this._target = new St.Label({style_class: 'mylinux-smarthome-degrees', y_align: Clutter.ActorAlign.CENTER});
        this._target.set_pivot_point(0.5, 0.5);
        colder.connect('clicked', () => this._step(-1));
        warmer.connect('clicked', () => this._step(1));
        center.add_child(colder);
        center.add_child(this._target);
        center.add_child(warmer);
        return center;
    }

    _statusText() {
        const ambient = this._temperature.ambient;
        const room = isSet(ambient) ? `Na sala ${degrees(ambient)}` : 'Ar-condicionado';
        return `${this._device.on ? 'Ligado' : 'Desligado'} · ${room}`;
    }

    _targetText() {
        const target = this._temperature.target;
        return isSet(target) ? `${Math.round(target)}°` : '—';
    }

    _paint() {
        setClass(this.actor, 'on', Boolean(this._device.on));
        this._power.checked = Boolean(this._device.on);
        this._status.text = this._statusText();
        this._target.text = this._targetText();
    }

    _togglePower() {
        this._host.touched();
        const before = Boolean(this._device.on);
        this._device.on = !before;
        this._paint();
        this._host.refreshSummary();
        this._host.control(this._device, this._device.on ? 'turn_on' : 'turn_off', '', () => {
            this._device.on = before;
            this._paint();
            this._host.refreshSummary();
        });
    }

    _step(direction) {
        this._host.touched();
        const temperature = this._temperature;
        const before = Number(temperature.target ?? DEFAULT_TARGET);
        const low = Number(temperature.min ?? DEFAULT_MIN);
        const high = Number(temperature.max ?? DEFAULT_MAX);
        const target = Math.min(high, Math.max(low, Math.round(before + direction)));
        if (target === temperature.target)
            return;
        temperature.target = target;
        this._target.text = this._targetText();
        this._bounceTarget(direction);
        this._host.refreshSummary();
        this._host.debounce(`temperature-${this.id}`, TEMPERATURE_DELAY_MS, () => {
            this._host.control(this._device, 'temperature', String(target), () => {
                temperature.target = before;
                this._target.text = this._targetText();
                this._host.refreshSummary();
            });
        });
    }

    _bounceTarget(direction) {
        this._target.translation_y = direction > 0 ? 4 : -4;
        this._target.opacity = 150;
        this._target.ease({translation_y: 0, opacity: 255, duration: 160, mode: Clutter.AnimationMode.EASE_OUT_CUBIC});
    }
}

function swatchChoices(device, choices) {
    const swatches = [];
    if (device.capabilities?.color) {
        for (const color of choices.colors)
            swatches.push({action: 'color', id: color.id, hex: color.hex, name: color.name});
    }
    if (device.capabilities?.white) {
        const whites = choices.whites.filter((_white, i, all) => i === 0 || i === 2 || i === all.length - 1);
        for (const white of whites)
            swatches.push({action: 'white', id: white.id, hex: white.hex, name: `Branco ${white.name.toLowerCase()}`, kelvin: white.kelvin});
    }
    return swatches;
}

function nearestKelvin(kelvins, kelvin) {
    return kelvins.reduce((best, k) => Math.abs(k - kelvin) < Math.abs(best - kelvin) ? k : best);
}

export class DeviceTile {
    constructor(device, host) {
        this.id = device.id;
        this._device = device;
        this._host = host;
        this._light = device.type === 'LIGHT';
        this._colorful = this._light && Boolean(device.capabilities?.color || device.capabilities?.white);
        this._swatches = [];
        this._painting = false;

        this.actor = new St.Button({style_class: 'mylinux-popover-tile', can_focus: true, x_expand: true, reactive: true,
            accessible_name: device.name});
        const body = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, x_expand: true});
        body.add_child(this._top());
        const name = new St.Label({text: device.name, style_class: 'mylinux-popover-name'});
        name.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        body.add_child(name);
        this._status = new St.Label({style_class: 'mylinux-popover-detail'});
        body.add_child(this._status);
        this._slider = this._light && device.capabilities?.brightness ? this._brightnessSlider() : null;
        if (this._slider)
            body.add_child(this._slider);
        this._palette = this._colorful ? this._buildPalette(host.colorChoices()) : null;
        if (this._palette)
            body.add_child(this._palette);
        this.actor.set_child(body);
        this.actor.connect('clicked', () => this._togglePower());
        this._paint();
    }

    update(fresh) {
        for (const field of ['on', 'brightness', 'color', 'colorName', 'kelvin'])
            this._device[field] = fresh[field];
        if (this._slider && isSet(this._device.brightness))
            this._setSliderQuietly(() => (this._slider.value = this._brightnessFraction()));
        this._paint();
    }

    _top() {
        const top = new St.BoxLayout();
        top.add_child(new St.Bin({style_class: 'mylinux-smarthome-tile-icon', child: deviceIcon(tileIconName(this._device), 18)}));
        top.add_child(new St.Widget({x_expand: true}));
        this._dot = new St.Widget({style_class: 'mylinux-smarthome-dot', y_align: Clutter.ActorAlign.CENTER});
        if (!this._colorful) {
            top.add_child(this._dot);
            return top;
        }
        const dotButton = new St.Button({style_class: 'mylinux-smarthome-dot-button', can_focus: true,
            y_align: Clutter.ActorAlign.CENTER, child: this._dot, accessible_name: `Cor de ${this._device.name}`});
        dotButton.connect('clicked', () => {
            this._palette.visible = !this._palette.visible;
            return Clutter.EVENT_STOP;
        });
        top.add_child(dotButton);
        return top;
    }

    _brightnessFraction() {
        return Math.max(0.01, Math.min(1, Number(this._device.brightness ?? 50) / 100));
    }

    _setSliderQuietly(change) {
        this._painting = true;
        change();
        this._painting = false;
    }

    _brightnessSlider() {
        const slider = popoverSlider(this._brightnessFraction(), `Brilho de ${this._device.name}`);
        slider.connect('notify::value', () => {
            if (this._painting)
                return;
            this._host.touched();
            const level = Math.max(1, Math.round(slider.value * 100));
            this._device.brightness = level;
            this._paint();
            this._host.debounce(`brightness-${this.id}`, BRIGHTNESS_DELAY_MS,
                () => this._host.control(this._device, 'brightness', String(level), null));
        });
        return slider;
    }

    _buildPalette(choices) {
        const palette = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-smarthome-palette', visible: false});
        let row = null;
        swatchChoices(this._device, choices).forEach((choice, i) => {
            if (i % SWATCHES_PER_ROW === 0) {
                row = new St.BoxLayout({style_class: 'mylinux-smarthome-palette-row'});
                palette.add_child(row);
            }
            const button = new St.Button({style_class: 'mylinux-smarthome-swatch', can_focus: true, accessible_name: choice.name});
            button.set_style(`background-color: ${choice.hex};`);
            button.connect('clicked', () => this._pick(choice));
            row.add_child(button);
            this._swatches.push({choice, button});
        });
        return palette;
    }

    _pick(choice) {
        this._host.touched();
        const device = this._device;
        const before = {on: device.on, color: device.color, colorName: device.colorName, kelvin: device.kelvin};
        device.on = true;
        if (choice.action === 'color') {
            device.color = choice.hex;
            device.colorName = choice.id;
        } else {
            device.color = null;
            device.colorName = null;
            device.kelvin = choice.kelvin;
        }
        this._palette.visible = false;
        this._paint();
        this._host.refreshSummary();
        this._host.control(device, choice.action, choice.id, () => {
            Object.assign(device, before);
            this._paint();
            this._host.refreshSummary();
        });
        return Clutter.EVENT_STOP;
    }

    _togglePower() {
        this._host.touched();
        const before = Boolean(this._device.on);
        this._device.on = !before;
        this._paint();
        this._host.refreshSummary();
        this._host.control(this._device, this._device.on ? 'turn_on' : 'turn_off', '', () => {
            this._device.on = before;
            this._paint();
            this._host.refreshSummary();
        });
    }

    _statusText() {
        const device = this._device;
        if (!device.on)
            return this._light ? 'Apagada' : 'Desligada';
        if (!this._light)
            return 'Ligada';
        return isSet(device.brightness) ? `Acesa · ${device.brightness}%` : 'Acesa';
    }

    _paint() {
        const on = Boolean(this._device.on);
        setClass(this.actor, 'on', on);
        this._dot.set_style(on && this._light ? `background-color: ${lampColor(this._device)};` : null);
        this._status.text = this._statusText();
        if (this._slider)
            this._setSliderQuietly(() => (this._slider.visible = on));
        if (this._palette && !on)
            this._palette.visible = false;
        this._markChosenSwatch();
    }

    _markChosenSwatch() {
        const device = this._device;
        const kelvins = this._swatches.filter(s => s.choice.action === 'white').map(s => s.choice.kelvin);
        const chosenKelvin = device.color || !device.kelvin || !kelvins.length ? null : nearestKelvin(kelvins, device.kelvin);
        for (const {choice, button} of this._swatches) {
            const chosen = choice.action === 'color'
                ? Boolean(device.color) && device.colorName === choice.id
                : choice.kelvin === chosenKelvin;
            setClass(button, 'chosen', chosen);
        }
    }
}
