import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {typeName} from '../types.js';

const MPV_SOCKET = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'mylinux-aura-mpv.sock']);
const NVIDIA_EGL = '/usr/share/glvnd/egl_vendor.d/10_nvidia.json';
const MIN_FPS = 5;
const MAX_FPS = 144;
const HIDE_WINDOW_RETRY_MS = 50;

const UnclippedEffect = GObject.registerClass({GTypeName: typeName('AuraUnclipped')},
    class extends Clutter.Effect {});

function mpvArgv(spec) {
    const primary = Main.layoutManager.primaryMonitor;
    const fps = Math.max(MIN_FPS, Math.min(Number(spec.fps) || 30, MAX_FPS));
    return ['mpv', '--no-config', '--loop-file=inf', '--no-audio', '--hwdec=nvdec,auto-safe',
        '--vo=gpu-next', '--gpu-api=opengl', '--gpu-context=wayland',
        '--title=aura-video', '--no-border', '--osc=no', '--osd-level=0', '--no-input-default-bindings',
        '--cursor-autohide=always', '--force-window=immediate', '--panscan=1.0', '--keep-open=no',
        `--geometry=${primary.width}x${primary.height}`, `--input-ipc-server=${MPV_SOCKET}`,
        ...(fps < 60 ? [`--display-fps-override=${fps}`] : []), spec.video];
}

function sendToMpv(command, onError) {
    const client = new Gio.SocketClient();
    client.connect_async(Gio.UnixSocketAddress.new(MPV_SOCKET), null, (_client, result) => {
        let connection;
        try {
            connection = client.connect_finish(result);
        } catch {
            onError();
            return;
        }
        const data = new TextEncoder().encode(`${JSON.stringify({command})}\n`);
        connection.get_output_stream().write_all_async(data, GLib.PRIORITY_DEFAULT, null, (stream, written) => {
            try {
                stream.write_all_finish(written);
            } catch {}
            connection.close(null);
        });
    });
}

export class VideoLayer {
    constructor(spec, {onExit, onClonesAdded}) {
        if (!spec.video || !GLib.file_test(spec.video, GLib.FileTest.EXISTS))
            throw new Error(`vídeo não encontrado: ${spec.video}`);
        if (!GLib.find_program_in_path('mpv'))
            throw new Error('o mpv não está instalado');
        this._clones = [];
        this._paused = null;
        this._onClonesAdded = onClonesAdded;
        this._focusBefore = global.display.focus_window;

        const launcher = new Gio.SubprocessLauncher({flags: Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE});
        if (GLib.file_test(NVIDIA_EGL, GLib.FileTest.EXISTS))
            launcher.setenv('__EGL_VENDOR_LIBRARY_FILENAMES', NVIDIA_EGL, true);
        const client = Meta.WaylandClient.new_subprocess(global.context, launcher, mpvArgv(spec));
        this._client = client;
        client.get_subprocess().wait_async(null, () => {
            if (this._client !== client)
                return;
            this._client = null;
            onExit();
        });
        global.display.connectObject('window-created', (_display, window) => this._windowCreated(window), this);
    }

    get actors() {
        return this._clones;
    }

    ownsWindow(window) {
        if (!this._client || !window)
            return false;
        if (this._client.owns_window(window))
            return true;
        const pid = Number(this._client.get_subprocess()?.get_identifier());
        return pid > 0 && window.get_pid() === pid;
    }

    update() {}

    setPaused(paused) {
        if (!this._client || this._paused === paused)
            return;
        this._paused = paused;
        sendToMpv(['set_property', 'pause', paused], () => {
            this._paused = null;
        });
    }

    _windowCreated(window) {
        if (!this.ownsWindow(window))
            return;
        window.set_type?.(Meta.WindowType.DESKTOP);
        window.hide_from_window_list?.();
        window.stick();
        GLib.timeout_add(GLib.PRIORITY_DEFAULT, HIDE_WINDOW_RETRY_MS, () => this._replaceWithClones(window));
        window.connectObject('focus', () => this._giveFocusBack(window), this);
    }

    _replaceWithClones(window) {
        const actor = window.get_compositor_private();
        if (!this.ownsWindow(window))
            return GLib.SOURCE_REMOVE;
        if (!actor?.visible)
            return GLib.SOURCE_CONTINUE;
        actor.add_effect(new UnclippedEffect());
        actor.hide();
        actor.reactive = false;
        actor.connectObject('notify::visible', () => {
            if (actor.visible && this.ownsWindow(window))
                actor.hide();
        }, this);
        for (const monitor of Main.layoutManager.monitors) {
            const clone = new Clutter.Clone({source: actor, x: monitor.x, y: monitor.y, width: monitor.width, height: monitor.height});
            Main.layoutManager._backgroundGroup.add_child(clone);
            this._clones.push(clone);
        }
        this._onClonesAdded();
        this._giveFocusBack(window);
        return GLib.SOURCE_REMOVE;
    }

    _giveFocusBack(window) {
        if (global.display.focus_window !== window)
            return;
        const before = this._focusBefore;
        if (before && before !== window && !before.minimized)
            Main.activateWindow(before);
        else
            global.display.unset_input_focus(global.get_current_time());
    }

    destroy() {
        global.display.disconnectObject(this);
        this._clones.forEach(clone => clone.destroy());
        this._clones = [];
        const client = this._client;
        this._client = null;
        client?.get_subprocess()?.force_exit();
    }
}
