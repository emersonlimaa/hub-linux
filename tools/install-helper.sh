#!/usr/bin/env bash
set -euo pipefail
umask 022

root="$(cd "$(dirname "$0")/.." && pwd)"
package="$root/src/mylinux"
target="/usr/local/libexec/mylinux"
library="$target/lib/mylinux"
policy_name="io.github.emersonlimaa.mylinux.monitor.policy"
policy="/usr/share/polkit-1/actions/$policy_name"

if [ "$(id -u)" -ne 0 ]; then
    echo "rode como administrador: sudo $0 ${1:-}" >&2
    exit 1
fi

if [ "${1:-}" = "--remove" ]; then
    rm -rf "$target" "$policy"
    echo "ajudante do Monitor removido"
    exit 0
fi

rm -rf "$target"
install -d -o root -g root -m 0755 "$target" "$library/monitor/resources/core"
install -o root -g root -m 0644 "$package/__init__.py" "$library/__init__.py"
install -o root -g root -m 0644 "$package/monitor/__init__.py" "$library/monitor/__init__.py"
install -o root -g root -m 0644 "$package/monitor/resources/__init__.py" "$package/monitor/resources/util.py" \
    "$library/monitor/resources/"
for module in "$package"/monitor/resources/core/*.py; do
    [ "$(basename "$module")" = "helper.py" ] && continue
    install -o root -g root -m 0644 "$module" "$library/monitor/resources/core/"
done
install -o root -g root -m 0755 "$package/monitor/resources/core/helper.py" "$target/monitor-helper"
install -D -o root -g root -m 0644 "$root/data/polkit/$policy_name" "$policy"

echo "ajudante do Monitor instalado em $target/monitor-helper"
