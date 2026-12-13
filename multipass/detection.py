"""Détection multipasse des impacts, avec degré de confiance.

Quatre analyses indépendantes cherchent les trous sur le carton redressé :

* fond      : écart à la médiane des pixels situés à la même distance du centre ;
* modèle    : différence avec un carton vierge de référence ;
* matière   : teintes qui ne sont ni du papier ni de l'encre ;
* contour   : arcs de cercle au diamètre du plomb, absents de l'impression.

Chaque passe propose des centres. Un modèle logistique note chaque proposition
(confiance de 0 à 1) et le centre retenu est la moyenne pondérée des passes.
"""
import json
from pathlib import Path

import cv2
import numpy as np

from .vision import BLACK, C, N, R1, S, _background

REFERENCE = Path(__file__).with_name("reference.png")
MODEL = Path(__file__).with_name("modele.json")
PASSES = ("fond", "modèle", "matière", "contour")
SURE = .5          # au-dessus : impact retenu
FLOOR = .12        # en dessous : jamais retenu, même s'il en manque
NMS = 3.4          # distance minimale entre deux impacts (mm)

_cache = {}


def _ell(k):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))


def _dist():
    if "dist" not in _cache:
        yy, xx = np.mgrid[:N, :N].astype(np.float32)
        _cache["dist"] = np.hypot(xx - C, yy - C) / S
    return _cache["dist"]


def reference():
    """Carton vierge : 0 = encre, 1 = papier."""
    if "ref" not in _cache:
        r = cv2.imread(str(REFERENCE), cv2.IMREAD_GRAYSCALE)
        _cache["ref"] = r.astype(np.float32) / 150 - .3
    return _cache["ref"]


def _surface(values, where, tol):
    """Surface de degré 2 ajustée sur les pixels désignés, avec rejet des aberrants."""
    n = values.shape[0]
    yy, xx = np.mgrid[:n, :n].astype(np.float32) / n - .5
    A = np.stack([np.ones_like(xx), xx, yy, xx * xx, yy * yy, xx * yy], -1)
    keep = where.copy()
    coef = np.array([np.median(values[where]), 0, 0, 0, 0, 0], np.float32)
    for _ in range(5):
        if keep.sum() < 50:
            break
        coef = np.linalg.lstsq(A[keep], values[keep], rcond=None)[0]
        keep = where & (np.abs(values - A @ coef) < tol)
    return A @ coef


def normalise(gray, valid):
    """Corrige l'éclairage : 0 = encre du visuel, 1 = papier."""
    n = 280
    small = cv2.resize(gray, (n, n), interpolation=cv2.INTER_AREA).astype(np.float32)
    ok = cv2.resize(valid, (n, n), interpolation=cv2.INTER_NEAREST) > 0
    ref = cv2.resize(reference(), (n, n), interpolation=cv2.INTER_AREA)
    d = cv2.resize(_dist(), (n, n))
    paper = _surface(small, ok & (ref > .9) & (d > BLACK + 2) & (d < R1), 10)
    ink = _surface(small, ok & (ref < .1) & (d < BLACK - 1), 12)
    ink = np.minimum(ink, paper - 60)
    W = cv2.resize(paper.astype(np.float32), (N, N))
    K = cv2.resize(ink.astype(np.float32), (N, N))
    return np.clip((gray.astype(np.float32) - K) / np.maximum(W - K, 40), -.3, 1.4)


def _pass_background(gray):
    lo, hi = (x.astype(np.float32) for x in _background(gray))
    g = gray.astype(np.float32)
    dist = _dist()
    black = dist < BLACK
    darker = np.where(black, (g < lo * .5) | ((lo > 100) & (g < lo * .75)), g < lo * .80)
    flat = cv2.morphologyEx(gray, cv2.MORPH_OPEN, _ell(13))
    spot = cv2.morphologyEx(flat, cv2.MORPH_TOPHAT, _ell(81))
    lighter = np.where(dist < BLACK - .8, spot > 17, (g > hi + 45) & (dist > BLACK + .8))
    mask = (darker | lighter).astype(np.uint8) * 255
    # chiffres imprimés : la médiane radiale les prend pour des trous
    ref = reference()
    printed = np.where(black, ref > .5, ref < .5).astype(np.uint8) * 255
    expected = cv2.dilate(printed, _ell(7)) > 0
    mask[expected & (np.abs(cv2.GaussianBlur(_cache["norm"], (5, 5), 0) - ref) < .25)] = 0
    return mask


def _pass_model(norm):
    ref = reference()
    lo, hi = cv2.erode(ref, _ell(5)), cv2.dilate(ref, _ell(5))
    diff = np.maximum(np.maximum(lo - norm, norm - hi), 0)
    return (diff > .17).astype(np.uint8) * 255


