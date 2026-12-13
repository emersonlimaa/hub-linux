#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
name="${MYLINUX_TEST_NAME:-mylinux-test}"
work="${MYLINUX_TEST_DIR:-$HOME/.cache/$name}"
home="$work/home"
runtime="/run/user/$(id -u)/$name"
uuid="mylinux@emersonlimaa.github.io"
helper_uuid="mylinux-test@local"
user_theme_uuid="user-theme@gnome-shell-extensions.gcampax.github.com"
wayland_display="wl-$name"

usage() {
    cat <<'EOF'
Um GNOME Shell de teste, sem janela e isolado da sessão: D-Bus, config (dconf), dados e extensões
próprios. Serve para testar a extensão do MyLinux sem sair e entrar na sessão de verdade.

  tools/headless-shell.sh start [LxA]   sobe o Shell (padrão 1600x900), modo ubuntu;
                                        vários monitores: 1920x1080,2560x1440,1920x1080
  tools/headless-shell.sh env           variáveis para rodar comandos dentro dele:
                                        eval "$(tools/headless-shell.sh env)"; mylinux ...
  tools/headless-shell.sh eval 'js'     roda JavaScript no Shell
  tools/headless-shell.sh shot a.png    print da tela
  tools/headless-shell.sh update        instala o código atual no Shell de teste já aberto
  tools/headless-shell.sh relogin [LxA] reinicia o Shell sem reinstalar nada (como sair e entrar)
  tools/headless-shell.sh stop

Pasta de trabalho: MYLINUX_TEST_DIR (padrão ~/.cache/mylinux-test), com a HOME do teste em home/.
MYLINUX_TEST_NAME (padrão mylinux-test): nome do Shell de teste, para rodar mais de um ao mesmo tempo.
PULSE_SERVER (ex.: unix:/run/user/1000/pulse/native): o Shell de teste ouve o som da sessão real.
MYLINUX_TEST_X11=1: sobe também o Xwayland, para apps X11.
Uma extensão auxiliar liga o "unsafe mode", que libera Eval e Screenshot só neste Shell.
EOF
}

bus() { cat "$work/bus" 2>/dev/null; }

environment() {
    cat <<EOF
export HOME='$home' XDG_CONFIG_HOME='$work/config' XDG_DATA_HOME='$work/data' XDG_CACHE_HOME='$work/cache'
export XDG_STATE_HOME='$work/state' XDG_RUNTIME_DIR='$runtime' WAYLAND_DISPLAY=$wayland_display
export XDG_DATA_DIRS=/usr/share/ubuntu:/usr/local/share:/usr/share:/var/lib/snapd/desktop
export XDG_CURRENT_DESKTOP=ubuntu:GNOME XDG_SESSION_TYPE=wayland GDK_BACKEND=wayland
export DBUS_SESSION_BUS_ADDRESS='$(bus)'
export MYLINUX_TEST_DIR='$work' MYLINUX_TEST_NAME='$name'
unset DISPLAY
EOF
}

install_extension() {
    PYTHONPATH="$root/src" python3 -c 'import sys; from pathlib import Path; from mylinux.shell import install_files; print(install_files(Path(sys.argv[1])))' "$1"
}

copy_user_theme_extension() {
    local extensions="$1"
    local real="${REAL_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions/$user_theme_uuid"
    if [ -d "$real" ]; then
        rm -rf "${extensions:?}/$user_theme_uuid"
        cp -r "$real" "$extensions/$user_theme_uuid"
    fi
}

write_helper_extension() {
    local helper="$1/$helper_uuid"
    cat > "$helper/metadata.json" <<EOF
{"uuid": "$helper_uuid", "name": "MyLinux: teste", "description": "Liga o unsafe mode no Shell de teste", "shell-version": ["50"]}
EOF
    cat > "$helper/extension.js" <<'EOF'
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
export default class TestHelper extends Extension {
    enable() { global.context.unsafe_mode = true; }
    disable() {}
}
EOF
}

install_extensions() {
    local extensions="$work/data/gnome-shell/extensions"
    rm -rf "${extensions:?}/$uuid"
    mkdir -p "$extensions/$uuid" "$extensions/$helper_uuid"
    install_extension "$extensions/$uuid" >/dev/null
    copy_user_theme_extension "$extensions"
    write_helper_extension "$extensions"
}

