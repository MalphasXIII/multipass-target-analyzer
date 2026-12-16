"""Moteur de mise en page A4 : thèmes, primitives de dessin, blocs, pagination et rendu (écran ou PDF vectoriel).

Les pages sont dessinées dans un repère logique de 1240 × 1754 points, soit A4 à 150 ppp. Un bloc a une hauteur et une
fonction de dessin ; la pagination se fait en deux passes (positions, puis rendu avec « page n / N »)."""
import math

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen, QPolygonF

from .i18n import tr

PW, PH = 1240, 1754                 # A4 à 150 ppp
M = 89                              # marge constante de 15 mm
HEAD, FOOT = 40, 44
TOP, BOTTOM, CW = M + HEAD, PH - M - FOOT, PW - 2 * M
GAP = 22

PALETTE = {                         # centralisée : tout le document en dérive
    "print": dict(bg="#FFFFFF", panel="#F4F6F8", ink="#142338", text="#334155", muted="#6B7788", line="#D5DBE3",
                  accent="#D49B35", ok="#25856A", bad="#B4443C"),
    "screen": dict(bg="#0F1B2D", panel="#17263B", ink="#F1F5F9", text="#CBD5E1", muted="#94A3B8", line="#2C3C54",
                   accent="#D49B35", ok="#3DB08F", bad="#E0786F"),
}


class Theme:
    name = ""

    def use(self, name):
        self.name = name
        for k, v in PALETTE[name].items():
            setattr(self, k, QColor(v))


T = Theme()
T.use("print")


def px(pt):
    return round(pt * 150 / 72)


WEIGHT = {"regular": QFont.Normal, "medium": QFont.Medium, "semibold": QFont.DemiBold, "bold": QFont.Bold}


def font(pt, weight="regular", mono=False):
    f = QFont()
    f.setFamilies(["IBM Plex Mono", "Menlo", "DejaVu Sans Mono"] if mono else ["Inter", "Helvetica Neue", "Arial"])
    f.setPixelSize(px(pt))
    f.setWeight(WEIGHT[weight])
    return f


def text(p, x, y, w, h, s, pt=10, weight="regular", color=None, align=Qt.AlignLeft, mono=False, wrap=False, spacing=0):
    f = font(pt, weight, mono)
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    p.setFont(f)
    p.setPen(color or T.text)
    flags = align | Qt.AlignVCenter | (Qt.TextWordWrap if wrap else 0)
    p.drawText(QRectF(x, y, w, h), int(flags), str(s))


def wrapped(s, w, pt=10, weight="regular"):
    return QFontMetrics(font(pt, weight)).boundingRect(QRectF(0, 0, w, 10000).toRect(), Qt.TextWordWrap, str(s)).height()


def width_of(s, pt, weight="regular", mono=False):
    return QFontMetrics(font(pt, weight, mono)).horizontalAdvance(str(s))


def hline(p, x, y, w, color=None, width=1.5):
    p.setPen(QPen(color or T.line, width))
    p.drawLine(QPointF(x, y), QPointF(x + w, y))


class Block:
    def __init__(self, h, draw, keep=False, new_page=False):
        self.h, self.draw, self.keep, self.new_page = h, draw, keep, new_page


def space(h):
    return Block(h, lambda p, x, y, w: None)


def title_block(brand, version, title, sub, doc_id, date_long):
    """Première page : identité du produit, titre du rapport, identifiants."""
    def draw(p, x, y, w):
        text(p, x, y, w * .6, 56, brand.split()[0], 26, "bold", T.ink, spacing=7)
        text(p, x, y + 58, w * .6, 28, " ".join(brand.split()[1:]), 8, "semibold", T.text, spacing=4)
        text(p, x + w * .45, y + 4, w * .55, 30, doc_id, 9, "regular", T.text, Qt.AlignRight, mono=True)
        text(p, x + w * .45, y + 36, w * .55, 30, date_long, 9, "regular", T.muted, Qt.AlignRight)
        text(p, x + w * .45, y + 66, w * .55, 30, version, 8, "regular", T.muted, Qt.AlignRight, mono=True)
        p.setPen(Qt.NoPen)
        p.setBrush(T.accent)
        p.drawRect(QRectF(x, y + 100, 64, 4))
        text(p, x, y + 122, w, 56, title, 24, "bold", T.ink)
        text(p, x, y + 180, w, 34, sub, 10, "regular", T.text)
        hline(p, x, y + 226, w, T.ink, 2)
    return Block(244, draw, keep=True)


