import Gio from 'gi://Gio';

export function interfaceSettings() {
    return new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
}

export function prefersDark(desktopInterface) {
    return desktopInterface.get_string('color-scheme') === 'prefer-dark';
}

function sameShape(value, fallback) {
    return value !== null && typeof value === typeof fallback && Array.isArray(value) === Array.isArray(fallback);
}

export function readJson(settings, key, fallback) {
    try {
        const value = JSON.parse(settings.get_string(key));
        return sameShape(value, fallback) ? value : fallback;
    } catch (e) {
        console.warn(`MyLinux: ${key} ilegível: ${e.message}`);
        return fallback;
    }
}

export function paletteRoles(settings, desktopInterface) {
    const palette = readJson(settings, 'palette', {});
    const roles = palette[prefersDark(desktopInterface) ? 'dark' : 'light'];
    return roles?.primary ? roles : null;
}
