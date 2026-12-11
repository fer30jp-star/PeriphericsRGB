"""
OmniRGB - Per-key LED calibration wizard

Lights one LED index at a time on the real keyboard; the user clicks the key
that lit up on the on-screen layout. The result is saved per device + layout
module (~/.config/omnirgb/ledmaps/<vid>_<pid>_<layout>.json) and overrides the
built-in LED map, so special keyboards can be fully configured without code.
"""

from typing import Dict

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSpinBox, QVBoxLayout
)

from omnirgb.core.device import save_calibrated_led_map
from omnirgb.core.enums import RGBColor
from omnirgb.gui.widgets.keyboard_preview import KeyboardPreview

WHITE = RGBColor(255, 255, 255)
MAPPED = RGBColor(0, 90, 40)
UNMAPPED = RGBColor(70, 20, 20)
CURRENT = RGBColor(255, 255, 255)


class LedCalibrationDialog(QDialog):
    def __init__(self, device, engine, parent=None):
        super().__init__(parent)
        self.device = device
        self.engine = engine
        self.layout_def = device.layout()
        self.layout_keys = set(self.layout_def.key_ids())
        full_map = device.led_index_map()
        self.mapping: Dict[str, int] = {k: v for k, v in full_map.items() if k in self.layout_keys}
        self.idx = 0
        self.max_led = max(1, device.led_slots()) - 1

        self.setWindowTitle(f"Calibrar LEDs — {device.display_name}")
        self.resize(820, 420)
        lay = QVBoxLayout(self)

        intro = QLabel(
            f"<b>Layout:</b> {self.layout_def.name}<br>"
            "Se enciende <b>un LED en blanco</b> en tu teclado. Haz clic en la tecla que se iluminó. "
            "Si no se enciende ninguna tecla, pulsa <i>Ninguna / Siguiente</i>.<br>"
            "<span style='color:#8b949e'>Verde = tecla ya mapeada · Rojo = sin LED asignado · "
            "Blanco = tecla que hoy corresponde a este LED.</span>"
        )
        intro.setWordWrap(True)
        lay.addWidget(intro)

        self.lbl_led = QLabel()
        self.lbl_led.setStyleSheet("font-size: 15px; font-weight: bold; color: #58a6ff;")
        lay.addWidget(self.lbl_led)

        self.preview = KeyboardPreview()
        self.preview.set_layout(self.layout_def.rows)
        self.preview.key_clicked.connect(self._on_key_clicked)
        lay.addWidget(self.preview, stretch=1)

        row = QHBoxLayout()
        btn_prev = QPushButton("◀ Anterior")
        btn_prev.clicked.connect(lambda: self._go(self.idx - 1))
        row.addWidget(btn_prev)
        btn_next = QPushButton("Ninguna / Siguiente ▶")
        btn_next.clicked.connect(self._on_none)
        row.addWidget(btn_next)
        row.addWidget(QLabel("Ir al LED:"))
        self.spin = QSpinBox()
        self.spin.setRange(0, self.max_led)
        self.spin.editingFinished.connect(lambda: self._go(self.spin.value()))
        row.addWidget(self.spin)
        row.addStretch()
        btn_save = QPushButton("💾 Guardar y cerrar")
        btn_save.clicked.connect(self._on_save)
        row.addWidget(btn_save)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        row.addWidget(btn_cancel)
        lay.addLayout(row)

        self.engine.paused = True       # no other hardware writes while calibrating
        self._keepalive = QTimer(self)
        self._keepalive.setInterval(150)
        self._keepalive.timeout.connect(self._light_current)
        if device.needs_keepalive():
            self._keepalive.start()
        self._go(0)

    # ------------------------------------------------------------------
    def _refresh(self):
        frame = {}
        for k in self.layout_keys:
            frame[k] = MAPPED if k in self.mapping else UNMAPPED
        for k, v in self.mapping.items():
            if v == self.idx:
                frame[k] = CURRENT
        self.preview.set_frame(frame)
        owner = next((k for k, v in self.mapping.items() if v == self.idx), None)
        mapped = len(self.mapping)
        self.lbl_led.setText(
            f"LED #{self.idx}  —  hoy asignado a: {owner or 'ninguna tecla'}   "
            f"({mapped}/{len(self.layout_keys)} teclas mapeadas)"
        )

    def _go(self, idx: int):
        self.idx = max(0, min(self.max_led, idx))
        self.spin.blockSignals(True)
        self.spin.setValue(self.idx)
        self.spin.blockSignals(False)
        if not self._light_current():
            QMessageBox.warning(self, "Calibración", "No se pudo escribir en el teclado (¿permisos udev?).")
        self._refresh()

    def _light_current(self) -> bool:
        return self.device.send_led_colors({self.idx: WHITE})

    def _on_key_clicked(self, key_id: str):
        # One LED per key and one key per LED
        self.mapping = {k: v for k, v in self.mapping.items() if v != self.idx and k != key_id}
        self.mapping[key_id] = self.idx
        self._go(self.idx + 1)

    def _on_none(self):
        self._go(self.idx + 1)

    def _on_save(self):
        path = save_calibrated_led_map(
            self.device.vendor_id, self.device.product_id, self.mapping, self.device.layout_id
        )
        QMessageBox.information(self, "Calibración guardada", f"✅ {len(self.mapping)} teclas guardadas en:\n{path}")
        self.accept()

    def done(self, result):
        self._keepalive.stop()
        self.device.end_direct()
        self.engine.paused = False
        self.engine.push_hardware(immediate=True)
        super().done(result)
