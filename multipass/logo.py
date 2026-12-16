"""Identité MULTIPASS : trois passes (anneaux) légèrement décalées, la dernière en or champagne."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen, QPixmap

from . import tokens


def paint(p, size, background=True):
    d = tokens.DARK
    s = size
    if background:
        g = QLinearGradient(0, 0, 0, s)
        g.setColorAt(0, QColor("#16233A"))
        g.setColorAt(1, QColor(d["bg"]))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.225, s * 0.225)
        p.setPen(QPen(QColor(255, 255, 255, 28), max(1, s * 0.006)))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(s * 0.004, s * 0.004, s * 0.992, s * 0.992), s * 0.22, s * 0.22)
    w = s * 0.045
    for k, (dx, col, alpha) in enumerate(((-0.07, d["text2"], 110), (0.0, d["text2"], 190), (0.07, d["accent"], 255))):
        c = QColor(col)
        c.setAlpha(alpha)
        p.setPen(QPen(c, w, Qt.SolidLine, Qt.RoundCap))
        r = s * (0.30 - 0.0 * k)
        p.drawEllipse(QPointF(s * (0.5 + dx), s * 0.5), r * 0.78, r * 0.78)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(d["accent"]))
    p.drawEllipse(QPointF(s * 0.57, s * 0.5), s * 0.035, s * 0.035)


def pixmap(size=256, background=True):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    paint(p, size, background)
    p.end()
    return QPixmap.fromImage(img)
