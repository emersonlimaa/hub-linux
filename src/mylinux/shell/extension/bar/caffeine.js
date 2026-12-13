import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

import {BarModule, onPress} from './module.js';

const INHIBIT_SUSPEND = 4;
const INHIBIT_IDLE = 8;

let inhibitCookie = 0;

function callSessionManager(method, parameters, replyType, onReply) {
    Gio.DBus.session.call('org.gnome.SessionManager', '/org/gnome/SessionManager', 'org.gnome.SessionManager',
        method, parameters, replyType, Gio.DBusCallFlags.NONE, -1, null, (connection, result) => {
            try {
                onReply?.(connection.call_finish(result));
            } catch (e) {
                console.warn(`MyLinux: cafeína: ${e.message}`);
            }
        });
}

export function releaseCaffeine() {
    if (!inhibitCookie)
        return;
    callSessionManager('Uninhibit', new GLib.Variant('(u)', [inhibitCookie]), null);
    inhibitCookie = 0;
}

export class CaffeineModule extends BarModule {
    constructor(config, context) {
        super(config, context, {menu: false});
        this._icon = this.icon('my-caffeine-off-symbolic');
        onPress(this.button, () => this._toggle());
        this._sync();
    }

    _toggle() {
        if (inhibitCookie) {
            releaseCaffeine();
            this._sync();
            return;
        }
        const parameters = new GLib.Variant('(susu)', ['mylinux', 0, 'Cafeína do MyLinux', INHIBIT_SUSPEND | INHIBIT_IDLE]);
        callSessionManager('Inhibit', parameters, new GLib.VariantType('(u)'), reply => {
            [inhibitCookie] = reply.deepUnpack();
            this._sync();
        });
    }

    _sync() {
        this._icon.icon_name = inhibitCookie ? 'my-caffeine-on-symbolic' : 'my-caffeine-off-symbolic';
        if (inhibitCookie)
            this.button.add_style_pseudo_class('checked');
        else
            this.button.remove_style_pseudo_class('checked');
    }
}