def _pass_matter(norm):
    """Trou gris (ni papier ni encre) ou noir plus profond que l'encre."""
    ref = reference()
    lo, hi = cv2.erode(ref, _ell(7)), cv2.dilate(ref, _ell(7))
    grey = (norm > .16) & (norm < .74) & ((norm < lo - .14) | (norm > hi + .14))
    deep = (hi < .3) & (norm < -.07)
    return (grey | deep).astype(np.uint8) * 255


def _edges(gray, norm):
    """Contours qui ne viennent pas de l'impression."""
    def grad(img):
        return cv2.magnitude(cv2.Sobel(img, cv2.CV_32F, 1, 0, ksize=3),
                             cv2.Sobel(img, cv2.CV_32F, 0, 1, ksize=3))
    g = grad(cv2.GaussianBlur(norm, (3, 3), 0))
    printed = cv2.dilate(grad(reference()), _ell(9))
    return ((g - .9 * printed > .35)).astype(np.float32)


def _disc(radius_mm):
    k = int(radius_mm * S) * 2 + 1
    d = _ell(k).astype(np.float32)
    return d / d.sum()


def _ring(radius_mm, width_mm=.8):
    h = int((radius_mm + width_mm) * S) + 1
    yy, xx = np.mgrid[-h:h + 1, -h:h + 1]
    r = np.hypot(xx, yy) / S
    k = (np.abs(r - radius_mm) < width_mm / 2).astype(np.float32)
    return k / k.sum()


def _peaks(resp, threshold, separation_mm=2.2, limit=400):
    """Maxima locaux : un seul par plateau, et jamais plus de `limit`."""
    top = cv2.dilate(resp, _ell(int(separation_mm * S) | 1))
    flat = ((resp >= top - 1e-6) & (resp > threshold)).astype(np.uint8)
    n, _, _, centres = cv2.connectedComponentsWithStats(flat)
    out = []
    for cx, cy in centres[1:n]:
        x, y = int(round(cx)), int(round(cy))
        if 3 <= x < N - 3 and 3 <= y < N - 3:
            win = resp[y - 3:y + 4, x - 3:x + 4] - resp[y - 3:y + 4, x - 3:x + 4].min()
            t = win.sum()
            dx, dy = ((win.sum(0) @ np.arange(-3, 4)) / t, (win.sum(1) @ np.arange(-3, 4)) / t) if t > 0 else (0, 0)
            out.append((x + dx, y + dy, float(resp[y, x])))
    return sorted(out, key=lambda p: -p[2])[:limit]


