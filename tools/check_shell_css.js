import Gio from 'gi://Gio';
import GIRepository from 'gi://GIRepository?version=3.0';
import GLib from 'gi://GLib';
import System from 'system';

const LIBRARY_ROOTS = ['/usr/lib', '/usr/lib64'];

function childDirs(parent, accepts) {
    const dirs = [];
    try {
        const children = Gio.File.new_for_path(parent).enumerate_children('standard::name', Gio.FileQueryInfoFlags.NONE, null);
        let info;
        while ((info = children.next_file(null))) {
            if (accepts(info.get_name()))
                dirs.push(GLib.build_filenamev([parent, info.get_name()]));
        }
    } catch {}
    return dirs;
}

function shellTypelibDirs() {
    const isMutter = name => name.startsWith('mutter-');
    return LIBRARY_ROOTS.flatMap(root => [
        GLib.build_filenamev([root, 'gnome-shell']),
        ...childDirs(root, isMutter),
        ...childDirs(root, name => name.endsWith('-linux-gnu')).flatMap(multiarch => childDirs(multiarch, isMutter)),
    ]);
}

if (ARGV.length !== 1) {
    printerr('uso: gjs -m tools/check_shell_css.js arquivo.css');
    System.exit(2);
}

const repository = GIRepository.Repository.dup_default();
for (const dir of shellTypelibDirs()) {
    repository.prepend_search_path(dir);
    repository.prepend_library_path(dir);
}
const {default: St} = await import('gi://St');

try {
    new St.Theme().load_stylesheet(Gio.File.new_for_path(ARGV[0]));
    print('ok');
} catch (e) {
    print(`erro: ${e.message}`);
    System.exit(1);
}
