import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Pango from 'gi://Pango';
import Soup from 'gi://Soup?version=3.0';
import St from 'gi://St';

export const decoder = new TextDecoder();

export const DAYS = ['domingo', 'segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado'];
export const MONTHS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto',
    'setembro', 'outubro', 'novembro', 'dezembro'];

const HTTP_TIMEOUT_SECONDS = 20;
const USER_AGENT = 'MyLinux (GNOME Shell)';

export function longDate(date) {
    return `${DAYS[date.get_day_of_week() % 7]}, ${date.get_day_of_month()} de ${MONTHS[date.get_month() - 1]}`;
}

export function capitalize(text) {
    return text ? `${text[0].toUpperCase()}${text.slice(1)}` : text;
}

export function readFile(path) {
    try {
        const [ok, bytes] = GLib.file_get_contents(path);
        return ok ? decoder.decode(bytes) : '';
    } catch {
        return '';
    }
}

export function label(text, styleClass, extra = {}) {
    const actor = new St.Label({text, style_class: styleClass, ...extra});
    actor.clutter_text.line_wrap = true;
    actor.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;
    return actor;
}

export function iconButton(iconName, callback, styleClass = 'mylinux-button', accessibleName = '') {
    const button = new St.Button({
        style_class: styleClass,
        child: new St.Icon({icon_name: iconName, style_class: 'mylinux-button-icon'}),
        can_focus: false,
        accessible_name: accessibleName,
    });
    button.connect('clicked', () => callback());
    return button;
}

export function channels(hex) {
    const value = parseInt(hex.slice(1, 7), 16);
    return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

export function rgba(hex, alpha) {
    return `rgba(${channels(hex).join(', ')}, ${alpha})`;
}

function coglHex(color) {
    return `#${[color.red, color.green, color.blue].map(v => v.toString(16).padStart(2, '0')).join('')}`;
}

export function setSource(cr, hex, alpha = 1) {
    const [r, g, b] = channels(hex);
    cr.setSourceRGBA(r / 255, g / 255, b / 255, alpha);
}

let soupSession = null;

function httpSession() {
    soupSession ??= new Soup.Session({timeout: HTTP_TIMEOUT_SECONDS, user_agent: USER_AGENT});
    return soupSession;
}

export function fetchJson(url, cancellable, onDone) {
    const message = Soup.Message.new('GET', url);
    httpSession().send_and_read_async(message, GLib.PRIORITY_DEFAULT, cancellable, (session, result) => {
        try {
            const bytes = session.send_and_read_finish(result);
            const status = message.get_status();
            if (status === Soup.Status.NOT_FOUND) {
                onDone(null, null);
                return;
            }
            if (status !== Soup.Status.OK)
                throw new Error(`HTTP ${status}`);
            onDone(JSON.parse(decoder.decode(bytes.get_data())), null);
        } catch (e) {
            if (!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                onDone(null, e);
        }
    });
}

export function download(url, path, cancellable, onDone) {
    const message = Soup.Message.new('GET', url);
    if (!message) {
        onDone(null);
        return;
    }
    httpSession().send_and_read_async(message, GLib.PRIORITY_LOW, cancellable, (session, result) => {
        try {
            const bytes = session.send_and_read_finish(result);
            if (message.get_status() !== Soup.Status.OK)
                throw new Error(`HTTP ${message.get_status()}`);
            GLib.mkdir_with_parents(GLib.path_get_dirname(path), 0o700);
            GLib.file_set_contents(path, bytes.get_data());
            onDone(path);
        } catch {
            onDone(null);
        }
    });
}

export class DesktopWidget {
    constructor(config, context) {
        this.config = config;
        this.options = config.options ?? {};
        this.roles = context.roles;
        this.state = context.state;
        this.style = config.style ?? 'dark';
        this.scale = config.scale ?? 1;
        this.actor = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL,
            style_class: `mylinux-widget mylinux-${config.type} ${this.style}`,
            style: this._cardStyle(),
            reactive: true,
        });
        this._timers = [];
    }

    get _themed() {
        return this.style === 'theme' && Boolean(this.roles);
    }

    _cardStyle() {
        let style = `font-size: ${Math.round(this.scale * 100)}%;`;
        if (this._themed)
            style += `background-color: ${rgba(this.roles.surface_container, 0.92)}; color: ${this.roles.on_surface};`;
        return style;
    }

    changed() {
        this.onChange?.();
    }

    px(value) {
        return Math.round(value * this.scale);
    }

    _foreground() {
        if (this._themed)
            return this.roles.on_surface;
        try {
            return coglHex(this.actor.get_theme_node().get_foreground_color());
        } catch {
            return '#ffffff';
        }
    }

    _accentPair() {
        if (this.roles)
            return [this.roles.primary, this.roles.on_primary];
        const [color, foreground] = St.ThemeContext.get_for_stage(global.stage).get_accent_color();
        return [coglHex(color), coglHex(foreground)];
    }

    colors() {
        const roles = this.roles;
        const themed = this._themed;
        const fg = this._foreground();
        const [accent, onAccent] = this._accentPair();
        return {
            fg,
            muted: themed ? roles.on_surface_variant : fg,
            mutedAlpha: themed ? 1 : 0.7,
            accent,
            onAccent,
            container: themed ? roles.secondary_container : accent,
            containerAlpha: themed ? 1 : 0.35,
            onContainer: themed ? roles.on_secondary_container : fg,
            tertiary: roles ? roles.tertiary : accent,
            track: themed ? roles.outline_variant : fg,
            trackAlpha: themed ? 1 : 0.25,
        };
    }

    accentStyle() {
        return this.roles ? `background-color: ${this.roles.primary}; color: ${this.roles.on_primary};` : '';
    }

    every(seconds, callback) {
        callback();
        const id = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, seconds, () => {
            callback();
            return GLib.SOURCE_CONTINUE;
        });
        this._timers.push(id);
        return id;
    }

    everyMs(ms, callback) {
        const id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            callback();
            return GLib.SOURCE_CONTINUE;
        });
        this._timers.push(id);
        return id;
    }

    stopTimer(id) {
        if (!this._timers.includes(id))
            return;
        GLib.source_remove(id);
        this._timers = this._timers.filter(t => t !== id);
    }

    destroy() {
        this._timers.forEach(id => GLib.source_remove(id));
        this._timers = [];
        this.actor.destroy();
    }
}

