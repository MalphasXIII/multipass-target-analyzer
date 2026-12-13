"""Recalage du carton et détection des impacts."""
import cv2
import numpy as np

from .i18n import tr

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


def ring_radius(v):
    return RADII[10 - v]


def digit_radius(d):
    """Distance au centre du chiffre imprimé d."""
    return ring_radius(d) - STEP / 2 - (.6 if d == 1 else .1)


def _black_ellipse(gray):
    """Le visuel noir, cherché sur une copie réduite.

    En pleine résolution son contour est dentelé (anneaux, chiffres, trous) et le test
    de forme le rejette. Plusieurs tailles sont essayées avant d'abandonner."""
    best = None
    for side in (1600, 1200, 900):
        k = min(1.0, side / max(gray.shape))
        small = cv2.resize(gray, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else gray
        found = _ellipse_at(small)
        if found:
            (cx, cy), (w, h), ang = found
            # le plus grand trouvé : un anneau blanc peut isoler le disque intérieur
            if best is None or w * h / k ** 2 > 1.05 * best[1][0] * best[1][1]:
                best = (cx / k, cy / k), (w / k, h / k), ang
    if best is None:
        raise ValueError(tr("Visuel noir introuvable : photographie le carton de face, en entier."))
    return best


def _ellipse_at(gray):
    """Plus grande tache sombre à peu près ronde, ou None."""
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
            outline = cv2.drawContours(np.zeros_like(m), [hull], 0, 255, -1)
            edge = max(cv2.findContours(outline, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=len)
            (cx, cy), (w, h), ang = cv2.fitEllipse(edge)
            if min(w, h) / max(w, h) < 0.75:
                continue
            fill = a / (np.pi * w * h / 4)
            solid = cv2.countNonZero(cv2.bitwise_and(m, outline)) / a
            if 0.93 < fill < 1.07 and solid > 0.7 and (best is None or a > best[0]):
                best = (a, (cx, cy), (w, h), ang)
        if best:
            return best[1:]
    return None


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


def _rotation(rect_gray):
    """Rotation résiduelle (rad, sens horaire) mesurée sur les chiffres imprimés.

    Les anneaux sont ronds : eux seuls ne disent rien de la rotation."""
    found = []
    for d in range(1, 9):
        r = digit_radius(d)
        half = np.arctan(5.0 / r)
        offs = np.linspace(-half, half, 81)
        rad = np.arange(r - 2.2, r + 2.21, .25)
        for base in (-np.pi / 2, 0, np.pi / 2, np.pi):
            a = base + offs
            mx = (C + np.cos(a)[None, :] * rad[:, None] * S).astype(np.float32)
            my = (C + np.sin(a)[None, :] * rad[:, None] * S).astype(np.float32)
            p = cv2.remap(rect_gray, mx, my, cv2.INTER_LINEAR).astype(np.float32)
            med = np.median(p)
            ink = np.maximum((p - med if d >= 7 else med - p) - 45, 0)
            col = ink.sum(0)
            frac = np.count_nonzero(ink) / ink.size
            # chiffre absent, percé, ou tache qui déborde de la fenêtre : on ignore
            if not .03 < frac < .3 or col[:4].sum() + col[-4:].sum() > .03 * col.sum():
                continue
            found.append(float((col * offs).sum() / col.sum()))
    if len(found) < 6:
        return 0.0
    found = np.array(found)
    med = np.median(found)
    near = found[np.abs(found - med) < np.deg2rad(2.5)]
    return float(np.mean(near)) if len(near) else float(med)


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
        raise ValueError(tr("Anneaux trop peu lisibles pour le calibrage."))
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


def _ring_ellipses(gray):
    """Repli quand une ombre ou un reflet trompe le visuel noir : les lignes des anneaux.

    Renvoie des ellipses candidates, ramenées à la taille du visuel noir."""
    k = min(1.0, 1600 / max(gray.shape))
    small = cv2.resize(gray, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else gray
    lines = cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 8)
    found = []
    for c in cv2.findContours(lines, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)[0]:
        area = cv2.contourArea(c)
        if area < .03 * small.size or len(c) < 100:
            continue
        (cx, cy), (w, h), ang = cv2.fitEllipse(c)
        if min(w, h) / max(w, h) > .7 and .96 < area / (np.pi * w * h / 4) < 1.04:
            found.append((w * h, (cx, cy), (w, h), ang))
    if not found:
        return []
    # les anneaux partagent le même centre : on garde le groupe le plus fourni
    near = .025 * max(small.shape)
    group = max(([f for f in found if np.hypot(f[1][0] - g[1][0], f[1][1] - g[1][1]) < near] for g in found), key=len)
    _, (cx, cy), (w, h), ang = max(group)
    out = []
    for v in (1, 2, 3, 4, 5):           # numéro du plus grand anneau trouvé : inconnu, on essaie
        f = BLACK / ring_radius(v) / k
        out.append(((cx / k, cy / k), (w * f, h * f), ang))
    return out


def _fit(gray, ellipse, template):
    """Perspective, orientation, rotation puis correction de degré 2 à partir d'une ellipse."""
    H = _ellipse_h(ellipse)
    H = _refine(gray, H, template)
    H = _refine(gray, H, template)
    k = _upright_turns(cv2.warpPerspective(gray, H, (N, N), borderValue=200))
    H = _rot_h(k) @ H
    T = np.array([[1, 0, C], [0, 1, C], [0, 0, 1.0]])

    def turn(H, a):
        R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        return T @ R @ np.linalg.inv(T) @ H

    def calibrate(geom):
        before = after = None
        geom["poly"] = np.zeros((2, 6))
        for _ in range(3):
            coef, rms0, after = fit_quadratic(warp(gray, geom))
            before = rms0 if before is None else before
            geom["poly"] = geom["poly"] + coef      # corrections petites : composition additive
        return before, after

    for _ in range(3):
        H = turn(H, -_rotation(cv2.warpPerspective(gray, H, (N, N), borderValue=200)))
    geom = {"H": H, "turns": 0}
    geom["rms"] = calibrate(geom)
    a = _rotation(warp(gray, geom))             # le calibrage ne doit pas avoir fait tourner
    if abs(a) > np.deg2rad(.3):
        geom["H"] = turn(geom["H"], -a)
        geom["rms"] = calibrate(geom)
    return geom


GOOD_RMS, MAX_RMS = .35, .5          # mm : un bon recalage reste autour de 0,1


def register(bgr):
    """Renvoie (géométrie, image redressée).

    1. ellipse du visuel noir (à défaut : des anneaux), 2. homographie (perspective),
    3. correction de degré 2. Un calibrage trop mauvais est refusé."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    tpl = _rings_template()

    def hypotheses():
        try:
            yield _black_ellipse(gray)
        except ValueError:
            pass
        yield from _ring_ellipses(gray)

    best = None
    for ellipse in hypotheses():
        try:
            geom = _fit(gray, ellipse, tpl)
        except (ValueError, cv2.error, np.linalg.LinAlgError):
            continue
        if best is None or geom["rms"][1] < best["rms"][1]:
            best = geom
        if best["rms"][1] < GOOD_RMS:
            break
    if best is None or best["rms"][1] > MAX_RMS:
        raise ValueError(tr("Recalage impossible (ombre, reflet, carton coupé ou plié) : reprends la photo sans ombre portée."))
    H = best["H"]
    cx, cy = _maps(H, best["poly"])
    i = int(C)
    best["center"] = (float(cx[i, i]), float(cy[i, i]))   # centre de la cible sur la photo
    return best, warp(bgr, best)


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