def section(num, title, new_page=True):
    def draw(p, x, y, w):
        text(p, x, y, 70, 44, num, 16, "semibold", T.accent, mono=True)
        text(p, x + 70, y, w - 70, 44, title, 16, "semibold", T.ink)
        hline(p, x, y + 48, w, T.accent, 1.8)
    return Block(72, draw, keep=True, new_page=new_page)


def subtitle(s):
    def draw(p, x, y, w):
        text(p, x, y, w, 34, s, 11, "semibold", T.ink)
    return Block(46, draw, keep=True)


def para(s, pt=10, color=None, after=GAP, weight="regular"):
    def draw(p, x, y, w):
        text(p, x, y, w, wrapped(s, w, pt, weight) + 4, s, pt, weight, color, wrap=True)
    return Block(max(40, wrapped(s, CW, pt, weight) + 6) + after - 6, draw)


def caption(s):
    return para(s, 8, T.muted, 14)


def value_unit(p, x, y, value, unit, pt, color=None, upt=None):
    """Valeur en grand, unité discrète à sa suite."""
    text(p, x, y, 800, px(pt) * 1.5, value, pt, "bold", color or T.ink)
    if unit:
        text(p, x + width_of(value, pt, "bold") + 8, y + px(pt) * .22, 300, px(pt) * 1.3, unit, upt or max(8, pt * .4), "regular", T.muted)


def kpi_row(items, pt=30, sub_pt=8):
    """items : (libellé, valeur, unité, sous-texte). Cellules à filets fins, sans aplat de couleur."""
    h = px(pt) * 1.6 + 70

    def draw(p, x, y, w):
        n = len(items)
        cw = w / n
        for i, (label, value, unit, sub) in enumerate(items):
            cx = x + i * cw
            if i:
                p.setPen(QPen(T.line, 1.5))
                p.drawLine(QPointF(cx, y + 4), QPointF(cx, y + h - 16))
            pad = 0 if i == 0 else 22
            text(p, cx + pad, y, cw - pad - 8, 30, label.upper(), 8, "medium", T.muted)
            value_unit(p, cx + pad, y + 34, value, unit, pt)
            text(p, cx + pad, y + 30 + px(pt) * 1.5, cw - pad - 10, 56, sub, sub_pt, "regular", T.muted, wrap=True)
    return Block(h + 14, draw)


def kv_table(rows, cols=1, mono=True, rowh=36):
    """rows : (libellé, valeur). Valeurs alignées à droite, chiffres en police à chasse fixe."""
    per = math.ceil(len(rows) / cols)
    h = per * rowh + 16

    def draw(p, x, y, w):
        gap = 48
        cw = (w - gap * (cols - 1)) / cols
        for i, (k, v) in enumerate(rows):
            c, r = divmod(i, per)
            cx, cy = x + c * (cw + gap), y + r * rowh
            hline(p, cx, cy + rowh - 1, cw)
            text(p, cx, cy, cw * .62, rowh, k, 9, "regular", T.muted)
            text(p, cx + cw * .4, cy, cw * .6, rowh, v, 10, "medium", T.ink, Qt.AlignRight, mono=mono)
    return Block(h, draw)


def table(headers, rows, widths, aligns=None, mono_cols=(), rowh=38, status_col=None):
    """Un bloc par ligne, donc la pagination coupe proprement ; l'en-tête reste avec la première ligne."""
    tot = sum(widths)
    aligns = aligns or [Qt.AlignLeft] * len(headers)
    out = []

    def line(cells, head=False):
        def draw(p, x, y, w):
            cx = x
            for j, (cell, wd) in enumerate(zip(cells, widths)):
                cwid = w * wd / tot
                col = T.muted if head else (T.ok if cell == "✓" else T.bad if cell == "✗" else T.ink)
                text(p, cx + 4, y, cwid - 8, rowh, cell, 8 if head else 9, "medium" if head else "regular", col, aligns[j],
                     mono=(j in mono_cols and not head))
                cx += cwid
            hline(p, x, y + rowh - 1, w, T.ink if head else T.line, 1.8 if head else 1.2)
        return Block(rowh, draw, keep=head)

    out.append(line(headers, True))
    out += [line(r) for r in rows]
    out.append(space(GAP - 4))
    return out


