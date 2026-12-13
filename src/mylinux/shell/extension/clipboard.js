import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import St from 'gi://St';

const PRIVATE_TYPES = ['x-kde-passwordManagerHint', 'x-special/gnome-copied-files'];

export class ClipboardBridge {
    constructor(onCopy) {
        this._onCopy = onCopy;
        this._selection = global.display.get_selection();
        this._changedId = this._selection.connect('owner-changed', (selection, type, source) => {
            if (type === Meta.SelectionType.SELECTION_CLIPBOARD && source)
                this._announce(selection.get_mimetypes(Meta.SelectionType.SELECTION_CLIPBOARD) ?? []);
        });
    }

    _announce(mimeTypes) {
        if (mimeTypes.length > 0 && !mimeTypes.some(m => PRIVATE_TYPES.includes(m)))
            this._onCopy(mimeTypes);
    }

    read(mimeType, done) {
        St.Clipboard.get_default().get_content(St.ClipboardType.CLIPBOARD, mimeType, (_clipboard, bytes) => {
            done(bytes ? bytes.toArray() : new Uint8Array(0));
        });
    }

    write(mimeType, data) {
        St.Clipboard.get_default().set_content(St.ClipboardType.CLIPBOARD, mimeType, new GLib.Bytes(data));
    }

    destroy() {
        if (this._changedId) {
            this._selection.disconnect(this._changedId);
            this._changedId = 0;
        }
        this._selection = null;
    }
}
