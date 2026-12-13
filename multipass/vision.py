"""Recalage du carton et détection des impacts."""
from pathlib import Path

import cv2
import numpy as np

S = 8.0                    # pixels par mm dans l'image redressée
CARD = 140.0               # côté du carton (mm)
N = int(CARD * S)
C = N / 2
# Rayons extérieurs des zones 10 à 1, en fraction du côté du carton
# (mesurés sur neuf photos : diamètre du cercle 1 = 0,94 x le côté).
RATIOS = (.0492, .0975, .1430, .1931, .2414, .2888, .3361, .3835, .4301, .4701)
RADII = tuple(r * CARD for r in RATIOS)      # en unités « carton de 140 mm »
R1 = RADII[-1]
STEP = (R1 - RADII[0]) / 9
BLACK = RADII[3]                             # visuel noir : zones 7 à 10
MIN_SHARP = 22.0           # netteté minimale du bord d'un trou
DH = int(3.4 * S)
ATLAS = Path(__file__).with_name("chiffres.png")


def ring_radius(v):
    return RADII[10 - v]


def digit_radius(d):
    """Distance au centre du chiffre imprimé d."""
    return ring_radius(d) - STEP / 2 - (.6 if d == 1 else .1)


def _black_ellipse(gray):
    """Le visuel noir : plus grande tache sombre à peu près ronde."""
    best = None
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    otsu = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[0]
    for t in (otsu, 60, 80, 100, 45, 125):
        m = (blur < t).astype(np.uint8) * 255
        k = max(3, gray.shape[0] // 150) | 1
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        for c in cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)[0]:
            hull = cv2.convexHull(c)
            a = cv2.contourArea(hull)
            if a < 0.02 * gray.size or len(hull) < 5:
                continue
            (cx, cy), (w, h), ang = cv2.fitEllipse(c)
            if min(w, h) / max(w, h) < 0.75:
                continue
            fill = a / (np.pi * w * h / 4)
            solid = cv2.countNonZero(cv2.bitwise_and(m, cv2.drawContours(np.zeros_like(m), [hull], 0, 255, -1))) / a
            if 0.93 < fill < 1.07 and solid > 0.7 and (best is None or a > best[0]):
                best = (a, (cx, cy), (w, h), ang)
        if best:
            return best[1:]
    raise ValueError("Visuel noir introuvable : photographie le carton de face, en entier.")


def _ellipse_h(ell):
    """Transformation photo -> carton redressé à partir de l'ellipse (sans rotation)."""
    (cx, cy), (w, h), ang = ell
    a = np.deg2rad(ang)
    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    L = R @ np.diag([2 * BLACK * S / w, 2 * BLACK * S / h]) @ R.T
    H = np.eye(3)
    H[:2, :2] = L
    H[:2, 2] = np.array([C, C]) - L @ np.array([cx, cy])
    return H


def _rings_template():
    img = np.full((N, N), 215, np.uint8)
    c = (int(C), int(C))
    cv2.circle(img, c, int(BLACK * S), 25, -1, cv2.LINE_AA)
    for v in range(1, 11):
        r = ring_radius(v)
        cv2.circle(img, c, int(round(r * S)), 25 if r > BLACK + .1 else 215,
                   int(.7 * S), cv2.LINE_AA)
    return img


def _refine(gray, H, template):
    """Ajuste l'homographie (perspective) sur les anneaux."""
    q = 0.5
    Sc = np.diag([q, q, 1.0])
    warped = cv2.warpPerspective(gray, Sc @ H, (int(N * q),) * 2, borderValue=200)
    tpl = cv2.resize(template, warped.shape[::-1], interpolation=cv2.INTER_AREA)
    mask = np.zeros_like(tpl)
    cv2.circle(mask, (int(C * q),) * 2, int((R1 + 1) * S * q), 255, -1)
    W = np.eye(3, dtype=np.float32)
    try:
        _, W = cv2.findTransformECC(tpl, warped, W, cv2.MOTION_HOMOGRAPHY,
                                    (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 80, 1e-6), mask, 5)
    except cv2.error:
        return H
    return np.linalg.inv(Sc) @ np.linalg.inv(W.astype(float)) @ Sc @ H


_DIGITS = {}


