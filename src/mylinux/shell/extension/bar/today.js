import Clutter from 'gi://Clutter';
import Pango from 'gi://Pango';
import St from 'gi://St';

import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {openAppPage, runCli} from '../app.js';
import {readFile} from '../desk/base.js';
import {BarModule, cacheFile, parseJson} from './module.js';
import {roundButton} from './popover.js';

const TODAY_FILE = cacheFile('today.json');
const REFRESH_SECONDS = 30;
const MAX_ITEMS = 8;
const TYPE_NOTES = {reply: ' · responder ao Claude', awaiting: ' · esperando outra pessoa'};

function todoItems(text) {
    const todo = parseJson(text)?.todo;
    return Array.isArray(todo) ? todo : [];
}

export class TodayModule extends BarModule {
    constructor(config, context) {
        super(config, context);
        this.icon('object-select-symbolic');
        this._label = this.label('', 'mylinux-bar-label mylinux-bar-numbers');
        this.button.visible = false;
        this._lastText = '';
        this.watchFile(TODAY_FILE, () => this._sync());
        this.every(REFRESH_SECONDS, () => this._sync());
        this._sync();
    }

    _sync() {
        const text = readFile(TODAY_FILE);
        if (text === this._lastText)
            return;
        this._lastText = text;
        const todo = todoItems(text);
        this.button.visible = todo.length > 0;
        this._label.text = String(todo.length);
        this.button.accessible_name = `Tarefas: ${todo.length}`;
        this._fillMenu(todo);
    }

    _fillMenu(todo) {
        const menu = this.button.menu;
        menu.removeAll();
        const title = new PopupMenu.PopupMenuItem(todo.length ? `Tarefas (${todo.length})` : 'Nenhuma tarefa aberta', {reactive: false});
        title.label.add_style_class_name('mylinux-today-title');
        menu.addMenuItem(title);
        for (const item of todo.slice(0, MAX_ITEMS))
            menu.addMenuItem(this._itemRow(item));
        if (todo.length > MAX_ITEMS)
            menu.addMenuItem(new PopupMenu.PopupMenuItem(`E mais ${todo.length - MAX_ITEMS} no MyLinux`, {reactive: false}));
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        const open = new PopupMenu.PopupMenuItem('Abrir no MyLinux');
        open.connect('activate', () => openAppPage('today'));
        menu.addMenuItem(open);
    }

    _itemRow(item) {
        const row = new PopupMenu.PopupBaseMenuItem({style_class: 'mylinux-today-item'});
        const texts = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, x_expand: true});
        const text = new St.Label({text: item.text, style_class: 'mylinux-today-text'});
        text.clutter_text.line_wrap = true;
        text.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;
        texts.add_child(text);
        const source = `${item.project}${TYPE_NOTES[item.type] ?? ''}`;
        texts.add_child(new St.Label({
            text: item.command ? `${source} · clique para copiar o comando` : source,
            style_class: 'mylinux-today-source',
        }));
        row.add_child(texts);
        if (item.id)
            row.add_child(this._doneButton(item.id, row));
        row.connect('activate', () => {
            if (item.command)
                St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, item.command);
            else
                openAppPage('today');
        });
        return row;
    }

    _doneButton(id, row) {
        const button = roundButton('object-select-symbolic', 'Feito', {iconSize: 14});
        button.connect('clicked', () => {
            runCli('today', 'done', id);
            row.destroy();
        });
        return button;
    }
}
