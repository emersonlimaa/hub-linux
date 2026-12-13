import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export const LOADER_VERSION = 1;

const CODE_DIR = 'code';
const CURRENT_FILE = 'current.json';
const ENTRY_POINT = 'main.js';
const STYLESHEET = 'stylesheet.css';
const SETTLE_MS = 300;

const LOADER_KEY = 'mylinux-loader';
const RUNNING_CODE_KEY = 'mylinux-code';
const ERROR_KEY = 'mylinux-error';
const ERROR_FOLDER_KEY = 'mylinux-error-folder';

function isSafeFolderName(folder) {
    return typeof folder === 'string' && folder !== '' && !folder.includes('/') && !folder.startsWith('.');
}

export default class MyLinuxLoader extends Extension {
    async enable() {
        this._enabled = true;
        this._removeShellStylesheet();
        this._watchCodeDir();
        await this._queueSwitch();
    }

    disable() {
        this._enabled = false;
        this._monitor?.cancel();
        this._monitor = null;
        if (this._settleId) {
            GLib.source_remove(this._settleId);
            this._settleId = 0;
        }
        this._stopCode();
    }

    _queueSwitch() {
        this._queue = (this._queue ?? Promise.resolve())
            .then(() => this._switchCode())
            .catch(e => logError(e, 'MyLinux: troca de código'));
        return this._queue;
    }

    async _switchCode() {
        if (!this._enabled)
            return;
        const target = this._target();
        if (!target) {
            await this._restorePrevious();
            return;
        }
        if (this._current?.code && this._current.folder === target.folder) {
            if (this._entry()?.metadata[ERROR_KEY])
                this._announce();
            return;
        }

        let module;
        try {
            module = await import(target.dir.get_child(ENTRY_POINT).get_uri());
        } catch (e) {
            await this._fail(target, e);
            return;
        }
        if (!this._enabled)
            return;

        this._stopCode();
        try {
            await this._startCode(module, target);
        } catch (e) {
            await this._fail(target, e);
            return;
        }
        this._announce();
    }

    async _fail(target, error) {
        this._reportFailure(target, error);
        await this._restorePrevious();
    }

    async _restorePrevious() {
        const previous = this._current;
        if (!this._enabled || previous?.code || !previous?.module)
            return;
        try {
            await this._startCode(previous.module, previous);
        } catch (e) {
            logError(e, 'MyLinux: o código anterior também não ligou');
        }
    }

    async _startCode(module, target) {
        const code = new module.default({
            ...this.metadata,
            dir: target.dir,
            path: target.dir.get_path(),
            version: target.version,
        });
        this._loadStylesheet(target.dir);
        try {
            await code.enable();
        } catch (e) {
            try {
                code.disable();
            } catch {}
            this._unloadStylesheet();
            throw e;
        }
        this._current = {...target, module, code};
    }

    _stopCode() {
        const code = this._current?.code;
        if (!code)
            return;
        this._current.code = null;
        try {
            code.disable();
        } catch (e) {
            logError(e, 'MyLinux: desligar o código');
        }
        this._unloadStylesheet();
    }

    _target() {
        return this._installedTarget() ?? this._bundledTarget();
    }

    _installedTarget() {
        const codeDir = this.dir.get_child(CODE_DIR);
        try {
            const [, bytes] = codeDir.get_child(CURRENT_FILE).load_contents(null);
            const {folder, version} = JSON.parse(new TextDecoder().decode(bytes));
            if (!isSafeFolderName(folder))
                throw new Error(`pasta inválida em ${CURRENT_FILE}: ${folder}`);
            return {folder, version: Number(version) || this.metadata.version, dir: codeDir.get_child(folder)};
        } catch (e) {
            if (!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.NOT_FOUND))
                logError(e, `MyLinux: ler ${CURRENT_FILE}`);
            return null;
        }
    }

    _bundledTarget() {
        if (!this.dir.get_child(ENTRY_POINT).query_exists(null))
            return null;
        return {folder: '', version: this.metadata.version, dir: this.dir};
    }

    _watchCodeDir() {
        try {
            this._monitor = this.dir.get_child(CODE_DIR).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, null);
            this._monitor.connect('changed', (_monitor, file, otherFile) => {
                if (file?.get_basename() === CURRENT_FILE || otherFile?.get_basename() === CURRENT_FILE)
                    this._switchWhenSettled();
            });
        } catch (e) {
            logError(e, 'MyLinux: vigiar a pasta do código');
        }
    }

    _switchWhenSettled() {
        if (this._settleId)
            GLib.source_remove(this._settleId);
        this._settleId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, SETTLE_MS, () => {
            this._settleId = 0;
            this._queueSwitch();
            return GLib.SOURCE_REMOVE;
        });
    }

    _entry() {
        return Main.extensionManager.lookup(this.uuid);
    }

    _announce() {
        const entry = this._entry();
        if (!entry)
            return;
        entry.metadata.version = this._current.version;
        entry.metadata[RUNNING_CODE_KEY] = this._current.folder;
        entry.metadata[LOADER_KEY] = LOADER_VERSION;
        delete entry.metadata[ERROR_KEY];
        delete entry.metadata[ERROR_FOLDER_KEY];
        Main.extensionManager.emit('extension-state-changed', entry);
    }

    _reportFailure(target, error) {
        logError(error, `MyLinux: o código de ${target.folder || 'agora'} não ligou`);
        const entry = this._entry();
        if (!entry)
            return;
        entry.metadata[LOADER_KEY] = LOADER_VERSION;
        entry.metadata[ERROR_KEY] = `${target.folder}: ${error.message}`;
        entry.metadata[ERROR_FOLDER_KEY] = target.folder;
        Main.extensionManager.emit('extension-state-changed', entry);
    }

    _theme() {
        return St.ThemeContext.get_for_stage(global.stage).get_theme();
    }

    _removeShellStylesheet() {
        const entry = this._entry();
        if (!entry?.stylesheet)
            return;
        this._theme().unload_stylesheet(entry.stylesheet);
        delete entry.stylesheet;
    }

    _loadStylesheet(dir) {
        const file = dir.get_child(STYLESHEET);
        if (!file.query_exists(null))
            return;
        this._theme().load_stylesheet(file);
        this._stylesheet = file;
    }

    _unloadStylesheet() {
        if (!this._stylesheet)
            return;
        this._theme().unload_stylesheet(this._stylesheet);
        this._stylesheet = null;
    }
}