def _digit(d):
    if d not in _DIGITS:
        im = np.zeros((60, 60), np.uint8)
        (w, h), _ = cv2.getTextSize(str(d), cv2.FONT_HERSHEY_SIMPLEX, 1.4, 3)
        cv2.putText(im, str(d), (30 - w // 2, 30 + h // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.4, 255, 3, cv2.LINE_AA)
        _DIGITS[d] = _crop_glyph(im)
    return _DIGITS[d]


def _crop_glyph(m):
    ys, xs = np.nonzero(m > 110)
    if len(xs) < 12:
        return None
    g = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    side = max(g.shape)
    pad = np.zeros((side, side), np.uint8)
    y, x = (side - g.shape[0]) // 2, (side - g.shape[1]) // 2
    pad[y:y + g.shape[0], x:x + g.shape[1]] = g
    return cv2.resize(pad, (32, 32))


def _upright_turns(rect):
    """Nombre de quarts de tour (sens horaire) qui remet les chiffres à l'endroit."""
    scores = []
    for k in range(4):
        img = np.rot90(rect, -k)
        total = 0.0
        for d in range(1, 9):
            r = (ring_radius(d) - STEP / 2) * S
            for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                x, y = int(C + dx * r), int(C + dy * r)
                h = int(2.5 * S)
                p = img[y - h:y + h, x - h:x + h].astype(np.int16)
                p = np.abs(p - int(np.median(p))) * 2
                g = _crop_glyph(np.clip(p, 0, 255).astype(np.uint8))
                if g is not None:
                    total += float(cv2.matchTemplate(g, _digit(d), cv2.TM_CCOEFF_NORMED)[0, 0])
        scores.append(total)
    return int(np.argmax(scores))


def _basis(x, y):
    """Monômes de degré <= 2, coordonnées réduites."""
    x, y = x / R1, y / R1
    return np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], -1)


def _ring_points(gray_rect):
    """Position réelle des lignes des anneaux : (angle, rayon théorique, écart radial) en mm."""
    angles = np.deg2rad([a for a in range(0, 360, 2) if min(a % 90, 90 - a % 90) > 8])   # hors chiffres
    offs = np.arange(-2.2, 2.2001, .125)
    out = []
    for v in range(1, 11):
        r0 = ring_radius(v)
        rad = r0 + offs
        mx = (C + np.cos(angles)[:, None] * rad * S).astype(np.float32)
        my = (C + np.sin(angles)[:, None] * rad * S).astype(np.float32)
        prof = cv2.remap(gray_rect, mx, my, cv2.INTER_LINEAR).astype(np.float32)
        if v == 7:                      # bord du visuel : plus forte montée du gris
            prof = np.gradient(prof, axis=1)
        elif v < 7:                     # ligne noire : on cherche un maximum
            prof = -prof
        for a, p in zip(angles, prof):
            j = int(np.argmax(p))
            if j in (0, len(p) - 1) or p[j] - np.median(p) < (8 if v == 7 else 35):
                continue
            left, mid, right = p[j - 1], p[j], p[j + 1]
            den = left - 2 * mid + right
            sub = .5 * (left - right) / den if den else 0.0     # sommet de la parabole
            out.append((a, r0, offs[j] + sub * .125))
    return np.array(out)


def fit_quadratic(gray_rect, prior=None):
    """Ajuste un champ de déplacement polynomial de degré 2 sur les anneaux détectés.

    Renvoie (coefficients 2x6, erreur avant, erreur après) ; erreurs RMS en mm."""
    pts = _ring_points(gray_rect)
    if len(pts) < 200:
        raise ValueError("Anneaux trop peu lisibles pour le calibrage.")
    a, r0, delta = pts.T
    n = np.column_stack([np.cos(a), np.sin(a)])
    B = _basis(r0 * n[:, 0], r0 * n[:, 1])
    A = np.hstack([B * n[:, :1], B * n[:, 1:]])
    w = (np.abs(delta - np.median(delta)) < 1.2).astype(float)
    ridge = np.eye(12) * 1e-3           # les termes tangentiels ne sont pas observables
    for _ in range(6):                  # rejet robuste des points aberrants (trous, ombres)
        coef = np.linalg.solve(A.T @ (A * w[:, None]) + ridge, A.T @ (delta * w))
        res = delta - A @ coef
        lim = max(3 * np.median(np.abs(res[w > 0])), .25)
        w = np.clip(1 - (res / lim) ** 2, 0, 1) ** 2
    keep = w > 0
    rms = lambda v: float(np.sqrt(np.mean(v[keep] ** 2)))
    return coef.reshape(2, 6), rms(delta), rms(res)


