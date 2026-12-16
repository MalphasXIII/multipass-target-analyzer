"""Pages graphiques du compte rendu : bandeau, tuiles, schémas, barres. Tout est dessiné à 1600 px de large."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF

from . import draw, scoring
from .i18n import tr

W = 1600
NAVY, INK, MUTED = QColor("#14213d"), QColor("#1f2937"), QColor("#6b7280")
PAGE, LINE, WHITE = QColor("#f3f4f6"), QColor("#e5e7eb"), QColor("#ffffff")
ACCENT, RED, GREEN, PURPLE, BLUE = QColor("#f59e0b"), QColor("#dc2626"), QColor("#16a34a"), QColor("#9333ea"), QColor("#2563eb")
STOPS = [(0, "#dc2626"), (5, "#f97316"), (7, "#eab308"), (8.5, "#84cc16"), (10.9, "#16a34a")]


def score_color(v):
    v = min(max(v, 0), 10.9)
    for (a, ca), (b, cb) in zip(STOPS, STOPS[1:]):
        if v <= b:
            t, ca, cb = (v - a) / (b - a), QColor(ca), QColor(cb)
            return QColor(*(round(x + (y - x) * t) for x, y in ((ca.red(), cb.red()), (ca.green(), cb.green()), (ca.blue(), cb.blue()))))
    return QColor(STOPS[-1][1])


def drift_color(mm):
    return score_color(10.9 * (1 - min(mm / 30, 1)))


def sheet(h, title=None):
    img = QImage(W, h, QImage.Format_ARGB32)
    img.fill(PAGE)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    top = 0
    if title:
        p.setPen(Qt.NoPen)
        p.setBrush(ACCENT)
        p.drawRoundedRect(QRectF(0, 18, 14, 54), 7, 7)
        text(p, QRectF(36, 6, W - 40, 80), title, 46, True, NAVY)
        top = 100
    return img, p, top


def text(p, rect, s, size, bold=False, color=INK, align=Qt.AlignLeft | Qt.AlignVCenter):
    p.setFont(draw.font(size, bold))
    p.setPen(color)
    p.drawText(QRectF(rect), align, str(s))


def panel(p, rect, fill=WHITE, radius=26):
    p.setPen(QPen(LINE, 2))
    p.setBrush(fill)
    p.drawRoundedRect(QRectF(rect), radius, radius)


def arrow_icon(p, c, r, x, y, color=ACCENT):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(245, 158, 11, 40))
    p.drawEllipse(c, r, r)
    if math.hypot(x, y) < .05:
        p.setBrush(color)
        p.drawEllipse(c, r * .2, r * .2)
        return
    p.save()
    p.translate(c)
    p.rotate(math.degrees(math.atan2(x, y)))
    p.setPen(QPen(color, r * .2, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(0, r * .55), QPointF(0, -r * .35))
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(0, -r * .75), QPointF(-r * .4, -r * .2), QPointF(r * .4, -r * .2)]))
    p.restore()


def compass(p, c, R, x, y, scale=None):
    """Rose de dérive : la flèche part du centre de la cible vers le point moyen (12 h en haut)."""
    drift = math.hypot(x, y)
    scale = scale or max(10, math.ceil(drift * 1.3 / 5) * 5)
    p.setBrush(QColor("#f9fafb"))
    p.setPen(QPen(LINE, 3))
    p.drawEllipse(c, R, R)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#d1d5db"), 2, Qt.DashLine))
    p.drawEllipse(c, R / 2, R / 2)
    p.setPen(QPen(QColor("#d1d5db"), 2))
    p.drawLine(c - QPointF(R, 0), c + QPointF(R, 0))
    p.drawLine(c - QPointF(0, R), c + QPointF(0, R))
    for label, dx, dy in (("12", 0, -1), ("3", 1, 0), ("6", 0, 1), ("9", -1, 0)):
        q = c + QPointF(dx, dy) * (R + 22)
        text(p, QRectF(q.x() - 20, q.y() - 14, 40, 28), label, 22, True, MUTED, Qt.AlignCenter)
    text(p, QRectF(c.x() + 6, c.y() + 4, R, 24), f"{scale / 2:g}", 18, False, MUTED)
    text(p, QRectF(c.x() + R / 2 + 6, c.y() + 4, R, 24), f"{scale:g} mm", 18, False, MUTED)
    if drift > .05:
        tip = c + QPointF(x, -y) / scale * R
        v = tip - c
        n = math.hypot(v.x(), v.y())
        u = QPointF(v.x() / n, v.y() / n)
        base = tip - u * 26
        side = QPointF(-u.y(), u.x()) * 12
        p.setPen(QPen(RED, 7, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c, base)
        p.setPen(Qt.NoPen)
        p.setBrush(RED)
        p.drawPolygon(QPolygonF([tip, base + side, base - side]))
    p.setPen(Qt.NoPen)
    p.setBrush(NAVY)
    p.drawEllipse(c, 9, 9)


def ellipse_diagram(p, c, size, g):
    """Cercle et ellipse englobants à l'échelle, axes D1 et D2 et angle depuis l'horizontale."""
    cer, el = g["cercle"], g["ellipse"]
    k = size / 2 * .74 / max(cer["d"] / 2, el["d1"] / 2 if el else 0)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#d1d5db"), 2, Qt.DashLine))
    p.drawLine(c - QPointF(size / 2, 0), c + QPointF(size / 2, 0))
    p.setPen(QPen(GREEN, 4, Qt.DotLine))
    p.drawEllipse(c, cer["d"] / 2 * k, cer["d"] / 2 * k)
    if not el:
        return
    r = el["d1"] / 2 * k
    p.save()
    p.translate(c)
    p.rotate(-el["angle"])
    p.setPen(QPen(PURPLE, 5))
    p.drawEllipse(QPointF(0, 0), r, el["d2"] / 2 * k)
    p.setPen(QPen(PURPLE, 2, Qt.DashLine))
    p.drawLine(QPointF(-r, 0), QPointF(r, 0))
    p.drawLine(QPointF(0, -el["d2"] / 2 * k), QPointF(0, el["d2"] / 2 * k))
    p.setPen(QPen(QColor("#6b21a8"), 2))
    text(p, QRectF(r + 6, -16, 60, 30), "D1", 22, True, PURPLE)
    text(p, QRectF(8, -el["d2"] / 2 * k - 34, 60, 30), "D2", 22, True, PURPLE)
    p.restore()
    ra = size * .17
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(PURPLE, 3))
    p.drawArc(QRectF(c.x() - ra, c.y() - ra, 2 * ra, 2 * ra), 0, int(el["angle"] * 16))
    mid = math.radians(el["angle"] / 2)
    text(p, QRectF(c.x() + math.cos(mid) * ra * 1.0 + 4, c.y() - math.sin(mid) * ra * 1.0 - 34, 90, 28), f"{el['angle']:.0f}°", 22, True, PURPLE)


def kv(p, x, y, w, rows, size=27, rowh=48):
    for i, (label, value) in enumerate(rows):
        top = y + i * rowh
        if i:
            p.setPen(QPen(LINE, 2))
            p.drawLine(QPointF(x, top), QPointF(x + w, top))
        text(p, QRectF(x, top, w * .62, rowh), label, size - 3, False, MUTED)
        text(p, QRectF(x + w * .45, top, w * .55, rowh), value, size, True, INK, Qt.AlignRight | Qt.AlignVCenter)


def banner(title, lines, stats):
    img, p, _ = sheet(310)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, W, 310), 34, 34)
    p.setClipPath(path)
    grad = QLinearGradient(0, 0, W, 310)
    grad.setColorAt(0, NAVY)
    grad.setColorAt(1, QColor("#274472"))
    p.fillRect(QRectF(0, 0, W, 310), QBrush(grad))
    for r in (250, 205, 160, 115):
        p.setPen(QPen(QColor(255, 255, 255, 38), 3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(1420, 160), r, r)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 28))
    p.drawEllipse(QPointF(1420, 160), 70, 70)
    p.setBrush(ACCENT)
    p.drawEllipse(QPointF(1420, 160), 14, 14)
    text(p, QRectF(60, 28, 1200, 84), title, 56, True, WHITE)
    for i, line in enumerate(lines):
        text(p, QRectF(60, 112 + 36 * i, 1200, 36), line, 27, False, QColor("#cbd5e1"))
    for i, (label, value) in enumerate(stats):
        text(p, QRectF(60 + i * 400, 192, 390, 70), value, 60, True, ACCENT)
        text(p, QRectF(60 + i * 400, 258, 390, 34), label, 24, False, QColor("#94a3b8"))
    p.end()
    return img


def results(title, rows):
    """rows : [(titre de rangée, moyenne pour la couleur, [(libellé, valeur, sous-texte)])]"""
    img, p, top = sheet(100 + 270 * len(rows), title)
    tw = (W - 3 * 24) / 4
    for r, (name, moy, items) in enumerate(rows):
        y = top + r * 270
        text(p, QRectF(8, y, 900, 44), name, 30, True, NAVY)
        for i, (label, value, sub) in enumerate(items):
            x = i * (tw + 24)
            panel(p, QRectF(x, y + 54, tw, 196))
            p.setPen(Qt.NoPen)
            p.setBrush(score_color(moy))
            p.drawRoundedRect(QRectF(x, y + 54, 12, 196), 6, 6)
            text(p, QRectF(x + 40, y + 66, tw - 60, 36), label, 26, False, MUTED)
            text(p, QRectF(x + 40, y + 102, tw - 60, 90), value, 70, True, INK)
            text(p, QRectF(x + 40, y + 196, tw - 60, 36), sub, 24, False, MUTED)
    p.end()
    return img


def bar_panel(p, rect, title, labels, values, fmt, color_of, vmax):
    panel(p, rect)
    text(p, QRectF(rect.x() + 34, rect.y() + 14, rect.width() - 60, 56), title, 28, True, NAVY)
    area = QRectF(rect.x() + 36, rect.y() + 110, rect.width() - 72, rect.height() - 110 - 96)
    p.setPen(QPen(LINE, 3))
    p.drawLine(area.bottomLeft(), area.bottomRight())
    n = max(len(values), 1)
    slot = area.width() / n
    bw = min(96, slot * .62)
    for i, (lab, v) in enumerate(zip(labels, values)):
        h = max(4, v / vmax * area.height())
        x = area.x() + slot * i + (slot - bw) / 2
        p.setPen(Qt.NoPen)
        p.setBrush(color_of(v))
        p.drawRoundedRect(QRectF(x, area.bottom() - h, bw, h), 10, 10)
        text(p, QRectF(x - 20, area.bottom() - h - 40, bw + 40, 36), fmt(v), 26, True, INK, Qt.AlignCenter)
        text(p, QRectF(x - 30, area.bottom() + 8, bw + 60, 84), lab, 23, False, MUTED, Qt.AlignHCenter | Qt.AlignTop)


def series(title, labels, means, drifts, t_mean, t_drift):
    img, p, top = sheet(100 + 470, title)
    half = (W - 24) / 2
    bar_panel(p, QRectF(0, top, half, 450), t_mean, labels, means, lambda v: f"{v:.2f}", score_color, 10.9)
    bar_panel(p, QRectF(half + 24, top, half, 450), t_drift, labels, drifts, lambda v: f"{v:.1f}", drift_color, max(max(drifts) * 1.25, 10))
    p.end()
    return img


def histogram(title, counts):
    img, p, top = sheet(100 + 420, title)
    labels = [str(v) for v in range(11)]
    panel(p, QRectF(0, top, W, 400))
    area = QRectF(60, top + 70, W - 120, 240)
    peak = max(max(counts), 1)
    slot = area.width() / 11
    p.setPen(QPen(LINE, 3))
    p.drawLine(area.bottomLeft(), area.bottomRight())
    for v, n in enumerate(counts):
        h = max(3, n / peak * area.height())
        x = area.x() + slot * v + slot * .17
        p.setPen(Qt.NoPen)
        p.setBrush(score_color(v + .5) if n else QColor("#e5e7eb"))
        p.drawRoundedRect(QRectF(x, area.bottom() - h, slot * .66, h), 10, 10)
        if n:
            text(p, QRectF(x - 10, area.bottom() - h - 40, slot * .66 + 20, 36), n, 28, True, INK, Qt.AlignCenter)
        text(p, QRectF(x - 10, area.bottom() + 10, slot * .66 + 20, 40), labels[v], 30, True, MUTED, Qt.AlignCenter)
    p.end()
    return img


def callout(lines, kind="info"):
    bg, fg = {"info": ("#e0f2fe", "#075985"), "warn": ("#fef3c7", "#92400e"), "bad": ("#fee2e2", "#991b1b"),
              "ok": ("#dcfce7", "#166534")}[kind]
    body = "<br>".join(lines)
    return (f"<table width='100%' cellpadding='9' cellspacing='0'><tr><td bgcolor='{bg}' style='color:{fg}; font-size:11pt'>"
            f"{body}</td></tr></table><p style='margin:0; font-size:4pt'>&nbsp;</p>")


def card_page(photo, se, s, n, clock_text, extra_title=None):
    """Une page par carton : photo annotée, tuiles, rose de dérive, schéma du groupement, barres par plomb."""
    pts = se["points"]
    rows = (len(pts) + 1) // 2
    h = 40 + 720 + 40 + 56 + rows * 64 + 36
    img, p, _ = sheet(h)
    panel(p, QRectF(0, 0, W, h), radius=34)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(40, 40, 720, 720), 26, 26)
    p.save()
    p.setClipPath(clip)
    p.drawImage(QRectF(40, 40, 720, 720), photo)
    p.restore()
    x0 = 800
    text(p, QRectF(x0, 36, 520, 76), f"{tr('Carton')} {n}", 56, True, NAVY)
    text(p, QRectF(x0 + 400, 40, 360, 70), clock_text, 36, False, MUTED, Qt.AlignRight | Qt.AlignVCenter)
    tiles = ((tr("Carton"), str(se["carton"]["total"]), se["carton"]["moy"]), ("ISSF", str(se["issf"]["total"]), se["issf"]["moy"]),
             (tr("Moyenne"), f"{se['carton']['moy']:.2f}", se["carton"]["moy"]))
    tw = (760 - 40) / 3
    for i, (label, value, moy) in enumerate(tiles):
        x = x0 + i * (tw + 20)
        panel(p, QRectF(x, 124, tw, 130), QColor("#f9fafb"), 20)
        p.setPen(Qt.NoPen)
        p.setBrush(score_color(moy))
        p.drawRoundedRect(QRectF(x, 124, 10, 130), 5, 5)
        text(p, QRectF(x + 28, 132, tw - 40, 34), label, 24, False, MUTED)
        text(p, QRectF(x + 28, 164, tw - 40, 80), value, 58, True, INK)
    # rose de dérive
    panel(p, QRectF(x0, 276, 330, 300), QColor("#f9fafb"), 22)
    text(p, QRectF(x0 + 24, 284, 280, 36), tr("Dérive"), 26, True, NAVY)
    compass(p, QPointF(x0 + 165, 412), 82, se["mx"], se["my"])
    text(p, QRectF(x0 + 10, 538, 310, 34), tr("{drift:.1f} mm à {clock}", drift=se["derive"], clock=se["cadran"]), 24, True, INK, Qt.AlignCenter)
    # groupement
    gx, g = x0 + 350, se["groupe"]
    panel(p, QRectF(gx, 276, 410, 300), QColor("#f9fafb"), 22)
    text(p, QRectF(gx + 24, 284, 360, 36), tr("Groupement"), 26, True, NAVY)
    if g:
        ellipse_diagram(p, QPointF(gx + 205, 410), 190, g)
        cer, el = g["cercle"], g["ellipse"]
        text(p, QRectF(gx + 14, 508, 384, 30), f"Ø {cer['d']:.1f} mm · {cer['aire']:.0f} mm²", 22, True, GREEN, Qt.AlignCenter)
        if el:
            text(p, QRectF(gx + 6, 538, 398, 30), f"{el['d1']:.1f} × {el['d2']:.1f} mm · {el['angle']:.0f}° · {el['aire']:.0f} mm²", 22, True, PURPLE, Qt.AlignCenter)
    panel(p, QRectF(x0, 596, 760, 164), QColor("#f9fafb"), 22)
    kv(p, x0 + 28, 604, 330, [(tr("Point moyen X"), f"{se['mx']:+.1f} mm"), (tr("Point moyen Y"), f"{se['my']:+.1f} mm"),
                              ("R50", f"{se['r50']:.1f} mm")], 26, 48)
    kv(p, x0 + 402, 604, 330, [(tr("Rayon moyen"), f"{se['mrad']:.1f} mm"), (tr("Écart extrême"), f"{se['extreme']:.1f} mm"),
                               ("σ X / σ Y", f"{se['sx']:.1f} / {se['sy']:.1f}")], 26, 48)
    # un plomb par barre
    y0 = 40 + 720 + 40
    text(p, QRectF(40, y0 - 4, 700, 44), tr("Plombs"), 30, True, NAVY)
    text(p, QRectF(700, y0 - 4, 860, 44), f"{tr('Direction')} · {tr('Distance au centre')}", 23, False, MUTED, Qt.AlignRight | Qt.AlignVCenter)
    for k, (x, y) in enumerate(pts):
        col, row = k % 2, k // 2
        cx, cy = 40 + col * 780, y0 + 56 + row * 64
        a = scoring.score(x, y, "carton", s["calibre"], s["distance"], s["cote"])[1]
        b = scoring.score(x, y, "issf", s["calibre"], s["distance"], s["cote"])[1]
        color = score_color(a)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(cx + 24, cy + 26), 24, 24)
        text(p, QRectF(cx, cy + 2, 48, 48), k + 1, 25, True, WHITE, Qt.AlignCenter)
        p.setBrush(QColor("#eef0f3"))
        p.drawRoundedRect(QRectF(cx + 62, cy + 14, 180, 24), 12, 12)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(cx + 62, cy + 14, max(24, 180 * a / 10.9), 24), 12, 12)
        text(p, QRectF(cx + 252, cy, 76, 52), f"{a:.1f}", 30, True, INK)
        text(p, QRectF(cx + 334, cy, 110, 52), f"ISSF {b:.1f}", 21, False, MUTED)
        arrow_icon(p, QPointF(cx + 474, cy + 26), 22, x, y)
        text(p, QRectF(cx + 502, cy, 128, 52), scoring.clock(x, y), 22, False, INK)
        text(p, QRectF(cx + 625, cy, 115, 52), f"{math.hypot(x, y):.1f} mm", 25, True, INK, Qt.AlignRight | Qt.AlignVCenter)
    p.end()
    return img


def cumul_page(title, plot, st):
    h = 100 + 880
    img, p, top = sheet(h, title)
    p.drawImage(QRectF(0, top + 10, 840, 840), plot)
    x0, w = 880, W - 880
    panel(p, QRectF(x0, top + 10, w, 330))
    text(p, QRectF(x0 + 30, top + 18, 300, 40), tr("Dérive"), 28, True, NAVY)
    compass(p, QPointF(x0 + 190, top + 180), 100, st["mx"], st["my"])
    text(p, QRectF(x0 + 30, top + 300, 330, 34), tr("{drift:.1f} mm à {clock}", drift=st["derive"], clock=st["cadran"]), 25, True, INK, Qt.AlignCenter)
    g = st["groupe"]
    text(p, QRectF(x0 + 400, top + 18, 300, 40), tr("Groupement"), 28, True, NAVY)
    if g:
        ellipse_diagram(p, QPointF(x0 + 540, top + 190), 250, g)
    panel(p, QRectF(x0, top + 360, w, 500))
    rows = [(tr("Point moyen X"), f"{st['mx']:+.1f} mm"), (tr("Point moyen Y"), f"{st['my']:+.1f} mm"),
            (tr("Rayon moyen"), f"{st['mrad']:.1f} mm"), ("R50", f"{st['r50']:.1f} mm"),
            (tr("Écart extrême"), f"{st['extreme']:.1f} mm"), ("σ X / σ Y", f"{st['sx']:.1f} / {st['sy']:.1f}")]
    if g:
        rows.append((tr("Cercle englobant Ø"), f"{g['cercle']['d']:.1f} mm"))
        rows.append((tr("Surface du cercle"), f"{g['cercle']['aire']:.0f} mm²"))
        el = g["ellipse"]
        rows += [(tr("Ellipse D1 × D2"), f"{el['d1']:.1f} × {el['d2']:.1f} mm" if el else "–"),
                 (tr("Angle de l'ellipse"), f"{el['angle']:.0f}°" if el else "–"),
                 (tr("Surface de l'ellipse"), f"{el['aire']:.0f} mm²" if el else "–")]
    kv(p, x0 + 36, top + 372, w - 72, rows, 27, 46)
    p.end()
    return img


def section(title):
    img, p, _ = sheet(96, title)
    p.end()
    return img
