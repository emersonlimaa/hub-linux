import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';

const APP_ID = 'io.github.emersonlimaa.MyLinux.desktop';
const LOCAL_CLI = GLib.build_filenamev([GLib.get_home_dir(), '.local', 'bin', 'mylinux']);

export function openAppPage(page) {
    Shell.AppSystem.get_default().lookup_app(APP_ID)?.launch_action(page, global.get_current_time(), -1);
}

export function cliArgv(...args) {
    const program = GLib.find_program_in_path('mylinux') ??
        (GLib.file_test(LOCAL_CLI, GLib.FileTest.IS_EXECUTABLE) ? LOCAL_CLI : null);
    return program ? [program, ...args] : null;
}

export function runCli(...args) {
    const argv = cliArgv(...args);
    if (!argv)
        return;
    try {
        Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE);
    } catch (e) {
        logError(e, `MyLinux: ${args.join(' ')}`);
    }
}
