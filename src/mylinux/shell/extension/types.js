import GLib from 'gi://GLib';

const CODE_FOLDER = GLib.path_get_basename(GLib.path_get_dirname(GLib.filename_from_uri(import.meta.url)[0]));

export function typeName(name) {
    return `MyLinux_${name}_${CODE_FOLDER}`.replace(/[^a-z0-9+_-]/gi, '_');
}
