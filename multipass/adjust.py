"""Réglages d'affichage : niveaux, rendus et histogramme.

Ils ne touchent ni la photo enregistrée ni la détection."""
import math

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from .i18n import tr

RENDERS = ("Couleurs", "Gris", "Négatif", "Fausses couleurs")
DEFAULT = (0, 128, 255)             # noir, neutre, blanc


def lut(black, neutral, white):
    """Table 0..255 : noir -> 0, neutre -> 128, blanc -> 255."""
    x = np.clip((np.arange(256) - black) / max(white - black, 1), 0, 1)
    mid = min(max((neutral - black) / max(white - black, 1), .02), .98)
    return np.round(x ** (math.log(.5) / math.log(mid)) * 255).astype(np.uint8)


def auto_levels(rgb):
    """Noir et blanc aux extrémités utiles de l'histogramme (0,5 % écrêtés)."""
    lo, hi = np.percentile(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), (.5, 99.5))
    lo, hi = int(lo), int(max(hi, lo + 10))
    return lo, (lo + hi) // 2, hi


def apply(rgb, levels=DEFAULT, render=RENDERS[0]):
    out = cv2.LUT(rgb, lut(*levels))
    if render == "Couleurs":
        return out
    gray = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY)
    if render == "Fausses couleurs":
        return cv2.cvtColor(cv2.applyColorMap(gray, cv2.COLORMAP_TURBO), cv2.COLOR_BGR2RGB)
    if render == "Négatif":
        gray = 255 - gray
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)


class Histogram(QWidget):
    """Histogramme avec trois curseurs à glisser : noir, neutre, blanc."""
    changed = Signal()
    PAD = 9

    def __init__(self):
        super().__init__()
        self.levels, self.counts, self.drag = list(DEFAULT), None, None
        self.setMinimumHeight(96)
        self.setMaximumHeight(96)

    def set_image(self, rgb):
        if rgb is None:
            self.counts = None
        else:
            gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            h = cv2.calcHist([gray], [0], None, [256], [0, 256]).ravel()
            self.counts = np.sqrt(h / max(h.max(), 1))      # racine : les petits pics restent visibles
        self.update()

    def set_levels(self, black, neutral, white):
        black = int(min(max(black, 0), 253))
        white = int(min(max(white, black + 2), 255))
        neutral = int(min(max(neutral, black + 1), white - 1))
        self.levels = [black, neutral, white]
        self.update()
        self.changed.emit()

    def x_of(self, value):
        return self.PAD + value / 255 * (self.width() - 2 * self.PAD)

    def value_at(self, x):
        return round((x - self.PAD) / max(self.width() - 2 * self.PAD, 1) * 255)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h = self.height() - 26
        p.fillRect(QRectF(self.PAD, 0, self.width() - 2 * self.PAD, h), QColor(40, 40, 40))
        if self.counts is not None:
            path = QPainterPath(QPointF(self.x_of(0), h))
            for i, c in enumerate(self.counts):
                path.lineTo(self.x_of(i), h - c * (h - 3))
            path.lineTo(self.x_of(255), h)
            p.fillPath(path, QColor(175, 175, 175))
        for value, fill in zip(self.levels, (QColor(0, 0, 0), QColor(128, 128, 128), QColor(255, 255, 255))):
            x = self.x_of(value)
            p.setPen(QPen(QColor(255, 150, 0), 1))
            p.drawLine(QPointF(x, 0), QPointF(x, h))
            p.setBrush(fill)
            p.setPen(QPen(QColor(110, 110, 110), 1))
            p.drawPolygon(QPolygonF([QPointF(x, h + 1), QPointF(x - 7, h + 12), QPointF(x + 7, h + 12)]))
        p.setPen(self.palette().text().color())
        p.drawText(QRectF(0, h + 12, self.width(), 14), Qt.AlignCenter,
                   tr("Noir {b} · Neutre {n} · Blanc {w}", **dict(zip("bnw", self.levels))))

    def mousePressEvent(self, ev):
        x = ev.position().x()
        self.drag = min(range(3), key=lambda i: abs(self.x_of(self.levels[i]) - x))
        self.mouseMoveEvent(ev)

    def mouseMoveEvent(self, ev):
        if self.drag is None:
            return
        v = self.value_at(ev.position().x())
        black, neutral, white = self.levels
        if self.drag == 1:
            neutral = v
        else:                                   # noir ou blanc : le neutre garde sa place relative
            share = (neutral - black) / max(white - black, 1)
            if self.drag == 0:
                black = min(v, white - 2)
            else:
                white = max(v, black + 2)
            neutral = round(black + share * (white - black))
        self.set_levels(black, neutral, white)

    def mouseReleaseEvent(self, _):
        self.drag = None