write_run_script() {
    local monitors="$1" x11="$2"
    cat > "$work/run.sh" <<EOF
#!/bin/bash
echo "\$DBUS_SESSION_BUS_ADDRESS" > "$work/bus"
gsettings set org.gnome.shell enabled-extensions "['$helper_uuid', '$uuid', '$user_theme_uuid']"
gsettings set org.gnome.shell disable-user-extensions false
gsettings set org.gnome.shell welcome-dialog-last-shown-version 999
gsettings set org.gnome.desktop.interface color-scheme prefer-dark
gsettings set org.gnome.desktop.interface gtk-theme Yaru-purple-dark
gsettings set org.gnome.desktop.interface icon-theme Yaru-purple-dark
gsettings set org.gnome.desktop.interface accent-color purple
exec gnome-shell --headless$monitors$x11 --mode=ubuntu --wayland-display=$wayland_display
EOF
    chmod +x "$work/run.sh"
}

launch() {
    env -i HOME="$home" USER="$USER" PATH=/usr/bin:/bin LANG="${LANG:-pt_BR.UTF-8}" \
        XDG_CONFIG_HOME="$work/config" XDG_DATA_HOME="$work/data" XDG_CACHE_HOME="$work/cache" \
        XDG_STATE_HOME="$work/state" XDG_RUNTIME_DIR="$runtime" \
        XDG_DATA_DIRS=/usr/share/ubuntu:/usr/local/share:/usr/share:/var/lib/snapd/desktop \
        XDG_CURRENT_DESKTOP=ubuntu:GNOME XDG_SESSION_TYPE=wayland GNOME_SHELL_SESSION_MODE=ubuntu \
        ${PULSE_SERVER:+PULSE_SERVER="$PULSE_SERVER"} \
        setsid -f dbus-run-session -- "$work/run.sh" > "$work/shell.log" 2>&1
}

wait_until_ready() {
    local size="$1"
    for _ in $(seq 1 60); do
        if [ -s "$work/bus" ] && run_eval "Main.layoutManager._startingUp ? 'iniciando' : 'pronto'" 2>/dev/null | grep -q pronto; then
            echo "Shell de teste pronto ($size)"
            return 0
        fi
        sleep 0.5
    done
    echo "o Shell de teste não subiu; veja $work/shell.log" >&2
    return 1
}

start() {
    local size="${1:-1600x900}" monitors="" one
    for one in ${size//,/ }; do
        monitors="$monitors --virtual-monitor $one"
    done
    local x11=" --no-x11"
    [ "${MYLINUX_TEST_X11:-}" = 1 ] && x11=""
    stop >/dev/null 2>&1 || true
    mkdir -p "$home" "$work/config" "$work/data" "$work/cache" "$work/state" "$runtime"
    chmod 700 "$runtime"
    rm -f "$work/bus"
    mkdir -p "$work/Desktop"
    echo "XDG_DESKTOP_DIR=\"$work/Desktop\"" > "$work/config/user-dirs.dirs"
    [ "${MYLINUX_TEST_KEEP:-}" = 1 ] || install_extensions
    write_run_script "$monitors" "$x11"
    launch
    wait_until_ready "$size"
}

run_eval() {
    DBUS_SESSION_BUS_ADDRESS="$(bus)" gdbus call --session --dest org.gnome.Shell \
        --object-path /org/gnome/Shell --method org.gnome.Shell.Eval "$1"
}

shot() {
    local out
    out="$(realpath -m "$1")"
    DBUS_SESSION_BUS_ADDRESS="$(bus)" gdbus call --session --dest org.gnome.Shell.Screenshot \
        --object-path /org/gnome/Shell/Screenshot --method org.gnome.Shell.Screenshot.Screenshot \
        false false "$out" >/dev/null
    echo "$out"
}

ancestors_of_this_script() {
    local pids=" " pid=$$
    while [ -n "$pid" ] && [ "$pid" -gt 1 ]; do
        pids="$pids$pid "
        pid="$(awk '/^PPid:/ {print $2}' "/proc/$pid/status" 2>/dev/null)"
    done
    echo "$pids"
}

stop() {
    local pid spared
    spared="$(ancestors_of_this_script)"
    for pid in $(pgrep -u "$(id -u)"); do
        case "$spared" in *" $pid "*) continue ;; esac
        if { tr '\0' '\n' < "/proc/$pid/environ"; } 2>/dev/null | grep -qx "XDG_RUNTIME_DIR=$runtime"; then
            kill "$pid" 2>/dev/null || true
        fi
    done
    rm -f "$work/bus"
}

case "${1:-}" in
    start) start "${2:-}" ;;
    env) environment ;;
    eval) run_eval "$2" ;;
    shot) shot "$2" ;;
    update) install_extension "$work/data/gnome-shell/extensions/$uuid" ;;
    relogin) stop; MYLINUX_TEST_KEEP=1 start "${2:-}" ;;
    stop) stop ;;
    *) usage; exit 1 ;;
esac