export function canvas(width, height, draw, styleClass = 'mylinux-canvas') {
    const area = new St.DrawingArea({style_class: styleClass, width, height});
    area.connect('repaint', () => {
        const cr = area.get_context();
        const [w, h] = area.get_surface_size();
        try {
            draw(cr, w, h);
        } catch (e) {
            console.error(`MyLinux: desenho: ${e.message}`);
        }
        cr.$dispose();
    });
    return area;
}

const ROUND_LINE_CAP = 1;

export function drawRing(cr, cx, cy, radius, width, fraction, colors) {
    cr.setLineWidth(width);
    cr.setLineCap(ROUND_LINE_CAP);
    setSource(cr, colors.track, colors.trackAlpha);
    cr.arc(cx, cy, radius, 0, 2 * Math.PI);
    cr.stroke();
    const value = Math.max(0, Math.min(1, fraction));
    if (value <= 0)
        return;
    setSource(cr, colors.accent);
    cr.arc(cx, cy, radius, -Math.PI / 2, -Math.PI / 2 + value * 2 * Math.PI);
    cr.stroke();
}

export function progressBar(owner, height = 6) {
    let fraction = 0;
    const area = new St.DrawingArea({style_class: 'mylinux-progress', x_expand: true, height: owner.px(height)});
    area.connect('repaint', () => {
        const cr = area.get_context();
        const [w, h] = area.get_surface_size();
        const colors = owner.colors();
        const radius = h / 2;
        const pill = width => {
            cr.newPath();
            cr.arc(radius, radius, radius, Math.PI / 2, 3 * Math.PI / 2);
            cr.arc(Math.max(radius, width - radius), radius, radius, -Math.PI / 2, Math.PI / 2);
            cr.closePath();
        };
        setSource(cr, colors.track, colors.trackAlpha);
        pill(w);
        cr.fill();
        if (fraction > 0) {
            setSource(cr, colors.accent);
            pill(Math.max(h, w * fraction));
            cr.fill();
        }
        cr.$dispose();
    });
    return {
        actor: area,
        set(value) {
            const clamped = Math.max(0, Math.min(1, value));
            if (clamped !== fraction) {
                fraction = clamped;
                area.queue_repaint();
            }
        },
    };
}
