"""
OmniRGB - Live Keyboard Preview

Custom-painted keyboard that shows the composed frame in real time (base effect
+ independent group effects) and lets the user click keys to add/remove them
from the active group. Painting with QPainter keeps 30 FPS cheap (no per-key
stylesheet updates).
"""

from typing import Dict, List, Optional, Set, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from omnirgb.core.enums import RGBColor
from omnirgb.core.layout import FULL_104_LAYOUT, KeyDef


class KeyboardPreview(QWidget):
    key_clicked = Signal(str)

    GAP = 0.08          # gap between keys, in key units

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout: List[List[KeyDef]] = FULL_104_LAYOUT
        self._units: List[Tuple[KeyDef, float, int]] = []   # (key, x_units, row)
        self._total_w = 1.0
        self._frame: Dict[str, RGBColor] = {}
        self._active_keys: Set[str] = set()
        self._active_color = QColor("#ffffff")
        self._other_group_keys: Dict[str, Tuple[str, QColor]] = {}
        self._active_name = ""
        self._hover: Optional[str] = None
        self.setMouseTracking(True)
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.set_layout(FULL_104_LAYOUT)

    # ------------------------------------------------------------------
    def set_layout(self, layout: List[List[KeyDef]]):
        self._layout = layout
        self._units = []
        max_w = 0.0
        for r, row in enumerate(layout):
            x = 0.0
            for kd in row:
                if not kd.is_spacer:
                    self._units.append((kd, x, r))
                x += kd.width
            max_w = max(max_w, x)
        self._total_w = max(max_w, 1.0)
        self.update()

    def set_frame(self, frame: Dict[str, RGBColor]):
        self._frame = frame
        self.update()

    def set_membership(self, device, active_group_id: Optional[str]):
        """Outline keys of the active group (white) and of other groups (their color)."""
        self._active_keys = set()
        self._other_group_keys = {}
        self._active_name = ""
        if device is None:
            self.update()
            return
        for grp in device.custom_groups():
            qc = QColor(grp.color.r, grp.color.g, grp.color.b)
            if grp.id == active_group_id:
                self._active_keys = set(grp.keys)
                self._active_name = grp.name
            else:
                for k in grp.keys:
                    self._other_group_keys[k] = (grp.name, qc)
        self.update()

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(760, 200)

    # ------------------------------------------------------------------
    def _geometry(self) -> Tuple[float, float, float]:
        rows = max(1, len(self._layout))
        margin = 6.0
        unit = min((self.width() - 2 * margin) / self._total_w,
                   (self.height() - 2 * margin) / rows)
        ox = (self.width() - unit * self._total_w) / 2.0
        oy = (self.height() - unit * rows) / 2.0
        return unit, ox, oy

    def _key_rect(self, kd: KeyDef, x: float, r: int, unit: float, ox: float, oy: float) -> QRectF:
        g = self.GAP * unit
        return QRectF(ox + x * unit + g / 2, oy + r * unit + g / 2,
                      kd.width * unit - g, unit - g)

    def _key_at(self, pos: QPointF) -> Optional[KeyDef]:
        unit, ox, oy = self._geometry()
        for kd, x, r in self._units:
            if self._key_rect(kd, x, r, unit, ox, oy).contains(pos):
                return kd
        return None

    # ------------------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#0b0e14"))
        unit, ox, oy = self._geometry()
        radius = max(2.0, unit * 0.14)
        font = QFont()
        font.setPixelSize(max(7, int(unit * 0.28)))
        font.setBold(True)
        p.setFont(font)

        for kd, x, r in self._units:
            rect = self._key_rect(kd, x, r, unit, ox, oy)
            c = self._frame.get(kd.id)
            fill = QColor(c.r, c.g, c.b) if c else QColor("#161b22")
            p.setBrush(fill)

            if kd.id in self._active_keys:
                pen = QPen(QColor("#ffffff"), max(2.0, unit * 0.09))
            elif kd.id in self._other_group_keys:
                pen = QPen(self._other_group_keys[kd.id][1].lighter(140), max(1.5, unit * 0.06))
                pen.setStyle(Qt.DashLine)
            elif kd.id == self._hover:
                pen = QPen(QColor("#58a6ff"), 1.5)
            else:
                pen = QPen(QColor("#30363d"), 1.0)
            p.setPen(pen)
            p.drawRoundedRect(rect, radius, radius)

            lum = 0.299 * fill.red() + 0.587 * fill.green() + 0.114 * fill.blue()
            p.setPen(QColor("#000000") if lum > 140 else QColor("#e6edf3"))
            p.drawText(rect, Qt.AlignCenter, kd.label)
        p.end()

    def mouseMoveEvent(self, event):
        kd = self._key_at(event.position())
        new_hover = kd.id if kd else None
        if new_hover != self._hover:
            self._hover = new_hover
            if kd:
                if kd.id in self._active_keys:
                    where = f"Grupo activo: {self._active_name} (clic para quitar)"
                elif kd.id in self._other_group_keys:
                    where = f"Grupo: {self._other_group_keys[kd.id][0]} (clic para moverla al grupo activo)"
                else:
                    where = "Efecto base (clic para añadir al grupo activo)"
                QToolTip.showText(event.globalPosition().toPoint(), f"{kd.label}\n{where}", self)
            self.update()

    def leaveEvent(self, event):
        self._hover = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        kd = self._key_at(event.position())
        if kd:
            self.key_clicked.emit(kd.id)
