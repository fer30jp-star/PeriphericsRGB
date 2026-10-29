#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RULE_SRC="$SCRIPT_DIR/99-omnirgb.rules"
RULE_DEST="/etc/udev/rules.d/99-omnirgb.rules"

echo "=========================================================="
echo " OmniRGB - Instalador de reglas udev para Teclados y Ratones"
echo "=========================================================="

if [ "$EUID" -ne 0 ]; then
    echo "Elevando privilegios con sudo para copiar reglas udev..."
    sudo cp "$RULE_SRC" "$RULE_DEST"
    sudo udevadm control --reload-rules
    sudo udevadm trigger
else
    cp "$RULE_SRC" "$RULE_DEST"
    udevadm control --reload-rules
    udevadm trigger
fi

echo "✅ Reglas udev instaladas en $RULE_DEST"
echo "✅ Reglas recargadas con éxito."
echo "Ahora puedes ejecutar OmniRGB como usuario normal sin 'sudo'."