def box(title, lines, accent=None):
    """Encadré à filet fin, titre en capitales ; sert aux trois catégories de commentaires."""
    inner = CW - 44
    h = 62 + sum(wrapped(s, inner - 24, 9.5) + 12 for s in lines) + 14

    def draw(p, x, y, w):
        p.setPen(QPen(T.line, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(x, y, w, h - GAP), 6, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(accent or T.accent)
        p.drawRect(QRectF(x, y + 8, 5, h - GAP - 16))
        text(p, x + 24, y + 10, w - 48, 34, title.upper(), 8, "semibold", accent or T.accent)
        yy = y + 50
        for s in lines:
            hh = wrapped(s, inner - 24, 9.5)
            text(p, x + 24, yy, inner - 24, hh + 4, s, 9.5, "regular", T.text, wrap=True)
            yy += hh + 12
    return Block(h, draw)


# ---------- dessins ----------

def arrow_icon(p, c, r, x, y, color=None):
    color = color or T.ink
    if math.hypot(x, y) < .05:
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(c, r * .2, r * .2)
        return
    p.save()
    p.translate(c)
    p.rotate(math.degrees(math.atan2(x, y)))
    p.setPen(QPen(color, max(1.5, r * .14), Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(0, r * .6), QPointF(0, -r * .4))
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(0, -r * .85), QPointF(-r * .38, -r * .3), QPointF(r * .38, -r * .3)]))
    p.restore()


def compass(p, c, R, x, y, conf=None, scale=None, small=False):
    """Rose de dérive : flèche du centre de la cible vers le point moyen, cercle de confiance en pointillé doré."""
    drift = math.hypot(x, y)
    scale = scale or max(10, math.ceil((drift + (conf or 0)) * 1.15 / 5) * 5)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(T.line, 2))
    p.drawEllipse(c, R, R)
    p.setPen(QPen(T.line, 1.2, Qt.DashLine))
    p.drawEllipse(c, R / 2, R / 2)
    p.setPen(QPen(T.line, 1.2))
    p.drawLine(c - QPointF(R, 0), c + QPointF(R, 0))
    p.drawLine(c - QPointF(0, R), c + QPointF(0, R))
    for label, dx, dy in (("12", 0, -1), ("3", 1, 0), ("6", 0, 1), ("9", -1, 0)):
        q = c + QPointF(dx, dy) * (R + (12 if small else 17))
        text(p, q.x() - 18, q.y() - 12, 36, 24, label, 8, "medium", T.muted, Qt.AlignCenter, mono=True)
    if not small:
        text(p, c.x() + R / 2 + 4, c.y() + 2, R, 22, f"{scale / 2:g}", 7, "regular", T.muted, mono=True)
        text(p, c.x() + R * .55, c.y() + R + 4, R, 22, f"{scale:g} mm", 7, "regular", T.muted, mono=True)
    tip = c + QPointF(x, -y) / scale * R
    if conf:
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(T.accent, 2.4, Qt.DashLine))
        p.drawEllipse(tip, conf / scale * R, conf / scale * R)
    if drift > .05:
        v = tip - c
        u = QPointF(v.x() / math.hypot(v.x(), v.y()), v.y() / math.hypot(v.x(), v.y()))
        base = tip - u * 14
        side = QPointF(-u.y(), u.x()) * 6
        p.setPen(QPen(T.ink, 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c, base)
        p.setPen(Qt.NoPen)
        p.setBrush(T.ink)
        p.drawPolygon(QPolygonF([tip, base + side, base - side]))
    p.setPen(Qt.NoPen)
    p.setBrush(T.ink)
    p.drawEllipse(c, 4.5, 4.5)


def ellipse_diagram(p, c, size, g):
    """Cercle et ellipse englobants à l'échelle, axes D1 et D2, angle depuis l'horizontale."""
    cer, el = g["cercle"], g["ellipse"]
    k = size / 2 * .8 / max(cer["d"] / 2, el["d1"] / 2 if el else 0)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(T.line, 1.2, Qt.DashLine))
    p.drawLine(c - QPointF(size / 2, 0), c + QPointF(size / 2, 0))
    p.setPen(QPen(T.muted, 2.4))
    p.drawEllipse(c, cer["d"] / 2 * k, cer["d"] / 2 * k)
    if not el:
        return
    r = el["d1"] / 2 * k
    p.save()
    p.translate(c)
    p.rotate(-el["angle"])
    p.setPen(QPen(T.ink, 2.4))
    p.drawEllipse(QPointF(0, 0), r, el["d2"] / 2 * k)
    p.setPen(QPen(T.muted, 1.2, Qt.DashLine))
    p.drawLine(QPointF(-r, 0), QPointF(r, 0))
    p.drawLine(QPointF(0, -el["d2"] / 2 * k), QPointF(0, el["d2"] / 2 * k))
    p.restore()


