#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
apps="$data/applications"
icons="$data/icons/hicolor"
desktop_id="io.github.emersonlimaa.MyLinux"

systemctl --user stop mylinux.service >/dev/null 2>&1 || true
pipx uninstall mylinux >/dev/null 2>&1 || true
rm -rf "$root/build"
pipx install --system-site-packages "$root"
bin="$(command -v mylinux || echo "$HOME/.local/bin/mylinux")"

python3 - "$root/data/icons/mylinux.png" "$icons" <<'PY'
import sys
from pathlib import Path
from PIL import Image

source, icons = Image.open(sys.argv[1]), Path(sys.argv[2])
for size in (16, 24, 32, 48, 64, 128, 256, 512):
    target = icons / f"{size}x{size}" / "apps" / "mylinux.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    source.resize((size, size), Image.Resampling.LANCZOS).save(target)
PY
gtk-update-icon-cache -q -t "$icons" || true

mkdir -p "$apps"
for entry in "$desktop_id" "$desktop_id.Phone"; do
    sed "s|^Exec=mylinux |Exec=$bin |" "$root/data/$entry.desktop" > "$apps/$entry.desktop"
done
update-desktop-database -q "$apps" || true

"$bin" shell install

if [ -d "$data/mylinux/matter-bridge" ]; then
    "$bin" alexa prepare || echo "aviso: a ponte da Alexa não ficou pronta (mylinux alexa prepare)"
fi

"$bin" service sync

echo "MyLinux instalado: $bin"
echo "Na primeira instalação, saia e entre na sessão para a extensão do GNOME Shell ligar."
echo "Opcional, para o Monitor remover programas e limpar o sistema (rode de novo após atualizar):"
echo "  sudo $root/tools/install-helper.sh"
