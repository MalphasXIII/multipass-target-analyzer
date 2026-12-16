"""Notation et statistiques. Coordonnées en mm, x vers la droite, y vers le haut."""
import math

import cv2
import numpy as np
from statistics import mean, median, pstdev, stdev

from . import vision
from .i18n import tr

FACES = ("carton", "issf")
ISSF_R10, ISSF_STEP, ISSF_MOUCHE = 5.75, 8.0, 2.5      # pistolet 10 m, rayons en mm


def radius(face, v, side=140.0):
    """Rayon extérieur de la zone v en mm. Le carton est proportionnel à son côté."""
    if face == "issf":
        return ISSF_R10 + (10 - v) * ISSF_STEP
    return vision.ring_radius(v) * side / vision.CARD


def score(x, y, face="carton", caliber=4.5, distance=10.0, side=140.0):
    """(points entiers, points décimaux, mouche). Le plomb qui touche la ligne compte."""
    d = math.hypot(x, y)
    if face == "issf":                       # même angle reporté à 10 m
        d *= 10.0 / distance
    p = caliber / 2
    value = 0
    for v in range(10, 0, -1):
        if d <= radius(face, v, side) + p:
            value = v
            break
    mouche = face == "issf" and d <= ISSF_MOUCHE + p
    if value == 0:
        return 0, 0.0, False
    limit = radius(face, value, side) + p
    width = limit if value == 10 else radius(face, value, side) - radius(face, value + 1, side)
    dec = value + min(9, int((limit - d) / width * 10 + 1e-9)) / 10
    return value, dec, mouche


def clock(x, y):
    """Direction façon cadran : 12 h en haut, 3 h à droite."""
    h = round((math.degrees(math.atan2(x, y)) % 360) / 30) % 12
    return tr("{h} h", h=h or 12)


def direction(x, y):
    v = tr("haut" if y > 0 else "bas")
    h = tr("droite" if x > 0 else "gauche")
    if abs(x) < .4 * abs(y):
        return v
    if abs(y) < .4 * abs(x):
        return h
    return tr("{v} à {h}", v=v, h=h)


def _min_ellipse(pts, tol=1e-7):
    """Plus petite ellipse contenant tous les points (Khachiyan). Renvoie (centre, demi-axes a >= b, angle en degrés)."""
    P = np.asarray(pts, float)
    n = len(P)
    Q = np.vstack([P.T, np.ones(n)])
    u = np.full(n, 1 / n)
    for _ in range(1000):
        X = Q @ np.diag(u) @ Q.T
        M = np.einsum("ij,ji->i", Q.T @ np.linalg.inv(X), Q)
        j = int(M.argmax())
        step = (M[j] - 3) / (3 * (M[j] - 1))
        if step < tol:
            break
        u = (1 - step) * u
        u[j] += step
    c = P.T @ u
    A = np.linalg.inv(P.T @ np.diag(u) @ P - np.outer(c, c)) / 2
    w, v = np.linalg.eigh(A)                    # valeurs propres croissantes : la première donne le grand axe
    return c, 1 / np.sqrt(w), math.degrees(math.atan2(v[1, 0], v[0, 0])) % 180


def group(shots, caliber=4.5):
    """Groupement : plus petit cercle et plus petite ellipse contenant tous les plombs, bord des plombs compris.
    Diamètres en mm, surfaces en mm², angle du grand axe depuis l'horizontale vers le haut."""
    if len(shots) < 2:
        return None
    (cx, cy), r = cv2.minEnclosingCircle(np.array(shots, np.float32))
    d = 2 * r + caliber
    out = {"cercle": {"cx": cx, "cy": cy, "d": d, "aire": math.pi * d * d / 4}, "ellipse": None}
    if len(shots) >= 3:
        try:
            c, (a, b), angle = _min_ellipse(shots)
            d1, d2 = 2 * a + caliber, 2 * b + caliber
            out["ellipse"] = {"cx": c[0], "cy": c[1], "d1": d1, "d2": d2, "angle": angle, "aire": math.pi * d1 * d2 / 4}
        except (np.linalg.LinAlgError, ValueError, FloatingPointError):
            pass                                  # plombs alignés : pas d'ellipse
    return out


def correction(mx, my, distance, click=0.25, unit="MOA"):
    """Correction de tourelle ramenant le point moyen sur le point visé.

    1 mm à 1 m = 1 mrad ; 1 mrad = 3,4377 MOA. Renvoie, pour la dérive (droite +) et l'élévation (haut +), la valeur
    à appliquer en mrad, en MOA et en clics de `click` `unit`."""
    d = max(distance, 0.001)
    out = {}
    for axis, v in (("vent", -mx), ("hauteur", -my)):
        mil = v / d
        moa = mil * 3.4377
        clicks = (mil if unit == "MIL" else moa) / click if click else 0.0
        out[axis] = {"mm": v, "mil": mil, "moa": moa, "clics": clicks}
    return out


def stats(shots, caliber=4.5, distance=10.0, side=140.0):
    """shots : liste de (x, y)."""
    n = len(shots)
    if not n:
        return None
    xs, ys = [s[0] for s in shots], [s[1] for s in shots]
    mx, my = mean(xs), mean(ys)
    dev = [math.hypot(x - mx, y - my) for x, y in shots]
    drift = math.hypot(mx, my)
    r50 = median(dev)
    spread = max((math.dist(a, b) for i, a in enumerate(shots) for b in shots[i + 1:]), default=0.0)
    sx, sy = (pstdev(xs), pstdev(ys)) if n > 1 else (0.0, 0.0)
    # incertitude sur le point moyen : en dessous, la dérive n'est pas démontrée
    # cercle de confiance du point moyen : ≈ 2σ/√n, σ étant l'écart-type par axe (moyenne quadratique des deux axes)
    conf = 2 * math.hypot(stdev(xs), stdev(ys)) / math.sqrt(2 * n) if n > 2 else None
    significant = conf is not None and drift > conf
    srt = sorted(dev)
    pos = 0.95 * (n - 1)                                    # centile 95 par interpolation linéaire entre rangs voisins
    r95 = srt[int(pos)] + (srt[min(int(pos) + 1, n - 1)] - srt[int(pos)]) * (pos - int(pos))
    out = {"n": n, "mx": mx, "my": my, "r95": r95, "sd_radial": pstdev(dev) if n > 1 else 0.0,
           "cep50": r50, "corr": correction(mx, my, distance), "derive": drift, "cadran": clock(mx, my),
           "direction": direction(mx, my), "significative": significant, "conf": conf,
           "mrad": mean(dev), "r50": r50, "extreme": spread, "sx": sx, "sy": sy,
           "ecartes": [i for i, d in enumerate(dev) if n > 4 and d > 2.5 * r50],
           "groupe": group(shots, caliber)}
    for face in FACES:
        sc = [score(x, y, face, caliber, distance, side) for x, y in shots]
        centred = [score(x - mx, y - my, face, caliber, distance, side) for x, y in shots]
        out[face] = {"total": sum(s[0] for s in sc), "dec": round(sum(s[1] for s in sc), 1),
                     "mouches": sum(s[2] for s in sc), "dix": sum(s[0] == 10 for s in sc),
                     "moy": mean(s[1] for s in sc),
                     "centre_dec": round(sum(s[1] for s in centred), 1),
                     "histo": [sum(s[0] == v for s in sc) for v in range(11)]}
    return out
