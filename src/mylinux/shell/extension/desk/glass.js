import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {typeName} from '../types.js';

const CARD_RADIUS = 20;

const RoundedCorners = GObject.registerClass({GTypeName: typeName('RoundedCorners')},
class RoundedCorners extends Shell.GLSLEffect {
    _init() {
        super._init();
        this._sizeLocation = this.get_uniform_location('corner_size');
        this._radiusLocation = this.get_uniform_location('corner_radius');
    }

    vfunc_build_pipeline() {
        this.add_glsl_snippet(Cogl.SnippetHook.FRAGMENT,
            'uniform vec2 corner_size;\nuniform float corner_radius;\n',
            'vec2 p = cogl_tex_coord_in[0].xy * corner_size;\n' +
            'vec2 q = abs(p - corner_size * 0.5) - (corner_size * 0.5 - vec2(corner_radius));\n' +
            'float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - corner_radius;\n' +
            'cogl_color_out *= clamp(0.5 - d, 0.0, 1.0);\n',
            false);
    }

    resize(width, height) {
        this.set_uniform_float(this._sizeLocation, 2, [Math.max(1, width), Math.max(1, height)]);
        this.set_uniform_float(this._radiusLocation, 1, [Math.min(CARD_RADIUS, width / 2, height / 2)]);
        this.queue_repaint();
    }
});

function monitorIndexAt(x, y) {
    const index = Main.layoutManager.monitors.findIndex(m => x >= m.x && x < m.x + m.width && y >= m.y && y < m.y + m.height);
    return index < 0 ? Main.layoutManager.primaryIndex : index;
}

export class Glass {
    constructor() {
        this.actor = new Clutter.Actor({clip_to_allocation: true, reactive: false});
        this._clone = new Clutter.Clone();
        this._clone.add_effect(new Shell.BlurEffect({mode: Shell.BlurMode.ACTOR, radius: 30, brightness: 0.85}));
        this.actor.add_child(this._clone);
        this._corners = new RoundedCorners();
        this.actor.add_effect(this._corners);
        this.actor.connect('destroy', () => this._actorGone());
        this._laterId = 0;
    }

    attach(widgetActor) {
        this._widget = widgetActor;
        widgetActor.connectObject(
            'notify::width', () => this._followAfterLayout(),
            'notify::height', () => this._followAfterLayout(),
            'destroy', () => this.destroy(),
            this);
    }

    _followAfterLayout() {
        if (this._laterId)
            return;
        this._laterId = global.compositor.get_laters().add(Meta.LaterType.BEFORE_REDRAW, () => {
            this._laterId = 0;
            this.follow();
            return GLib.SOURCE_REMOVE;
        });
    }

    follow() {
        const widget = this._widget;
        const parent = widget?.get_parent();
        if (!parent || !this.actor)
            return;
        this._placeBelow(widget, parent);

        const [x, y] = widget.get_position();
        const [, , width, height] = widget.get_preferred_size();
        this.actor.set_position(x, y);
        this.actor.set_size(width, height);
        this._corners.resize(width, height);

        const [parentX, parentY] = parent.get_transformed_position();
        this._showWallpaperBehind(parentX + x, parentY + y, width, height);
    }

    _placeBelow(widget, parent) {
        if (this.actor.get_parent() === parent) {
            parent.set_child_below_sibling(this.actor, widget);
            return;
        }
        this.actor.get_parent()?.remove_child(this.actor);
        parent.insert_child_below(this.actor, widget);
    }

    _showWallpaperBehind(screenX, screenY, width, height) {
        const index = monitorIndexAt(screenX + width / 2, screenY + height / 2);
        const monitor = Main.layoutManager.monitors[index];
        const background = Main.layoutManager._bgManagers?.[index]?.backgroundActor ?? null;
        if (this._clone.source !== background)
            this._clone.source = background;
        if (monitor) {
            this._clone.set_size(monitor.width, monitor.height);
            this._clone.set_position(monitor.x - screenX, monitor.y - screenY);
        }
    }

    _stopFollowing() {
        if (this._laterId) {
            global.compositor.get_laters().remove(this._laterId);
            this._laterId = 0;
        }
        this._widget?.disconnectObject(this);
        this._widget = null;
    }

    _actorGone() {
        this._stopFollowing();
        this.actor = null;
    }

    destroy() {
        this._stopFollowing();
        this.actor?.destroy();
        this.actor = null;
    }
}