def hbar(p, x, y, w, frac, color=None, h=10):
    p.setPen(Qt.NoPen)
    p.setBrush(T.panel if T.name == "print" else T.line)
    p.drawRoundedRect(QRectF(x, y, w, h), h / 2, h / 2)
    p.setBrush(color or T.ink)
    p.drawRoundedRect(QRectF(x, y, max(h, w * min(1, max(0, frac))), h), h / 2, h / 2)


def bars_block(rows, vmax, h_row=44, label_w=250, unit="", fmt="{:.2f}", title=None, color=None):
    """rows : (libellé, valeur, texte secondaire). Barres fines horizontales."""
    h = len(rows) * h_row + (46 if title else 8) + GAP

    def draw(p, x, y, w):
        yy = y
        if title:
            text(p, x, y, w, 34, title, 9, "semibold", T.ink)
            yy += 44
        for i, (label, v, extra) in enumerate(rows):
            ry = yy + i * h_row
            text(p, x, ry, label_w, h_row, label, 9, "regular", T.text, mono=True)
            hbar(p, x + label_w, ry + h_row / 2 - 5, w - label_w - 300, v / vmax, color)
            text(p, x + w - 290, ry, 110, h_row, fmt.format(v), 10, "medium", T.ink, Qt.AlignRight, mono=True)
            text(p, x + w - 170, ry, 170, h_row, extra, 8, "regular", T.muted, Qt.AlignRight, mono=True)
    return Block(h, draw)


def column_chart(values, labels, title, height=300, fmt="{:g}", color=None):
    h = height + 60

    def draw(p, x, y, w):
        text(p, x, y, w, 34, title, 9, "semibold", T.ink)
        top, base = y + 52, y + height
        vmax = max(values + [1])
        n = len(values)
        cw = min(w / n, 110)
        hline(p, x, base, w, T.line)
        for i, (v, lab) in enumerate(zip(values, labels)):
            bh = (base - top - 24) * v / vmax
            p.setPen(Qt.NoPen)
            p.setBrush(color or T.ink)
            p.drawRect(QRectF(x + i * cw + cw * .22, base - bh, cw * .56, bh))
            text(p, x + i * cw, base - bh - 26, cw, 24, fmt.format(v) if v else "·", 8, "regular", T.muted, Qt.AlignCenter, mono=True)
            text(p, x + i * cw, base + 4, cw, 26, lab, 8, "regular", T.muted, Qt.AlignCenter, mono=True)
    return Block(h + GAP, draw)


def gauges_block(title, items, note):
    """Indices de 0 à 100 : libellé, valeur en police à chasse fixe, jauge fine."""
    def draw(p, x, y, w):
        text(p, x, y, w, 34, title, 9, "semibold", T.ink)
        cw = w / len(items)
        for i, (label, v) in enumerate(items):
            cx = x + i * cw + (0 if i == 0 else 22)
            ww = cw - (22 if i else 0) - 22
            text(p, cx, y + 40, ww, 26, label.upper(), 7.5, "medium", T.muted)
            text(p, cx, y + 64, ww, 44, "n.d." if v is None else f"{v:.0f}", 18, "bold", T.ink, mono=True)
            hbar(p, cx, y + 114, ww, (v or 0) / 100, T.ink, 8)
        text(p, x, y + 132, w, 28, note, 8, "regular", T.muted)
    return Block(176, draw)


