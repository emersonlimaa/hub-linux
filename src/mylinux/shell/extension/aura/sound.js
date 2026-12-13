import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

const SILENCE = [0, 0, 0, 0];

function parseLevels(line) {
    const values = line.trim().split(/\s+/).map(Number);
    return values.length === 4 && values.every(Number.isFinite) ? values : null;
}

export class SoundListener {
    constructor() {
        this.levels = SILENCE;
        this._process = null;
    }

    start(argv) {
        if (!argv)
            return;
        const process = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
        this._process = process;
        this._readNextLine(process, new Gio.DataInputStream({base_stream: process.get_stdout_pipe()}));
    }

    _readNextLine(process, reader) {
        reader.read_line_async(GLib.PRIORITY_DEFAULT, null, (stream, result) => {
            if (this._process !== process)
                return;
            let line = null;
            try {
                [line] = stream.read_line_finish_utf8(result);
            } catch {}
            if (line === null) {
                this.levels = SILENCE;
                return;
            }
            this.levels = parseLevels(line) ?? this.levels;
            this._readNextLine(process, reader);
        });
    }

    stop() {
        const process = this._process;
        this._process = null;
        process?.force_exit();
        this.levels = SILENCE;
    }
}
