import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {readJson} from './settings.js';

const CORNER_PATHS = {
    tl: (cr, r) => {
        cr.moveTo(0, 0);
        cr.lineTo(r, 0);
        cr.arcNegative(r, r, r, -Math.PI / 2, Math.PI);
    },
    tr: (cr, r) => {
        cr.moveTo(r, 0);
        cr.lineTo(r, r);
        cr.arcNegative(0, r, r, 0, -Math.PI / 2);
    },
    bl: (cr, r) => {
        cr.moveTo(0, r);
        cr.lineTo(0, 0);
        cr.arcNegative(r, 0, r, Math.PI, Math.PI / 2);
    },
    br: (cr, r) => {
        cr.moveTo(r, r);
        cr.lineTo(0, r);
        cr.arcNegative(0, 0, r, Math.PI / 2, 0);
    },
};

function cornerActor(radius, drawPath) {
    const area = new St.DrawingArea({width: radius, height: radius, reactive: false});
    area.connect('repaint', () => {
        const cr = area.get_context();
        const [width] = area.get_surface_size();
        cr.setSourceRGBA(0, 0, 0, 1);
        drawPath(cr, width);
        cr.closePath();
        cr.fill();
        cr.$dispose();
    });
    return area;
}

export class ScreenCorners {
    constructor(settings) {
        this._settings = settings;
        this._actors = [];
        this._settings.connectObject('changed::corners', () => this._rebuild(), this);
        Main.layoutManager.connectObject('monitors-changed', () => this._rebuild(), this);
        this._rebuild();
    }

    destroy() {
        this._settings.disconnectObject(this);
        Main.layoutManager.disconnectObject(this);
        this._clear();
    }

    _clear() {
        for (const actor of this._actors) {
            Main.layoutManager.removeChrome(actor);
            actor.destroy();
        }
        this._actors = [];
    }

    _rebuild() {
        this._clear();
        const config = readJson(this._settings, 'corners', {});
        if (!config.enabled)
            return;

        const radius = Math.max(4, Math.min(64, Math.round(config.radius ?? 14)));
        for (const monitor of Main.layoutManager.monitors) {
            for (const [corner, drawPath] of Object.entries(CORNER_PATHS)) {
                const area = cornerActor(radius, drawPath);
                area.set_position(
                    monitor.x + (corner.endsWith('r') ? monitor.width - radius : 0),
                    monitor.y + (corner.startsWith('b') ? monitor.height - radius : 0));
                Main.layoutManager.addTopChrome(area, {trackFullscreen: config.hideFullscreen !== false});
                this._actors.push(area);
            }
        }
    }
}
