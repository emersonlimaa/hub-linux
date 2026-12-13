import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Pango from 'gi://Pango';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as BoxPointer from 'resource:///org/gnome/shell/ui/boxpointer.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {openAppPage} from './app.js';
import {readJson} from './settings.js';

export const FOLDER_PREFIX = 'mylinux-folder-';
const COLUMNS = 4;
const ICON_SIZE = 48;

function folderIdOf(app) {
    const id = app?.get_id?.() ?? '';
    if (!id.startsWith(FOLDER_PREFIX) || !id.endsWith('.desktop'))
        return null;
    return id.slice(FOLDER_PREFIX.length, -'.desktop'.length);
}

function isFolderId(id) {
    return (id ?? '').startsWith(FOLDER_PREFIX);
}

function nearestEdge(actor) {
    const [x, y] = actor.get_transformed_position();
    const [width, height] = actor.get_transformed_size();
    const monitor = Main.layoutManager.findMonitorForActor(actor) ?? Main.layoutManager.primaryMonitor;
    const cx = x + width / 2 - monitor.x;
    const cy = y + height / 2 - monitor.y;
    const edges = [
        [St.Side.BOTTOM, monitor.height - cy],
        [St.Side.TOP, cy],
        [St.Side.LEFT, cx],
        [St.Side.RIGHT, monitor.width - cx],
    ];
    edges.sort((a, b) => a[1] - b[1]);
    return edges[0][0];
}

function findAppIcon(actor, app) {
    if (actor.app === app && actor.is_mapped())
        return actor;
    for (const child of actor.get_children()) {
        const found = findAppIcon(child, app);
        if (found)
            return found;
    }
    return null;
}

function appIconUnderPointer(app) {
    const [x, y] = global.get_pointer();
    for (let actor = global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE, x, y); actor; actor = actor.get_parent()) {
        if (actor.app === app)
            return actor;
    }
    return null;
}

function appButton(app, onActivate) {
    const box = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL});
    box.add_child(app.create_icon_texture(ICON_SIZE));
    const label = new St.Label({text: app.get_name(), style_class: 'mylinux-folder-app-label'});
    label.clutter_text.ellipsize = Pango.EllipsizeMode.END;
    box.add_child(label);

    const button = new St.Button({
        child: box,
        style_class: 'mylinux-folder-app',
        can_focus: true,
        track_hover: true,
        accessible_name: app.get_name(),
    });
    button.connect('clicked', onActivate);
    return button;
}

export class FolderManager {
    constructor(settings, injections) {
        this._settings = settings;
        this._folders = [];
        this._open = null;

        this._load();
        this._settings.connectObject('changed::folders', () => this._load(), this);
        this._hideFoldersFromAppGrid(injections);
        this._openFoldersAsMenus(injections);
    }

    destroy() {
        this._close();
        this._settings.disconnectObject(this);
        this._settings = null;
        GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this._reloadAppGrid();
            return GLib.SOURCE_REMOVE;
        });
    }

    _hideFoldersFromAppGrid(injections) {
        injections.overrideMethod(Shell.AppSystem.prototype, 'get_installed', original => function () {
            return original.call(this).filter(info => !isFolderId(info.get_id()));
        });
        injections.overrideMethod(Shell.AppSystem, 'search', original => function (terms) {
            return original.call(this, terms)
                .map(group => group.filter(id => !isFolderId(id)))
                .filter(group => group.length > 0);
        });
        this._reloadAppGrid();
    }

    _openFoldersAsMenus(injections) {
        const manager = this;
        for (const method of ['activate', 'activate_full', 'open_new_window']) {
            injections.overrideMethod(Shell.App.prototype, method, original => function (...args) {
                const id = folderIdOf(this);
                if (id === null)
                    return original.call(this, ...args);
                manager.show(id, this);
                return undefined;
            });
        }
    }

    _reloadAppGrid() {
        try {
            Main.overview._overview?.controls?.appDisplay?._redisplay();
        } catch (e) {
            console.debug(`MyLinux: grade não recarregada: ${e.message}`);
        }
    }

    _load() {
        this._folders = readJson(this._settings, 'folders', []);
    }

    show(id, app = null) {
        const folder = this._folders.find(f => f.id === id);
        if (!folder)
            return;

        const wasOpen = this._open?.id === id;
        this._close();
        if (wasOpen)
            return;

        app ??= Shell.AppSystem.get_default().lookup_app(`${FOLDER_PREFIX}${id}.desktop`);
        let anchor = app ? appIconUnderPointer(app) ?? findAppIcon(Main.uiGroup, app) : null;
        let pointerAnchor = null;
        if (!anchor) {
            const [x, y] = global.get_pointer();
            pointerAnchor = new St.Widget({width: 1, height: 1, x, y});
            Main.uiGroup.add_child(pointerAnchor);
            anchor = pointerAnchor;
        }

        const menu = new PopupMenu.PopupMenu(anchor, 0.5, nearestEdge(anchor));
        menu.actor.add_style_class_name('mylinux-folder-menu');
        Main.uiGroup.add_child(menu.actor);
        menu.actor.hide();

        const menuManager = new PopupMenu.PopupMenuManager(anchor);
        menuManager.addMenu(menu);
        const firstButton = this._fill(menu, folder);

        this._open = {id, menu};
        menu.connect('open-state-changed', (_menu, open) => {
            if (open) {
                firstButton?.grab_key_focus();
                return;
            }
            GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
                if (this._open?.menu === menu)
                    this._open = null;
                menuManager.removeMenu(menu);
                menu.destroy();
                pointerAnchor?.destroy();
                return GLib.SOURCE_REMOVE;
            });
        });

        menu.open(BoxPointer.PopupAnimation.FULL);
    }

    _close() {
        this._open?.menu.close(BoxPointer.PopupAnimation.NONE);
    }

    _fill(menu, folder) {
        const content = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-folder'});
        content.add_child(new St.Label({text: folder.name, style_class: 'mylinux-folder-title'}));

        const layout = new Clutter.GridLayout({column_spacing: 4, row_spacing: 4});
        content.add_child(new St.Widget({layout_manager: layout, style_class: 'mylinux-folder-grid'}));

        const appSystem = Shell.AppSystem.get_default();
        const apps = (folder.apps ?? []).map(appId => appSystem.lookup_app(appId)).filter(Boolean);
        const buttons = apps.map((app, index) => {
            const button = appButton(app, () => {
                menu.close(BoxPointer.PopupAnimation.FULL);
                app.activate();
            });
            layout.attach(button, index % COLUMNS, Math.floor(index / COLUMNS), 1, 1);
            return button;
        });
        if (buttons.length === 0)
            content.add_child(new St.Label({text: 'Pasta vazia', style_class: 'mylinux-folder-empty'}));

        const edit = new St.Button({
            label: 'Editar pasta',
            style_class: 'mylinux-folder-edit',
            x_align: Clutter.ActorAlign.END,
            can_focus: true,
        });
        edit.connect('clicked', () => {
            menu.close(BoxPointer.PopupAnimation.FULL);
            openAppPage('dock');
        });
        content.add_child(edit);

        menu.box.add_child(content);
        return buttons[0] ?? null;
    }
}
