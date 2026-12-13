import {openAppPage} from '../app.js';
import {BarModule, cacheFile, formatSpeed, nowSeconds, onPress, readJsonFile} from './module.js';

const DOWNLOADS_FILE = cacheFile('downloads.json');
const STALE_SECONDS = 30;
const REFRESH_SECONDS = 5;

function describe(data, running) {
    const parts = [`${running} baixando`];
    if (data.queued)
        parts.push(`${data.queued} na fila`);
    if (data.fraction !== null && data.fraction !== undefined)
        parts.push(`${Math.round(data.fraction * 100)}% do total`);
    return parts.join(', ');
}

export class DownloadsModule extends BarModule {
    constructor(config, context) {
        super(config, context, {menu: false});
        this.icon('folder-download-symbolic');
        this._label = this.label('', 'mylinux-bar-label mylinux-bar-numbers');
        this.button.visible = false;
        onPress(this.button, () => openAppPage('downloads'));
        this.watchFile(DOWNLOADS_FILE, () => this._sync());
        this.every(REFRESH_SECONDS, () => this._sync());
    }

    _sync() {
        const data = readJsonFile(DOWNLOADS_FILE);
        const age = nowSeconds() - (Number(data?.updated) || 0);
        const running = Number(data?.running) || 0;
        this.button.visible = running > 0 && age < STALE_SECONDS;
        if (!this.button.visible)
            return;
        const speed = Number(data.speed) || 0;
        this._label.text = speed > 0 ? `${running} · ${formatSpeed(speed)}` : String(running);
        this.button.accessible_name = `Downloads: ${describe(data, running)}`;
    }
}
