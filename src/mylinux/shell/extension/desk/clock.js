import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import {DAYS, DesktopWidget, MONTHS, canvas, capitalize, label, longDate, setSource} from './base.js';

const ROUND_LINE_CAP = 1;
const BOLD_WEIGHT = 1;
const COOKIE_WAVE = 0.055;

function timeFormat(seconds) {
    const desktopInterface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
    const twelve = desktopInterface.get_string('clock-format') === '12h';
    return `${twelve ? '%l:%M' : '%H:%M'}${seconds ? ':%S' : ''}${twelve ? ' %p' : ''}`;
}

function traceCookie(cr, cx, cy, base, sides) {
    cr.newPath();
    for (let i = 0; i <= 360; i++) {
        const angle = i * Math.PI / 180;
        const r = base * (1 + COOKIE_WAVE * Math.cos(sides * angle));
        const x = cx + r * Math.cos(angle - Math.PI / 2);
        const y = cy + r * Math.sin(angle - Math.PI / 2);
        if (i === 0)
            cr.moveTo(x, y);
        else
            cr.lineTo(x, y);
    }
    cr.closePath();
}

function drawHourDots(cr, cx, cy, base) {
    for (let hour = 0; hour < 12; hour++) {
        const angle = hour * Math.PI / 6 - Math.PI / 2;
        const major = hour % 3 === 0;
        cr.arc(cx + base * 0.8 * Math.cos(angle), cy + base * 0.8 * Math.sin(angle),
            base * (major ? 0.035 : 0.022), 0, 2 * Math.PI);
        cr.fill();
    }
}

function drawHourNumbers(cr, cx, cy, base) {
    cr.selectFontFace('Sans', 0, BOLD_WEIGHT);
    cr.setFontSize(base * 0.16);
    for (let hour = 1; hour <= 12; hour++) {
        const angle = hour * Math.PI / 6 - Math.PI / 2;
        const text = String(hour);
        const extents = cr.textExtents(text);
        cr.moveTo(cx + base * 0.76 * Math.cos(angle) - extents.width / 2 - extents.xBearing,
            cy + base * 0.76 * Math.sin(angle) - extents.height / 2 - extents.yBearing);
        cr.showText(text);
    }
}

function drawHand(cr, cx, cy, angle, length, width, hex, alpha = 1) {
    cr.setLineCap(ROUND_LINE_CAP);
    cr.setLineWidth(width);
    setSource(cr, hex, alpha);
    cr.moveTo(cx, cy);
    cr.lineTo(cx + length * Math.cos(angle), cy + length * Math.sin(angle));
    cr.stroke();
}