def _maps(H, poly):
    """Pour chaque pixel du carton redressé, la position à lire dans la photo."""
    g = (np.arange(N, dtype=np.float64) - C) / S
    x, y = np.meshgrid(g, g)
    B = _basis(x, y)
    X = (x + B @ poly[0]) * S + C
    Y = (y + B @ poly[1]) * S + C
    Hi = np.linalg.inv(H)
    w = Hi[2, 0] * X + Hi[2, 1] * Y + Hi[2, 2]
    return (((Hi[0, 0] * X + Hi[0, 1] * Y + Hi[0, 2]) / w).astype(np.float32),
            ((Hi[1, 0] * X + Hi[1, 1] * Y + Hi[1, 2]) / w).astype(np.float32))


def _rot_h(k):
    """Rotation de k quarts de tour horaires autour du centre."""
    a = np.pi / 2 * k
    R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]]).round()
    T = np.array([[1, 0, C], [0, 1, C], [0, 0, 1.0]])
    return T @ R @ np.linalg.inv(T)


def warp(bgr, geom):
    mx, my = _maps(geom["H"], geom["poly"])
    img = cv2.remap(bgr, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return np.ascontiguousarray(np.rot90(img, -geom["turns"] % 4))


def valid_area(shape, geom):
    """Partie du carton redressé réellement couverte par la photo."""
    mx, my = _maps(geom["H"], geom["poly"])
    m = cv2.remap(np.full(shape[:2], 255, np.uint8), mx, my, cv2.INTER_NEAREST)
    return cv2.erode(np.ascontiguousarray(np.rot90(m, -geom["turns"] % 4)), np.ones((15, 15), np.uint8))


def register(bgr):
    """Renvoie (géométrie, image redressée).

    1. ellipse du visuel noir, 2. homographie (perspective), 3. correction de degré 2."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    H = _ellipse_h(_black_ellipse(gray))
    tpl = _rings_template()
    H = _refine(gray, H, tpl)
    H = _refine(gray, H, tpl)
    k = _upright_turns(cv2.warpPerspective(gray, H, (N, N), borderValue=200))
    H = _rot_h(k) @ H
    geom = {"H": H, "poly": np.zeros((2, 6)), "turns": 0}
    before = after = None
    for _ in range(3):
        coef, rms0, after = fit_quadratic(warp(gray, geom))
        before = rms0 if before is None else before
        geom["poly"] = geom["poly"] + coef      # corrections petites : composition additive
    geom["rms"] = (before, after)
    cx, cy = _maps(H, geom["poly"])
    i = int(C)
    geom["center"] = (float(cx[i, i]), float(cy[i, i]))   # centre de la cible sur la photo
    return geom, warp(bgr, geom)


def _background(gray):
    """Aspect attendu sans impact : médiane des pixels à la même distance du centre.

    Renvoie les bornes basse et haute (tolérance radiale pour le bord des lignes)."""
    nr, na, sectors = int((R1 + 3) * S), 720, 24
    pol = cv2.warpPolar(gray, (nr, na), (C, C), nr, cv2.WARP_POLAR_LINEAR | cv2.INTER_LINEAR)
    half = na // 6                      # fenêtre de +/- 60 degrés (ombres)
    wrap = np.vstack([pol[-half:], pol, pol[:half + na // sectors]])
    step = na // sectors
    med = np.stack([np.median(wrap[i * step + step // 2: i * step + step // 2 + 2 * half], 0)
                    for i in range(sectors)]).astype(np.float32)
    med = np.vstack([med[-1:], med, med[:1]])
    med = cv2.resize(med, (nr, (sectors + 2) * step), interpolation=cv2.INTER_LINEAR)
    bg = med[step:step + na].astype(np.uint8)
    k = np.ones((1, 5), np.uint8)
    out = []
    for m in (cv2.erode(bg, k), cv2.dilate(bg, k)):
        out.append(cv2.warpPolar(m, (N, N), (C, C), nr,
                                 cv2.WARP_POLAR_LINEAR | cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR))
    return out


def digit_positions(d):
    r = digit_radius(d) * S
    return [(int(C + dx * r), int(C + dy * r)) for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0))]


def _stretch(p):
    lo, hi = np.percentile(p, (4, 96))
    return np.clip((p - lo) * 255 / max(hi - lo, 1), 0, 255).astype(np.uint8)


def _clean_digits(gray, mask):
    """Autour des chiffres imprimés, on compare à l'exemplaire sans impact."""
    atlas = cv2.imread(str(ATLAS), cv2.IMREAD_GRAYSCALE)
    h, m = DH, 8
    k = np.ones((5, 5), np.uint8)
    for d in range(1, 9):
        for i, (x, y) in enumerate(digit_positions(d)):
            tpl = atlas[(d - 1) * 2 * h: d * 2 * h, i * 2 * h:(i + 1) * 2 * h]
            area = gray[y - h - m:y + h + m, x - h - m:x + h + m]
            flat = _stretch(area)
            res = cv2.matchTemplate(flat, tpl, cv2.TM_CCOEFF_NORMED)
            _, score, _, (ox, oy) = cv2.minMaxLoc(res)
            patch = flat[oy:oy + 2 * h, ox:ox + 2 * h]
            diff = np.maximum(cv2.subtract(patch, cv2.dilate(tpl, k)), cv2.subtract(cv2.erode(tpl, k), patch))
            if score > .9:                      # chiffre intact
                diff[:] = 0
            mask[y - h - m + oy:y + h - m + oy, x - h - m + ox:x + h - m + ox] = np.where(diff > 90, 255, 0)
    return mask


def detect(rect, caliber=4.5, valid=None):
    """Liste de (x_mm, y_mm, douteux) par rapport au centre ; y vers le haut."""
    gray = cv2.GaussianBlur(cv2.cvtColor(rect, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    lo, hi = _background(gray)
    g, lo, hi = (x.astype(np.float32) for x in (gray, lo, hi))
    yy, xx = np.ogrid[:N, :N]
    dist = np.hypot(xx - C, yy - C) / S
    black = dist < BLACK
    darker = np.where(black, (g < lo * .5) | ((lo > 100) & (g < lo * .75)), g < lo * .80)
    # trou gris sur le visuel noir : tache claire et compacte (les lignes blanches sont effacées)
    flat = cv2.morphologyEx(gray, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
    spot = cv2.morphologyEx(flat, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (81, 81)))
    lighter = np.where(dist < BLACK - .8, spot > 17, (g > hi + 45) & (dist > BLACK + .8))
    mask = (darker | lighter).astype(np.uint8) * 255
    mask[dist > R1 - 1.2] = 0
    mask = _clean_digits(gray, mask)
    if valid is not None:
        mask[valid == 0] = 0

    def ell(k):
        return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))

    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, ell(3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, ell(17))
    cnts = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    mask = cv2.drawContours(np.zeros_like(mask), cnts, -1, 255, -1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, ell(13))
    filled = np.zeros_like(mask)
    cv2.drawContours(filled, cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], -1, 255, -1)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(filled)
    D = caliber * S
    grad = cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    area1 = np.pi * D * D / 4
    shots = []
    for i in range(1, n):
        area = stats[i, cv2.CC_STAT_AREA]
        if area < 0.3 * area1:
            continue
        ys, xs = np.nonzero(lab == i)
        blob = (lab == i).astype(np.uint8)
        edge = cv2.morphologyEx(blob, cv2.MORPH_GRADIENT, ell(5)) > 0
        sharp = float(np.percentile(grad[edge], 60))
        if sharp < MIN_SHARP:          # reflet ou ombre : pas de bord franc
            continue
        pts = np.column_stack([xs, ys]).astype(float)
        mean = pts.mean(0)
        _, _, vt = np.linalg.svd(pts - mean, full_matrices=False)
        u = vt[0]
        t = (pts - mean) @ u
        s = (pts - mean) @ vt[1]
        length = np.percentile(t, 99.5) - np.percentile(t, .5)
        solidity_doubt = area < 0.55 * area1
        if length < 1.55 * D:
            found = [(mean, solidity_doubt)]
        else:
            ends = []
            for lo, sign in ((np.percentile(t, .5), 1), (np.percentile(t, 99.5), -1)):
                centre = lo + sign * D / 2
                band = np.abs(t - centre) < 4
                width = np.ptp(s[band]) if band.any() else 0
                off = s[band].mean() if band.any() else 0
                ends.append((width, mean + u * centre + vt[1] * off))
            widths = [e[0] for e in ends]
            if min(widths) > 0.78 * D:          # deux bouts ronds : deux plombs
                found = [(e[1], True) for e in ends]
                if length > 2.7 * D:
                    found.append((mean, True))
            else:                               # déchirure : le plomb est au bout large
                found = [(max(ends, key=lambda e: e[0])[1], True)]
        for p, doubt in found:
            shots.append((float((p[0] - C) / S), float((C - p[1]) / S), bool(doubt)))
    return shots