def candidates(rect, caliber=4.5, valid=None):
    """Propositions des quatre passes, regroupées : [(x_px, y_px, caractéristiques)]."""
    if valid is None:
        valid = np.full((N, N), 255, np.uint8)
    gray = cv2.GaussianBlur(cv2.cvtColor(rect, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    norm = _cache["norm"] = normalise(gray, valid)
    inside = (_dist() < R1 - 1.2) & (valid > 0)
    rad = caliber / 2

    masks = [_pass_background(cv2.GaussianBlur(gray, (5, 5), 0)), _pass_model(norm), _pass_matter(norm)]
    cover, fill = [], []
    for m in masks:
        m[~inside] = 0
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, _ell(3))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, _ell(11)).astype(np.float32) / 255
        cover.append(cv2.filter2D(m, -1, _disc(rad * .9)))
        fill.append(m)
    edges = _edges(gray, norm) * inside
    edges = cv2.dilate(edges, _ell(5))
    arcs = cv2.filter2D(edges, -1, _ring(rad))
    cover.append(arcs)

    raw = []
    for k, resp in enumerate(cover):
        for x, y, s in _peaks(resp, .3 if k == 3 else .42):
            raw.append((x, y, k, s))
    raw.sort(key=lambda p: -p[3])
    groups = []
    for p in raw:
        for g in groups:
            if np.hypot(p[0] - g[0][0], p[1] - g[0][1]) < 1.4 * S:
                g.append(p)
                break
        else:
            groups.append([p])

    union = np.clip(fill[0] + fill[1] + fill[2], 0, 2) / 2       # présence moyenne
    hard = (fill[0] + fill[1] + fill[2] >= 2).astype(np.float32)  # au moins deux passes
    soft = cv2.filter2D(union, -1, _disc(rad * .9))
    around = cv2.filter2D(union, -1, _ring(rad * 1.75, 1.0))
    sharp = cv2.magnitude(cv2.Sobel(norm, cv2.CV_32F, 1, 0, ksize=3),
                          cv2.Sobel(norm, cv2.CV_32F, 0, 1, ksize=3))
    angles = np.linspace(0, 2 * np.pi, 32, endpoint=False)
    cos, sin = np.cos(angles), np.sin(angles)
    ref = reference()
    out = []
    for g in groups:
        w = np.array([p[3] for p in g])
        x = float(np.dot(w, [p[0] for p in g]) / w.sum())
        y = float(np.dot(w, [p[1] for p in g]) / w.sum())
        ix, iy = int(round(x)), int(round(y))
        if not inside[iy, ix]:
            continue

        def sample(img, radius_mm):
            mx = (x + cos * radius_mm * S).astype(np.float32)[None]
            my = (y + sin * radius_mm * S).astype(np.float32)[None]
            return cv2.remap(img, mx, my, cv2.INTER_LINEAR)[0]

        # bord du trou : où la présence s'arrête, dans chaque direction
        inner, outer = sample(hard, rad * .65), sample(hard, rad * 1.45)
        border = np.clip(inner - outer, 0, 1)
        far = sample(hard, rad * 1.9)
        run = 0
        best = 0
        for v in np.concatenate([far, far]) > .5:        # plus long arc qui se prolonge
            run = run + 1 if v else 0
            best = max(best, run)
        opposite = np.minimum(far, np.roll(far, 16)).max()   # prolongé des deux côtés
        rim = np.max([sample(sharp, r) for r in np.arange(rad * .75, rad * 1.3, .2)], 0)
        votes = [max([p[3] for p in g if p[2] == k], default=0.0) for k in range(4)]
        local = [float(c[iy, ix]) for c in cover]
        core = sample(norm, rad * .45)
        printed = sample(ref, rad * .6)
        features = votes + local + [
            float(sum(v > 0 for v in votes)),
            float(soft[iy, ix]), float(around[iy, ix]),
            float(border.mean()), float((border > .5).mean()),
            float(min(best, 32)) / 32, float(opposite),
            float(np.median(np.minimum(rim, 3))), float(np.percentile(np.minimum(rim, 3), 20)),
            float(np.std(core)), float(np.median(core)),
            float(printed.mean()), float(np.std(printed)),
            float(_dist()[iy, ix] < BLACK),
        ]
        out.append((x, y, np.array(features)))
    return out


def confidence(features, model):
    z = (features - model["mean"]) / model["std"]
    z = np.concatenate([z, np.clip(z, -3, 3) ** 2])
    return float(1 / (1 + np.exp(-(z @ model["w"] + model["b"]))))


def train(X, y, l2=3.0, iterations=60):
    """Régression logistique (Newton), sur les caractéristiques et leurs carrés."""
    mean, std = X.mean(0), X.std(0) + 1e-6
    Z = (X - mean) / std
    Z = np.hstack([Z, np.clip(Z, -3, 3) ** 2, np.ones((len(X), 1))])
    reg = np.full(Z.shape[1], l2)
    reg[Z.shape[1] // 2:-1] = l2 * 4          # carrés plus freinés
    reg[-1] = 0
    w = np.zeros(Z.shape[1])
    for _ in range(iterations):
        p = 1 / (1 + np.exp(-np.clip(Z @ w, -30, 30)))
        g = Z.T @ (p - y) + reg * w
        H = (Z * (p * (1 - p))[:, None]).T @ Z + np.diag(reg + 1e-9)
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-6:
            break
    return {"mean": mean, "std": std, "w": w[:-1], "b": float(w[-1])}


def load_model():
    if "model" not in _cache:
        raw = json.loads(MODEL.read_text())
        _cache["model"] = {k: (np.array(v) if isinstance(v, list) else v) for k, v in raw.items()}
    return _cache["model"]


def select(scored, expected=10, sure=SURE, floor=FLOOR):
    """Garde les meilleures propositions, sans doublon, au plus `expected`.

    Sous `sure`, une proposition n'est gardée que pour compléter le carton ;
    sous `floor`, jamais : on préfère un impact manquant à un impact inventé."""
    kept = []
    for p, x, y in sorted(scored, reverse=True):
        limit = floor if expected else sure
        if p < limit or (expected and len(kept) >= expected):
            break
        if all(np.hypot(x - a, y - b) > NMS for a, b, _ in kept):
            kept.append((x, y, p))
    return kept


def detect(rect, caliber=4.5, valid=None, expected=10):
    """Liste de (x_mm, y_mm, confiance) par rapport au centre ; y vers le haut."""
    model = load_model()
    scored = [(confidence(f, model), (x - C) / S, (C - y) / S)
              for x, y, f in candidates(rect, caliber, valid)]
    return [(round(float(x), 3), round(float(y), 3), round(float(p), 3))
            for x, y, p in select(scored, expected)]
