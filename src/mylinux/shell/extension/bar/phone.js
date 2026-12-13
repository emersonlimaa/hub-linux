import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import Pango from 'gi://Pango';
import St from 'gi://St';

import {BarModule, parseJson} from './module.js';
import {Debouncer, ServiceProxy, pillButton, popoverHeader, popoverItem, popoverSlider, roundButton, wrappedLabel} from './popover.js';

const BUS_NAME = 'io.github.emersonlimaa.MyLinux.Phone';
const OBJECT_PATH = '/io/github/emersonlimaa/MyLinux/Phone';
const PhoneProxy = Gio.DBusProxy.makeProxyWrapper(`
<node>
  <interface name="${BUS_NAME}">
    <method name="State">
      <arg type="s" name="json" direction="out"/>
    </method>
    <method name="Control">
      <arg type="s" name="action" direction="in"/>
      <arg type="s" name="value" direction="in"/>
      <arg type="s" name="json" direction="out"/>
    </method>
    <signal name="Changed">
      <arg type="s" name="json"/>
    </signal>
  </interface>
</node>`);

const SLIDER_DELAY_MS = 500;
const NO_REPLY = 'O serviço do MyLinux não respondeu';
const NOT_RUNNING = 'O serviço do MyLinux não está rodando';
const DIMMED = 128;
const DEFAULT_VOLUME = {level: 0, max: 15};

function switchValue(on) {
    return on ? 'on' : 'off';
}

function screenNote(data) {
    if (data.mirror)
        return ' · espelho aberto';
    if (data.desk)
        return ' · Mesa na tela';
    return data.screen ? '' : ' · tela apagada';
}

function shortAppName(app) {
    return app?.split('.').pop();
}

export class PhoneModule extends BarModule {
    constructor(config, context) {
        super(config, context);
        this._icon = this.icon('phone-symbolic');
        this._label = this.label('', 'mylinux-bar-label mylinux-bar-numbers');
        this._label.visible = false;
        this._data = null;
        this._painting = false;
        this._debouncer = new Debouncer();
        this._item = popoverItem(this.button);
        this._buildPanel();
        this.button.menu.connect('open-state-changed', (_menu, open) => {
            if (open)
                this._request();
        });
        this._service = new ServiceProxy(PhoneProxy, BUS_NAME, OBJECT_PATH, {
            onChanged: json => this._receive(json),
            onOwnerChanged: () => this._request(),
        });
    }

    _request() {
        if (!this._service.running) {
            this._apply({connected: false, error: NOT_RUNNING});
            return;
        }
        if (this._requesting)
            return;
        this._requesting = true;
        this._service.proxy.StateRemote((result, error) => {
            this._requesting = false;
            if (this._destroyed)
                return;
            if (error)
                this._apply({connected: false, error: NO_REPLY});
            else
                this._receive(result[0]);
        });
    }

    _receive(json) {
        const data = parseJson(json);
        if (data)
            this._apply(data);
        else
            console.warn('MyLinux: celular: resposta ilegível');
    }

    _control(action, value = '') {
        if (!this._service.running)
            return;
        this._service.proxy.ControlRemote(action, String(value), (result, error) => {
            if (this._destroyed)
                return;
            if (error)
                this._showError(NO_REPLY);
            else
                this._receive(result[0]);
        });
    }

    _showError(text) {
        this._errorLabel.text = text || '';
        this._errorLabel.visible = Boolean(text);
    }

    _actionButton(iconName, accessibleName, action, options = {}) {
        const button = roundButton(iconName, accessibleName, options);
        button.connect('clicked', () => this._control(action));
        return button;
    }

    _sliderRow(iconName, accessibleName, action) {
        const row = new St.BoxLayout({style_class: 'mylinux-phone-row', x_expand: true});
        row.add_child(new St.Icon({icon_name: iconName, icon_size: 16, style_class: 'mylinux-phone-icon', y_align: Clutter.ActorAlign.CENTER}));
        const slider = popoverSlider(0, accessibleName);
        slider.x_expand = true;
        slider.connect('notify::value', () => {
            if (!this._painting)
                this._debouncer.run(action, SLIDER_DELAY_MS, () => this._control(action, Math.round(slider.value * 100)));
        });
        row.add_child(slider);
        return {row, slider};
    }

    _togglePill(text, action) {
        const pill = pillButton(text, {toggle: true});
        pill.connect('clicked', () => this._control(action, switchValue(pill.checked)));
        return pill;
    }

    _group(...children) {
        const group = new St.BoxLayout({style_class: 'mylinux-popover-group'});
        children.forEach(child => group.add_child(child));
        return group;
    }

