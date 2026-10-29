#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RULE_SRC="$SCRIPT_DIR/70-omnirgb.rules"
RULE_DEST="/etc/udev/rules.d/70-omnirgb.rules"
OLD_RULE="/etc/udev/rules.d/99-omnirgb.rules"

echo "=========================================================="
echo " OmniRGB - Instalador de reglas udev para Teclados y Ratones"
echo "=========================================================="

apply_rules() {
    # Remove older 99 rule if exists
    if [ -f "$OLD_RULE" ]; then
        rm -f "$OLD_RULE"
    fi
    cp "$RULE_SRC" "$RULE_DEST"
    udevadm control --reload-rules
    udevadm trigger --subsystem-match=hidraw --action=change || true
    udevadm trigger --subsystem-match=usb --action=change || true
    udevadm trigger || true
}

if [ "$EUID" -ne 0 ]; then
    echo "Elevando privilegios con sudo para copiar reglas udev..."
    if [ -f "$OLD_RULE" ]; then
        sudo rm -f "$OLD_RULE"
    fi
    sudo cp "$RULE_SRC" "$RULE_DEST"
    sudo udevadm control --reload-rules
    sudo udevadm trigger --subsystem-match=hidraw --action=change || true
    sudo udevadm trigger --subsystem-match=usb --action=change || true
    sudo udevadm trigger || true
else
    apply_rules
fi

echo "✅ Reglas udev instaladas en $RULE_DEST"
echo "✅ Reglas recargadas y nodos hidraw activados con éxito."
echo "Ahora puedes ejecutar OmniRGB sin 'sudo'."
