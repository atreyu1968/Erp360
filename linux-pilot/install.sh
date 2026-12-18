#!/bin/bash
set -euo pipefail
test "$(id -u)" != 0
test "${1:-}" = --pilot || { echo "Uso: bash linux-pilot/install.sh --pilot" >&2; exit 2; }
src="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
base="$HOME/.local/share/erp360-pilot"
unit="$HOME/.config/systemd/user/erp360-local.service"
test ! -e "$base" && test ! -L "$base"
test ! -e "$unit" && test ! -L "$unit"
systemctl --user show-environment >/dev/null
umask 077
mkdir -p "$(dirname "$base")" "$(dirname "$unit")"
mkdir "$base"
created_unit=0
cleanup() {
  if [ "$created_unit" = 1 ]; then rm -f -- "$unit"; systemctl --user daemon-reload || true; fi
  rm -rf -- "$base"
}
trap cleanup EXIT
mkdir "$base/app" "$base/data"
# Only tracked source files; never copy working-tree databases or secrets.
git -C "$src" archive HEAD | tar -xf - -C "$base/app"
python3 -m venv "$base/venv"
"$base/venv/bin/pip" install -r "$base/app/requirements.txt"
"$base/venv/bin/pip" check
(set -o noclobber; cat "$base/app/linux-pilot/erp360-local.service" > "$unit")
created_unit=1
systemctl --user daemon-reload
trap - EXIT
echo "Piloto instalado. No iniciado ni habilitado."
echo "Inicio manual: systemctl --user start erp360-local.service"
