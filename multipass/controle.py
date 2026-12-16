"""Données du rapport : complétude, qualité de l'image, cohérence des totaux, observations.

Rien ici ne prescrit un geste de tir : seulement ce que les mesures établissent, ce qu'elles ne peuvent pas établir,
et ce que l'utilisateur a noté."""
import math
from datetime import datetime
from statistics import mean, median, pstdev

import cv2
import numpy as np

from . import detection, doublons, scoring, vision
from .i18n import tr
from .store import load_geom, load_rect

SHARP_REF = 1800.0          # variance du laplacien d'un carton net, mesurée sur des photos réelles


def image_quality(store, card):
    """Trois indices de 0 à 100 sur le carton redressé. Ce sont des repères relatifs, pas des mesures absolues."""
    try:
        gray = cv2.cvtColor(load_rect(store.root / card["image"]), cv2.COLOR_BGR2GRAY)
    except Exception:
        return {"nettete": None, "eclairage": None, "cadrage": None}
    small = cv2.resize(gray, (720, 720), interpolation=cv2.INTER_AREA)
    sharp = 100 * min(1.0, cv2.Laplacian(small, cv2.CV_64F).var() / SHARP_REF)
    _, paper = cv2.threshold(cv2.GaussianBlur(gray, (0, 0), 3), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    n, meds = gray.shape[0] // 3, []
    for i in range(3):
        for j in range(3):
            cell = (slice(i * n, (i + 1) * n), slice(j * n, (j + 1) * n))
            px = gray[cell][paper[cell] > 0]
            if px.size > 4000:
                meds.append(float(np.median(px)))
    light = max(0.0, 100 * (1 - 2 * (max(meds) - min(meds)) / max(meds))) if len(meds) >= 4 else None
    try:
        geom = load_geom(card["geom"])
        frame = 100 * float((vision.valid_area(store.photo_shape(card, geom), geom) > 0).mean())
    except Exception:
        frame = None
    return {"nettete": sharp, "eclairage": light, "cadrage": frame}


def algo_conf(r):
    """Confiance de la détection automatique ; None si l'impact a été saisi à la main sans trace du moteur."""
    return r["conf_algo"] if r["manuel"] else r["confiance"]


def collect(store, sid, only=None):
    """Tout ce que le rapport affiche, calculé une seule fois."""
    s = store.session(sid)
    st, series, _ = store.analyse(sid)
    cards = store.cards(sid)
    by_card = {x["carton_id"]: x for x in series}
    twins = doublons.find(store)
    ids = {c["id"] for c in cards}
    pairs = {frozenset((c, h["autre"])) for c in ids for h in twins.get(c, []) if h["autre"] in ids}
    items = []
    for n, c in enumerate(cards, 1):
        rows = store.shots(c["id"])
        geom = load_geom(c["geom"])
        se = by_card.get(c["id"])
        items.append({"card": c, "n": n, "rows": rows, "se": se, "rms": geom["rms"][1],
                      "reason": "essai" if c["essai"] else "vide" if not rows else None,
                      "quality": image_quality(store, c), "included": se is not None and (only is None or c["id"] in only)})
    chosen = [x["se"] for x in items if x["included"]]
    pts = [p for se in chosen for p in se["points"]]
    cst = scoring.stats(pts, s["calibre"], s["distance"], s["cote"]) if pts else None
    used = [x for x in items if x["se"]]
    shots = [r for x in used for r in x["rows"]]
    auto = [r["confiance"] for r in shots if not r["manuel"] and r["confiance"] is not None]
    expected = sum(x["card"]["attendus"] for x in used)
    low = [r for r in shots if not r["manuel"] and r["confiance"] is not None and r["confiance"] < detection.SURE]
    D = {"s": s, "st": st, "series": series, "cards": cards, "items": items, "used": used, "chosen": chosen, "cst": cst,
         "pairs": pairs, "twins": twins, "n": len(shots), "expected": expected,
         "imported": len(items), "excluded": [x for x in items if not x["se"]],
         "validated": sum(1 for x in items if x["card"]["valide"]),
         "manual": sum(1 for r in shots if r["manuel"]), "low": len(low),
         "completeness": (len(shots) / expected) if expected else None,
         "conf": ({"mean": mean(auto), "median": median(auto), "min": min(auto), "std": pstdev(auto), "n": len(auto)}
                  if auto else None)}
    D["gap"] = len(shots) - expected
    D["journal"] = store.q("SELECT * FROM journal WHERE session_id=? ORDER BY id", sid)
    D["quality"] = {k: (mean(v) if v else None) for k in ("nettete", "eclairage", "cadrage")
                    for v in [[x["quality"][k] for x in used if x["quality"][k] is not None]]}
    D["calendar"] = calendar_data(store, s)
    D["anomalies"] = anomalies(D)
    D["checks"] = checks(D)
    return D


def calendar_data(store, s):
    """Séances du mois de la séance courante : jours actifs, nombre de séances, plombs archivés."""
    month = s["debut"][:7]
    days, sessions, shots = {}, 0, 0
    for ss in store.sessions():
        if ss["debut"][:7] != month:
            continue
        st = store.analyse(ss["id"])[0]
        if not st:
            continue
        sessions += 1
        shots += st["n"]
        d = int(ss["debut"][8:10])
        days[d] = days.get(d, 0) + st["n"]
    return {"month": month, "days": days, "sessions": sessions, "active": len(days), "shots": shots}


def anomalies(D):
    out = []
    for x in D["items"]:
        c, n = x["card"], x["n"]
        if x["se"] and len(x["rows"]) != c["attendus"]:
            out.append((n, tr("{k} impacts relevés pour {e} plombs tirés.", k=len(x["rows"]), e=c["attendus"])))
        if not c["valide"]:
            out.append((n, tr("Carton à vérifier : non validé à la main.")))
        if x["rms"] > .35:
            out.append((n, tr("Calibrage à {rms:.2f} mm d'erreur (seuil de confort 0,35 mm).", rms=x["rms"])))
        if c["source_date"] != "photo":
            out.append((n, tr("Heure reprise de la date du fichier, pas de la prise de vue.")))
        k = sum(1 for r in x["rows"] if not r["manuel"] and r["confiance"] is not None and r["confiance"] < detection.SURE)
        if k:
            out.append((n, tr("{k} impact(s) automatique(s) sous le seuil de confiance.", k=k)))
        side = D["s"]["cote"] / 2
        if any(abs(r["x"]) > side or abs(r["y"]) > side for r in x["rows"]):
            out.append((n, tr("Impact situé hors du carton.")))
    for pair in D["pairs"]:
        a, b = sorted(next(x["n"] for x in D["items"] if x["card"]["id"] == i) for i in pair)
        out.append((a, tr("Doublon possible avec le carton {b}.", b=b)))
    return out


def checks(D):
    """Concordance des totaux avant génération : [(libellé, ok, détail)]."""
    st, series, cst = D["st"], D["series"], D["cst"]
    if not st:
        return []
    n = sum(len(se["points"]) for se in series)
    out = [(tr("Effectif : somme des cartons = total de la séance"), n == st["n"], f"{n} / {st['n']}")]
    for face, label in (("carton", tr("Carton")), ("issf", "ISSF")):
        s_ = sum(se[face]["total"] for se in series)
        out.append((tr("Total {face} : somme des cartons = total de la séance", face=label), s_ == st[face]["total"],
                    f"{s_} / {st[face]['total']}"))
    out.append((tr("Répartition des valeurs : somme = effectif"), sum(st["carton"]["histo"]) == st["n"],
                f"{sum(st['carton']['histo'])} / {st['n']}"))
    out.append((tr("Dix et mouches : mouches ≤ dix ≤ effectif"),
                st["issf"]["mouches"] <= st["issf"]["dix"] <= st["n"] and st["carton"]["dix"] <= st["n"],
                f"{st['issf']['mouches']} ≤ {st['issf']['dix']} ≤ {st['n']}"))
    out.append((tr("Cartons : détaillés + exclus = importés"), len(D["used"]) + len(D["excluded"]) == D["imported"],
                f"{len(D['used'])} + {len(D['excluded'])} = {D['imported']}"))
    if cst:
        m = sum(len(se["points"]) for se in D["chosen"])
        out.append((tr("Groupement : effectif = somme des cartons cochés"), m == cst["n"], f"{m} / {cst['n']}"))
    return out


def observations(D):
    """Trois catégories : mesuré, limites méthodologiques, observation de l'utilisateur."""
    cst, series, s = D["cst"], D["series"], D["s"]
    measured, limits = [], []
    if cst:
        g = cst["groupe"]
        line = tr("Point moyen décalé de {drift:.1f} mm à {clock} du centre (n = {n}).", drift=cst["derive"], clock=cst["cadran"], n=cst["n"])
        if cst["conf"] is not None:
            line += " " + tr("Cercle indicatif ±{c:.1f} mm : le décalage est {cmp}.", c=cst["conf"],
                             cmp=tr("hors du cercle") if cst["significative"] else tr("dans le cercle"))
        measured.append(line)
        if g:
            measured.append(tr("Groupement : R50 {r50:.1f} mm ; cercle englobant Ø {d:.1f} mm ({a:.0f} mm²).", r50=cst["r50"],
                               d=g["cercle"]["d"], a=g["cercle"]["aire"]))
        measured.append(tr("Dispersion : σ X {sx:.1f} mm, σ Y {sy:.1f} mm.", sx=cst["sx"], sy=cst["sy"]))
        if cst["ecartes"]:
            measured.append(tr("{n} impact(s) isolé(s), à plus de 2,5 fois le R50 du point moyen.", n=len(cst["ecartes"])))
    if len(series) > 1:
        measured.append(tr("Moyenne par plomb (carton) : {a:.2f} au premier carton, {b:.2f} au dernier.",
                           a=series[0]["carton"]["moy"], b=series[-1]["carton"]["moy"]))
    st = D["st"]
    if cst:
        limits.append(tr("Le cercle (≈ 2σ/√n) est une approximation indicative, sans test statistique formel : elle suppose des tirs indépendants "
                         "et une dispersion proche d'une loi normale ; il est d'autant plus large que n est petit."))
        if cst["n"] < 30:
            limits.append(tr("Moins de 30 plombs : les écarts observés restent indicatifs."))
    limits.append(tr("L'équivalent ISSF est une estimation par report des écarts à 10 m, non homologuée."))
    limits.append(tr("Une photographie ne permet pas d'établir la cause d'un écart (visée, geste, conditions)."))
    if D["n"] and D["manual"] / D["n"] > .25:
        limits.append(tr("{p:.0%} des impacts ont été saisis ou corrigés à la main : la part de détection automatique est réduite.",
                         p=D["manual"] / D["n"]))
    if D["gap"]:
        limits.append(tr("Écart d'inventaire de {g:+d} impact(s) à réconcilier avec les plombs tirés déclarés.", g=D["gap"]))
    pending = D["imported"] - D["validated"]
    if pending:
        limits.append(tr("{n} carton(s) non validé(s) à la main : les mesures peuvent encore changer.", n=pending))
    if D["low"]:
        limits.append(tr("{n} impact(s) automatique(s) sous le seuil de confiance.", n=D["low"]))
    if any(x["card"]["source_date"] != "photo" for x in D["items"]):
        limits.append(tr("Certaines heures viennent de la date du fichier, pas de la prise de vue."))
    user = [s["notes"]] if s["notes"] else [tr("Aucune note saisie.")]
    return measured, limits, user
