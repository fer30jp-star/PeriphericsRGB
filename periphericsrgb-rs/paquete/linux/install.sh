#!/bin/bash
# Instala PeriphericsRGB para tu usuario. Quitar: ./install.sh --uninstall
# (añade --keep-rules para dejar el permiso del teclado, que pide contraseña)
set -e
cd "$(dirname "$0")"
BIN=~/.local/bin; SVC=~/.config/systemd/user; APPS=~/.local/share/applications
RULES=/etc/udev/rules.d/70-periphericsrgb.rules
if [ "$1" = --uninstall ]; then
  systemctl --user stop periphericsrgbd 2>/dev/null || true
  systemctl --user disable periphericsrgbd 2>/dev/null || true
  rm -f "$BIN/periphericsrgb" "$BIN/periphericsrgbd" "$BIN/periphericsrgb-gui" "$SVC/periphericsrgbd.service" "$APPS/periphericsrgb.desktop"
  systemctl --user daemon-reload
  [ "$2" = --keep-rules ] || [ ! -e "$RULES" ] || sudo rm -f "$RULES"
  echo "Desinstalado. Tus perfiles siguen en ~/.config/periphericsrgb"
  exit
fi
# From the package everything is next to this script; from the source, where cargo leaves it.
B=.; C=.
if [ ! -e periphericsrgb ]; then B=../../target/release; C=../../contrib; fi
if [ ! -x "$B/periphericsrgb" ] || [ ! -x "$B/periphericsrgbd" ]; then
  echo "Falta compilar: cargo build --release --features gui"
  exit 1
fi
# The program was called OmniRGB: two services must not drive the same keyboard.
if [ -e "$SVC/omnirgbd.service" ]; then
  systemctl --user stop omnirgbd 2>/dev/null || true
  systemctl --user disable omnirgbd 2>/dev/null || true
  rm -f "$BIN/omnirgb" "$BIN/omnirgbd" "$BIN/omnirgb-gui" "$SVC/omnirgbd.service" "$APPS/omnirgb.desktop"
fi
mkdir -p "$BIN" "$SVC"
systemctl --user stop periphericsrgbd 2>/dev/null || true
install -m755 "$B/periphericsrgb" "$B/periphericsrgbd" "$BIN/"
install -m644 "$C/periphericsrgbd.service" "$SVC/"
if [ -e "$B/periphericsrgb-gui" ]; then
  mkdir -p "$APPS"
  install -m755 "$B/periphericsrgb-gui" "$BIN/"
  sed "s|^Exec=.*|Exec=$BIN/periphericsrgb-gui|" "$C/periphericsrgb.desktop" > "$APPS/periphericsrgb.desktop"
fi
# A rules file that already covers these keyboards is left alone (it may cover more).
OLD_RULES=/etc/udev/rules.d/70-omnirgb.rules
covers() { grep -q 3151 "$1" && grep -q 320f "$1"; } 2>/dev/null
if ! covers "$RULES" && ! covers "$OLD_RULES"; then
  echo "Permiso para usar el teclado (pide tu contraseña):"
  sudo install -m644 70-periphericsrgb.rules "$RULES"
  sudo udevadm control --reload
  sudo udevadm trigger --subsystem-match=hidraw
  sleep 1
fi
systemctl --user daemon-reload
systemctl --user enable periphericsrgbd
systemctl --user start periphericsrgbd
echo "Listo. Ábrelo desde el menú (PeriphericsRGB) o escribe en una terminal: periphericsrgb"
