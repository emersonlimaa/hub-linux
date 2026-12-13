import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export class ScreenCastScanout {
    constructor() {
        this._handles = new Map();
        this._inhibited = false;
        this._controller = global.backend.get_remote_access_controller();
        if (!this._controller)
            return;

        this._newHandleId = this._controller.connect('new-handle', (_controller, handle) => this._add(handle));
        for (const handle of this._handlesAlreadyOpen())
            this._add(handle);
    }

    _handlesAlreadyOpen() {
        const status = Main.panel?.statusArea ?? {};
        return [
            ...status.screenSharing?._handles ?? [],
            ...status.quickSettings?._remoteAccess?._handles ?? [],
        ];
    }

    get active() {
        return this._inhibited;
    }

    get count() {
        return this._handles.size;
    }

    _add(handle) {
        if (this._handles.has(handle))
            return;
        const stoppedId = handle.connect('stopped', () => {
            handle.disconnect(stoppedId);
            this._handles.delete(handle);
            this._sync();
        });
        this._handles.set(handle, stoppedId);
        this._sync();
    }

    _sync() {
        const inhibit = this._handles.size > 0;
        if (inhibit === this._inhibited)
            return;
        this._inhibited = inhibit;
        if (inhibit)
            global.compositor.disable_unredirect();
        else
            global.compositor.enable_unredirect();
    }

    destroy() {
        if (this._newHandleId) {
            this._controller.disconnect(this._newHandleId);
            this._newHandleId = 0;
        }
        for (const [handle, stoppedId] of this._handles)
            handle.disconnect(stoppedId);
        this._handles.clear();
        this._sync();
        this._controller = null;
    }
}