    _buildPanel() {
        const panel = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-popover'});
        const refresh = roundButton('view-refresh-symbolic', 'Atualizar');
        refresh.connect('clicked', () => this._request());
        this._header = popoverHeader('phone-symbolic', 'Celular', refresh);
        panel.add_child(this._header.actor);

        this._body = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-phone-body'});
        this._body.add_child(this._volumeRow());
        this._body.add_child(this._musicBlock());
        const brightness = this._sliderRow('display-brightness-symbolic', 'Brilho', 'brightness');
        this._brightness = brightness.slider;
        this._body.add_child(brightness.row);
        this._body.add_child(this._switches());
        this._body.add_child(this._screenActions());
        this._body.add_child(this._group(this._mirrorButton()));
        panel.add_child(this._body);

        this._errorLabel = wrappedLabel('mylinux-popover-error', {text: ''});
        panel.add_child(this._errorLabel);
        this._item.add_child(panel);
    }

    _volumeRow() {
        const volume = this._sliderRow('audio-volume-medium-symbolic', 'Volume', 'volume');
        this._volume = volume.slider;
        volume.row.add_child(this._actionButton('audio-volume-muted-symbolic', 'Mudo', 'muted'));
        return volume.row;
    }

    _musicBlock() {
        const music = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style_class: 'mylinux-popover-tile mylinux-phone-music'});
        this._track = new St.Label({text: 'Nada tocando', style_class: 'mylinux-popover-name'});
        this._track.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        this._artist = new St.Label({text: '', style_class: 'mylinux-popover-detail'});
        this._artist.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        const controls = new St.BoxLayout({x_align: Clutter.ActorAlign.CENTER, style_class: 'mylinux-phone-controls'});
        this._play = this._actionButton('media-playback-start-symbolic', 'Tocar ou pausar', 'play', {large: true});
        controls.add_child(this._actionButton('media-skip-backward-symbolic', 'Anterior', 'previous'));
        controls.add_child(this._play);
        controls.add_child(this._actionButton('media-skip-forward-symbolic', 'Próxima', 'next'));
        music.add_child(this._track);
        music.add_child(this._artist);
        music.add_child(controls);
        return music;
    }

    _switches() {
        this._dnd = this._togglePill('Não perturbe', 'dnd');
        this._wifi = this._togglePill('Wi-Fi', 'wifi');
        this._bluetooth = this._togglePill('Bluetooth', 'bluetooth');
        return this._group(this._dnd, this._wifi, this._bluetooth);
    }

    _screenActions() {
        this._screen = pillButton('Apagar a tela');
        this._screen.connect('clicked', () => this._control('screen', switchValue(!this._data?.screen)));
        this._desk = pillButton('Pôr a Mesa na tela');
        this._desk.connect('clicked', () => this._control('desk'));
        return this._group(this._screen, this._desk);
    }

    _mirrorButton() {
        this._mirror = pillButton('Abrir o espelho');
        this._mirror.connect('clicked', () => {
            const open = !this._data?.mirror;
            if (open)
                this.button.menu.close();
            this._control('mirror', switchValue(open));
        });
        return this._mirror;
    }

    _apply(data) {
        this._data = data;
        const connected = Boolean(data?.connected);
        this._body.visible = connected;
        this._showError(data?.error);
        if (!connected) {
            this._label.visible = false;
            this._icon.opacity = DIMMED;
            this._header.subtitle.text = 'Ligue o celular no cabo USB, com a depuração USB autorizada';
            return;
        }
        this._icon.opacity = 255;
        this._showBattery(data);
        this._showLevels(data);
        this._showMusic(data.music);
        this._dnd.checked = Boolean(data.dnd);
        this._wifi.checked = Boolean(data.wifi);
        this._bluetooth.checked = Boolean(data.bluetooth);
        this._screen.label = data.screen ? 'Apagar a tela' : 'Acender a tela';
        this._desk.label = data.desk ? 'Mesa na tela' : 'Pôr a Mesa na tela';
        this._desk.checked = Boolean(data.desk);
        this._mirror.label = data.mirror ? 'Fechar o espelho' : 'Abrir o espelho';
    }

    _showBattery(data) {
        const battery = data.battery ?? {};
        const level = battery.level ?? '?';
        this._label.text = `${level}%`;
        this._label.visible = true;
        this._header.title.text = data.model || 'Celular';
        this._header.subtitle.text = `Bateria ${level}%${battery.loading ? ' · carregando' : ''}${screenNote(data)}`;
    }

    _showLevels(data) {
        const volume = data.volume ?? DEFAULT_VOLUME;
        this._painting = true;
        this._volume.value = volume.max ? volume.level / volume.max : 0;
        this._brightness.value = Math.max(0, Math.min(1, (data.brightness ?? 0) / 100));
        this._painting = false;
    }

    _showMusic(music) {
        this._track.text = music?.title || 'Nada tocando';
        this._artist.text = music
            ? [music.artist, shortAppName(music.app)].filter(Boolean).join(' · ')
            : 'os botões valem para o último player usado';
        this._play.child.icon_name = music?.playing ? 'media-playback-pause-symbolic' : 'media-playback-start-symbolic';
    }

    destroy() {
        this._destroyed = true;
        this._debouncer.clear();
        this._service.destroy();
        super.destroy();
    }
}