export class ClockWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        const look = this.options.look ?? 'digital';
        if (look === 'cookie')
            this._buildCookie();
        else if (look === 'daily')
            this._buildDaily();
        else
            this._buildDigital();
    }

    _buildDigital() {
        this._time = label('', 'mylinux-clock-time');
        this._date = label('', 'mylinux-clock-date');
        this.actor.add_child(this._time);
        if (this.options.date !== false)
            this.actor.add_child(this._date);

        const format = timeFormat(this.options.seconds);
        this.every(1, () => {
            const now = GLib.DateTime.new_now_local();
            this._time.text = now.format(format).trim();
            this._date.text = longDate(now);
        });
    }

    _buildDaily() {
        this.actor.add_style_class_name('mylinux-daily');
        this._weekday = label('', 'mylinux-daily-weekday');
        this._date = label('', 'mylinux-daily-date');
        this._time = label('', 'mylinux-daily-time');
        this.actor.add_child(this._weekday);
        this.actor.add_child(this._date);
        this.actor.add_child(this._time);

        const format = timeFormat(this.options.seconds);
        this.every(1, () => {
            const now = GLib.DateTime.new_now_local();
            this._weekday.text = capitalize(DAYS[now.get_day_of_week() % 7]);
            this._date.text = `${now.get_day_of_month()} de ${MONTHS[now.get_month() - 1]}`;
            this._time.text = now.format(format).trim();
            if (this.roles)
                this._weekday.style = `color: ${this.roles.primary};`;
        });
    }

    _buildCookie() {
        this.actor.add_style_class_name('mylinux-cookie');
        const size = this.px(220);
        this._dial = canvas(size, size, (cr, w, h) => this._drawCookie(cr, w, h));
        this.actor.add_child(this._dial);
        if (this.options.date !== false) {
            this._date = label('', 'mylinux-clock-date', {x_align: Clutter.ActorAlign.CENTER});
            this.actor.add_child(this._date);
        }
        this.every(this.options.seconds ? 1 : 10, () => {
            this._dial.queue_repaint();
            if (this._date)
                this._date.text = longDate(GLib.DateTime.new_now_local());
        });
    }

    _drawCookie(cr, width, height) {
        const colors = this.colors();
        const cx = width / 2;
        const cy = height / 2;
        const base = (Math.min(width, height) / 2 - 2) / (1 + COOKIE_WAVE);
        const sides = Math.max(4, Math.min(16, this.options.sides ?? 9));

        traceCookie(cr, cx, cy, base, sides);
        setSource(cr, colors.container, colors.containerAlpha);
        cr.fill();

        const marks = this.options.marks ?? 'dots';
        if (marks === 'dots') {
            setSource(cr, colors.onContainer, 0.55);
            drawHourDots(cr, cx, cy, base);
        } else if (marks === 'numbers') {
            setSource(cr, colors.onContainer, 0.75);
            drawHourNumbers(cr, cx, cy, base);
        }
        this._drawHands(cr, cx, cy, base, colors);
    }

    _drawHands(cr, cx, cy, base, colors) {
        const now = GLib.DateTime.new_now_local();
        const seconds = now.get_second() + now.get_microsecond() / 1e6;
        const minutes = now.get_minute() + seconds / 60;
        const hours = (now.get_hour() % 12) + minutes / 60;

        drawHand(cr, cx, cy, hours * Math.PI / 6 - Math.PI / 2, base * 0.45, base * 0.12, colors.accent);
        drawHand(cr, cx, cy, minutes * Math.PI / 30 - Math.PI / 2, base * 0.66, base * 0.065, colors.onContainer, 0.9);
        if (this.options.seconds) {
            const angle = seconds * Math.PI / 30 - Math.PI / 2;
            setSource(cr, colors.tertiary);
            cr.arc(cx + base * 0.8 * Math.cos(angle), cy + base * 0.8 * Math.sin(angle), base * 0.045, 0, 2 * Math.PI);
            cr.fill();
        }
        setSource(cr, colors.onAccent);
        cr.arc(cx, cy, base * 0.035, 0, 2 * Math.PI);
        cr.fill();
    }
}

function timeZone(identifier) {
    try {
        return GLib.TimeZone.new_identifier(identifier);
    } catch {
        return null;
    }
}

function relativeDay(local, there) {
    const day = there.get_day_of_year() - local.get_day_of_year();
    if (day === 0)
        return 'hoje';
    return day === 1 || day < -300 ? 'amanhã' : 'ontem';
}

function offsetText(local, there) {
    const when = relativeDay(local, there);
    const minutes = Math.round((there.get_utc_offset() - local.get_utc_offset()) / 60e6);
    if (minutes === 0)
        return `${when}, mesmo horário`;
    const sign = minutes > 0 ? '+' : '−';
    const abs = Math.abs(minutes);
    const text = abs % 60 ? `${Math.floor(abs / 60)} h ${abs % 60}` : `${abs / 60} h`;
    return `${when}, ${sign}${text}`;
}

export class WorldClockWidget extends DesktopWidget {
    constructor(config, context) {
        super(config, context);
        const zones = Array.isArray(this.options.zones) ? this.options.zones : [];
        if (zones.length === 0)
            this.actor.add_child(label('Adicione cidades no MyLinux', 'mylinux-muted'));
        this._rows = zones.map(item => this._row(item)).filter(Boolean);

        const format = timeFormat(false);
        this.every(15, () => {
            const local = GLib.DateTime.new_now_local();
            for (const row of this._rows) {
                const there = local.to_timezone(row.tz);
                row.time.text = there.format(format).trim();
                row.offset.text = offsetText(local, there);
            }
        });
    }

    _row(item) {
        const tz = timeZone(item.tz ?? '');
        if (!tz)
            return null;
        const row = new St.BoxLayout({style_class: 'mylinux-world-row'});
        const names = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, x_expand: true});
        names.add_child(label(item.label || item.tz, 'mylinux-world-city'));
        const offset = label('', 'mylinux-world-offset');
        names.add_child(offset);
        const time = label('', 'mylinux-world-time', {y_align: Clutter.ActorAlign.CENTER});
        row.add_child(names);
        row.add_child(time);
        this.actor.add_child(row);
        return {tz, offset, time};
    }
}
