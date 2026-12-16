"""Dessins : carton, synthèse, progression."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen

from . import scoring

GREEN, AMBER, RED, BLUE = QColor(0, 190, 80), QColor(255, 160, 0), QColor(220, 30, 40), QColor(0, 120, 255)


def font(size, bold=False):
    f = QFont()
    f.setPixelSize(max(6, int(size)))
    f.setBold(bold)
    return f


def shot_mark(p, pos, r, color, label=""):
    p.setPen(QPen(color, max(1.5, r * .18)))
    p.setBrush(QColor(color.red(), color.green(), color.blue(), 60))
    p.drawEllipse(pos, r, r)
    if label:
        p.setFont(font(r * 1.1, True))
        box = QRectF(pos.x() + r * .7, pos.y() - r * 2, r * 3, r * 1.4)
        p.fillRect(QRectF(box.x(), box.y(), r * .8 * len(label), box.height()), QColor(255, 255, 255, 215))
        p.setPen(QColor("black"))
        p.drawText(box, Qt.AlignLeft | Qt.AlignVCenter, label)


def plot(shots, st, size=900, face="carton", heat=False, caliber=4.5, side=140.0, extent=False, dark=False):
    """Synthèse de tous les impacts sur une cible vierge."""
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(QColor("#17263B" if dark else "white"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    line = QColor("#94A3B8") if dark else QColor("black")
    r1 = scoring.radius(face, 1, side)
    k = size / 2 / (max([r1] + [math.hypot(*s) + 3 for s in shots]))
    c = QPointF(size / 2, size / 2)

    def pos(x, y):
        return QPointF(c.x() + x * k, c.y() - y * k)

    black = scoring.radius(face, 7, side) * k
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(8, 14, 26) if dark else QColor(35, 35, 40))
    p.drawEllipse(c, black, black)
    p.setBrush(Qt.NoBrush)
    for v in range(1, 11):
        r = scoring.radius(face, v, side) * k
        p.setPen(QPen(QColor("white") if r < black - 1 else line, 1.5))
        p.drawEllipse(c, r, r)
        if v < 9:
            step = scoring.radius(face, v, side) - scoring.radius(face, v + 1, side)
            p.setFont(font(step * k * .45))
            p.setPen(line)
            y = -(scoring.radius(face, v, side) - step / 2)
            p.drawText(QRectF(c.x() - 20, c.y() + y * k - 12, 40, 24), Qt.AlignCenter, str(v))
    if heat:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 60, 0, 28))
        for x, y in shots:
            for rr in (9, 6, 3.5):
                p.drawEllipse(pos(x, y), rr * k, rr * k)
    else:
        for x, y in shots:
            shot_mark(p, pos(x, y), caliber / 2 * k, AMBER)
    if st:
        m = pos(st["mx"], st["my"])
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(BLUE, 3, Qt.DashLine))
        p.drawEllipse(m, st["r50"] * k, st["r50"] * k)
        if st.get("conf"):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(212, 155, 53), 3, Qt.DashLine))
            p.drawEllipse(m, st["conf"] * k, st["conf"] * k)
        g = st.get("groupe") if extent else None
        if g:
            p.setPen(QPen(QColor(0, 160, 70), 3, Qt.DotLine))
            cc = g["cercle"]
            p.drawEllipse(pos(cc["cx"], cc["cy"]), cc["d"] / 2 * k, cc["d"] / 2 * k)
            if g["ellipse"]:
                el = g["ellipse"]
                p.save()
                p.translate(pos(el["cx"], el["cy"]))
                p.rotate(-el["angle"])
                p.setPen(QPen(QColor(150, 40, 190), 3))
                p.drawEllipse(QPointF(0, 0), el["d1"] / 2 * k, el["d2"] / 2 * k)
                p.restore()
        p.setPen(QPen(RED, 4))
        p.drawLine(c, m)
        p.drawLine(m + QPointF(-14, 0), m + QPointF(14, 0))
        p.drawLine(m + QPointF(0, -14), m + QPointF(0, 14))
    p.end()
    return img


def line_chart(title, labels, values, width=900, height=240):
    """Courbe de progression, aux couleurs de l'application."""
    img = QImage(width, height, QImage.Format_ARGB32)
    img.fill(QColor("#17263B"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    gold, ink, muted, line = QColor("#D49B35"), QColor("#F1F5F9"), QColor("#94A3B8"), QColor("#2C3C54")
    p.setFont(font(15, True))
    p.setPen(ink)
    p.drawText(14, 26, title)
    p.setFont(font(12))
    if values:
        lo, hi = min(values), max(values)
        pad = (hi - lo) * .15 or 1
        lo, hi = lo - pad, hi + pad
        area = QRectF(60, 44, width - 90, height - 80)

        def pt(i, v):
            x = area.center().x() if len(values) == 1 else area.left() + i * area.width() / (len(values) - 1)
            return QPointF(x, area.bottom() - (v - lo) / (hi - lo) * area.height())

        for g in range(4):
            v = lo + (hi - lo) * g / 3
            y = pt(0, v).y()
            p.setPen(line)
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(muted)
            p.drawText(8, int(y) + 4, f"{v:.1f}")
        p.setPen(QPen(gold, 2.5))
        for i in range(1, len(values)):
            p.drawLine(pt(i - 1, values[i - 1]), pt(i, values[i]))
        step = max(1, len(values) // 8)
        for i, v in enumerate(values):
            p.setPen(QPen(gold, 2.5))
            p.setBrush(QColor("#17263B"))
            p.drawEllipse(pt(i, v), 4.5, 4.5)
            if i % step == 0:
                p.setPen(muted)
                p.drawText(QRectF(pt(i, v).x() - 40, area.bottom() + 8, 80, 18), Qt.AlignCenter, labels[i])
                p.setPen(ink)
                p.drawText(QRectF(pt(i, v).x() - 30, pt(i, v).y() - 24, 60, 16), Qt.AlignCenter, f"{v:.1f}")
    p.end()
    return img