def calendar_block(year, month, days, kpis, month_name, day_names):
    """Calendrier d'activité du mois : jours de séance en bleu nuit, chiffres clés à droite."""
    import calendar as cal
    weeks = cal.Calendar(0).monthdayscalendar(year, month)
    h = 70 + len(weeks) * 50 + 20

    def draw(p, x, y, w):
        text(p, x, y, w, 34, month_name, 11, "semibold", T.ink)
        cw = 62
        for i, d in enumerate(day_names):
            text(p, x + i * cw, y + 42, cw, 24, d, 7.5, "medium", T.muted, Qt.AlignCenter)
        for r, week in enumerate(weeks):
            for c, d in enumerate(week):
                if not d:
                    continue
                cx, cy = x + c * cw + cw / 2, y + 96 + r * 50
                if d in days:
                    p.setPen(Qt.NoPen)
                    p.setBrush(T.ink)
                    p.drawEllipse(QPointF(cx, cy), 19, 19)
                text(p, cx - 24, cy - 17, 48, 34, d, 9, "medium" if d in days else "regular", T.bg if d in days else T.muted,
                     Qt.AlignCenter, mono=True)
        kx = x + 7 * cw + 60
        for i, (label, value) in enumerate(kpis):
            text(p, kx + i * 170, y + 40, 160, 24, label.upper(), 7.5, "medium", T.muted)
            text(p, kx + i * 170, y + 66, 160, 60, value, 24, "bold", T.ink, mono=True)
    return Block(h, draw)


def image_block(img, w, h, caption_text=None):
    def draw(p, x, y, ww):
        p.drawImage(QRectF(x, y, w, h), img)
        if caption_text:
            text(p, x, y + h + 4, w, 28, caption_text, 8, "regular", T.muted)
    return Block(h + (36 if caption_text else 12) + GAP, draw)


def clip_image(p, img, x, y, size):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, size, size), 6, 6)
    p.save()
    p.setClipPath(path)
    p.drawImage(QRectF(x, y, size, size), img)
    p.restore()
    p.setPen(QPen(T.line, 1.5))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(x, y, size, size), 6, 6)


# ---------- pagination et rendu ----------

class Doc:
    def __init__(self, blocks, head_left, head_right, foot_left, foot_right):
        self.meta = (head_left, head_right, foot_left, foot_right)
        self.pages = [[]]
        y = TOP
        for i, b in enumerate(blocks):
            need, j = b.h, i
            while blocks[j].keep and j + 1 < len(blocks) and not blocks[j + 1].new_page:    # une chaîne de blocs liés tient ensemble
                j += 1
                need += blocks[j].h
            if self.pages[-1] and (b.new_page or y + need > BOTTOM or (y + b.h > BOTTOM)):
                self.pages.append([])
                y = TOP
            self.pages[-1].append((b, y))
            y += b.h

    def __len__(self):
        return len(self.pages)

    def render(self, p, i):
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        p.fillRect(QRectF(0, 0, PW, PH), T.bg)
        hl, hr, fl, fr = self.meta
        text(p, M, M - 6, CW * .5, HEAD, hl, 7.5, "medium", T.muted)
        text(p, M + CW * .5, M - 6, CW * .5, HEAD, hr, 7.5, "regular", T.muted, Qt.AlignRight, mono=True)
        hline(p, M, M + HEAD - 6, CW)
        hline(p, M, PH - M - FOOT + 6, CW)
        text(p, M, PH - M - FOOT + 8, CW * .4, FOOT, fl, 7.5, "regular", T.muted, mono=True)
        text(p, M + CW * .4, PH - M - FOOT + 8, CW * .2, FOOT, tr("Page {n} / {total}", n=i + 1, total=len(self)), 7.5, "medium", T.text,
             Qt.AlignCenter, mono=True)
        text(p, M + CW * .6, PH - M - FOOT + 8, CW * .4, FOOT, fr, 7.5, "regular", T.muted, Qt.AlignRight, mono=True)
        for b, y in self.pages[i]:
            b.draw(p, M, y, CW)

    def images(self):
        out = []
        for i in range(len(self)):
            img = QImage(PW, PH, QImage.Format_ARGB32)
            p = QPainter(img)
            self.render(p, i)
            p.end()
            out.append(img)
        return out

    def pdf(self, path, title=""):
        w = QPdfWriter(str(path))
        w.setResolution(150)
        w.setPageSize(QPageSize(QPageSize.A4))
        w.setPageMargins(QMarginsF(0, 0, 0, 0))
        w.setTitle(title)
        w.setCreator("Multipass Target Analyzer")
        p = QPainter(w)
        for i in range(len(self)):
            if i:
                w.newPage()
            self.render(p, i)
        p.end()
