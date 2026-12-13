import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {typeName} from '../types.js';

const UNIFORMS = ['t', 'res', 'm', 'ms', 'day', 'sound', 'strength'];
const UNIFORM_DECLARATIONS = `uniform float t;
uniform vec2 res;
uniform vec2 m;
uniform vec2 ms;
uniform float day;
uniform vec4 sound;
uniform float strength;
`;
const MIN_FPS = 5;
const MAX_FPS = 60;
const POINTER_EASING_PER_SECOND = 4;

const shaderClasses = new Map();

function shaderClass(glsl) {
    let effectClass = shaderClasses.get(glsl);
    if (effectClass)
        return effectClass;
    effectClass = GObject.registerClass({GTypeName: typeName(`AuraShader${shaderClasses.size + 1}`)},
        class extends Shell.GLSLEffect {
            vfunc_build_pipeline() {
                this.add_glsl_snippet(Cogl.SnippetHook.FRAGMENT, UNIFORM_DECLARATIONS + glsl,
                    'cogl_color_out = aura(cogl_tex_coord_in[0].xy);', true);
            }
        });
    shaderClasses.set(glsl, effectClass);
    return effectClass;
}

function fractionOfDay() {
    const now = GLib.DateTime.new_now_local();
    return (now.get_hour() * 3600 + now.get_minute() * 60 + now.get_seconds()) / 86400;
}

function clamp01(value) {
    return Math.min(Math.max(value, 0), 1);
}

function monitorActor(spec, monitor) {
    const actor = spec.type === 'photo3d'
        ? new St.Widget({style: `background-image: url("${spec.image}"); background-size: cover;`})
        : new Clutter.Actor({background_color: new Cogl.Color({red: 0, green: 0, blue: 0, alpha: 255})});
    actor.set_position(monitor.x, monitor.y);
    actor.set_size(monitor.width, monitor.height);
    return actor;
}

export class ShaderLayer {
    constructor(spec, sound, isMonitorPaused) {
        if (typeof spec.glsl !== 'string' || !spec.glsl.includes('aura('))
            throw new Error('o shader não define vec4 aura(vec2 uv)');
        this._sound = sound;
        this._isMonitorPaused = isMonitorPaused;
        this._start = GLib.get_monotonic_time();
        this._clockId = 0;
        this._clockFps = 0;
        const EffectClass = shaderClass(spec.glsl);
        this._surfaces = Main.layoutManager.monitors.map(monitor => {
            const actor = monitorActor(spec, monitor);
            const effect = new EffectClass();
            actor.add_effect(effect);
            Main.layoutManager._backgroundGroup.add_child(actor);
            const locations = Object.fromEntries(UNIFORMS.map(name => [name, effect.get_uniform_location(name)]));
            return {actor, effect, monitor, locations, lastFrame: GLib.get_monotonic_time(), smoothPointer: [0.5, 0.5]};
        });
        this.update(spec);
    }

    get actors() {
        return this._surfaces.map(surface => surface.actor);
    }

    update(spec) {
        this._strength = Number(spec.mouse ?? 1);
        this._fps = spec.fps;
        this._startClock();
    }

    setPaused(paused) {
        if (paused)
            this._stopClock();
        else
            this._startClock();
    }

    _startClock() {
        const frames = Math.max(MIN_FPS, Math.min(Number(this._fps) || 30, MAX_FPS));
        if (this._clockId && this._clockFps === frames)
            return;
        this._stopClock();
        this._clockFps = frames;
        this._clockId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, Math.round(1000 / frames), () => {
            this._surfaces.forEach(surface => this._drawFrame(surface));
            return GLib.SOURCE_CONTINUE;
        });
    }

    _stopClock() {
        if (this._clockId)
            GLib.source_remove(this._clockId);
        this._clockId = 0;
        this._clockFps = 0;
    }

    _drawFrame(surface) {
        const now = GLib.get_monotonic_time();
        const elapsed = now - surface.lastFrame;
        surface.lastFrame = now;
        if (this._isMonitorPaused(surface.monitor.index))
            return;

        const {monitor, effect, locations} = surface;
        const [px, py] = global.get_pointer();
        const mx = px - monitor.x;
        const my = py - monitor.y;
        const pointer = [clamp01(mx / monitor.width), clamp01(my / monitor.height)];
        const k = Math.min(1, (elapsed / 1e6) * POINTER_EASING_PER_SECOND);
        surface.smoothPointer = surface.smoothPointer.map((value, i) => value + (pointer[i] - value) * k);

        effect.set_uniform_float(locations.t, 1, [(now - this._start) / 1e6]);
        effect.set_uniform_float(locations.res, 2, [monitor.width, monitor.height]);
        effect.set_uniform_float(locations.m, 2, [mx, my]);
        effect.set_uniform_float(locations.ms, 2, surface.smoothPointer);
        effect.set_uniform_float(locations.day, 1, [fractionOfDay()]);
        effect.set_uniform_float(locations.sound, 4, this._sound.levels);
        effect.set_uniform_float(locations.strength, 1, [this._strength]);
        effect.queue_repaint();
    }

    destroy() {
        this._stopClock();
        this._surfaces.forEach(surface => surface.actor.destroy());
        this._surfaces = [];
    }
}
