#!/bin/bash
# Instala OmniRGB para tu usuario. Quitar: ./install.sh --uninstall
set -e
cd "$(dirname "$0")"
BIN=~/.local/bin; SVC=~/.config/systemd/user
RULES=/etc/udev/rules.d/70-omnirgb.rules
if [ "$1" = --uninstall ]; then
  systemctl --user disable --now omnirgbd 2>/dev/null || true
  rm -f "$BIN/omnirgb" "$BIN/omnirgbd" "$SVC/omnirgbd.service"
  sudo rm -f "$RULES"
  echo "Desinstalado. Tus perfiles siguen en ~/.config/omnirgb"
  exit
fi
mkdir -p "$BIN" "$SVC"
systemctl --user stop omnirgbd 2>/dev/null || true
install -m755 omnirgb omnirgbd "$BIN/"
install -m644 omnirgbd.service "$SVC/"
echo "Permiso para usar el teclado (pide tu contraseña):"
sudo install -m644 70-omnirgb.rules "$RULES"
sudo udevadm control --reload
sudo udevadm trigger --subsystem-match=hidraw
sleep 1
systemctl --user daemon-reload
systemctl --user enable --now omnirgbd
echo "Listo. Abre una terminal y escribe: omnirgb   (si no aparece: ~/.local/bin/omnirgb)"
