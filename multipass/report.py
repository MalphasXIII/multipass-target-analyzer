"""Compte rendu de séance : synthèse, analyse, détail des cartons, journal, annexe méthodologique."""
import math
from collections import OrderedDict
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

from . import ENGINE, __version__, controle, draw, pages, scoring, vision
from .i18n import tr
from .pages import T, CW

ND, NA = "n.d.", "—"          # donnée absente / sans objet ; un zéro reste « 0 »


def when(iso, fmt="%d/%m/%Y %H:%M"):
    return datetime.fromisoformat(iso).strftime(fmt)


def num(v, spec=".1f", unit=""):
    return ND if v is None else format(v, spec) + unit


def pct(v):
    return ND if v is None else f"{v:.0%}"


def doc_id(s):
    return f"MT-{datetime.fromisoformat(s['debut']):%Y%m%d}-{(s['uid'] or '')[:6].upper()}"


def card_id(c):
    return f"C{c['id']}"


def card_image(store, card, caliber=4.5, st=None):
    """Carton redressé : impacts numérotés (bleu = saisi à la main), cercle de confiance, groupe, point moyen."""
    k = vision.S / store.scale(card["id"])          # pixels par mm réel
    img = QImage(str(store.root / card["image"])).convertToFormat(QImage.Format_ARGB32)
    if img.width() != vision.N:                      # carton archivé : remis à l'échelle
        img = img.scaled(vision.N, vision.N, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)

    def at(x, y):
        return QPointF(vision.C + x * k, vision.C - y * k)

    if st and st.get("groupe"):
        g = st["groupe"]
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(22, 163, 74), 5, Qt.DotLine))
        p.drawEllipse(at(g["cercle"]["cx"], g["cercle"]["cy"]), g["cercle"]["d"] / 2 * k, g["cercle"]["d"] / 2 * k)
        el = g["ellipse"]
        if el:
            p.save()
            p.translate(at(el["cx"], el["cy"]))
            p.rotate(-el["angle"])
            p.setPen(QPen(QColor(147, 51, 234), 5))
            p.drawEllipse(QPointF(0, 0), el["d1"] / 2 * k, el["d2"] / 2 * k)
            p.restore()
    if st and st.get("conf"):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(212, 155, 53), 6, Qt.DashLine))
        p.drawEllipse(at(st["mx"], st["my"]), st["conf"] * k, st["conf"] * k)
    for i, r in enumerate(store.shots(card["id"]), 1):
        color = draw.BLUE if r["manuel"] else draw.AMBER if r["douteux"] else draw.GREEN
        draw.shot_mark(p, at(r["x"], r["y"]), caliber / 2 * k, color, str(i))
    if st:
        m = at(st["mx"], st["my"])
        p.setPen(QPen(QColor(220, 38, 38), 7))
        p.drawLine(m + QPointF(-26, 0), m + QPointF(26, 0))
        p.drawLine(m + QPointF(0, -26), m + QPointF(0, 26))
    p.end()
    return img


def _sig(st):
    if st["conf"] is None:
        return ND
    return tr("oui") if st["significative"] else tr("non")


def _card_block(D, x, se, store):
    c, s, n = x["card"], D["s"], x["n"]
    pts = se["points"]
    rows = (len(pts) + 1) // 2
    photo = card_image(store, c, s["calibre"], se)
    g = se["groupe"]
    status = tr("ESSAI") if c["essai"] else tr("VALIDÉ") if c["valide"] else tr("NON VALIDÉ")
    h = 56 + 380 + 20 + 34 + rows * 34 + 26 + GAP_CARD

    def draw_(p, X, Y, w):
        pages.text(p, X, Y, 140, 44, card_id(c), 12, "bold", T.ink, mono=True)
        pages.text(p, X + 120, Y, 520, 44, tr("Carton {n} · {time}", n=n, time=when(c["prise"], "%H:%M")), 11, "semibold", T.ink)
        col = T.ok if c["valide"] and not c["essai"] else T.accent if c["essai"] else T.muted
        sw = pages.width_of(status, 8, "semibold") + 28
        p.setPen(QPen(col, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(X + w - sw, Y + 8, sw, 30), 4, 4)
        pages.text(p, X + w - sw, Y + 8, sw, 30, status, 8, "semibold", col, Qt.AlignCenter)
        pages.hline(p, X, Y + 48, w)
        y0 = Y + 62
        pages.clip_image(p, photo, X, y0, 380)
        rx, rw = X + 410, w - 410
        # tuiles principales
        for i, (lab, val, unit) in enumerate(((tr("Carton"), str(se["carton"]["total"]), "pts"), ("ISSF", str(se["issf"]["total"]), "pts"),
                                              (tr("Moyenne"), f"{se['carton']['moy']:.2f}", ""))):
            cx = rx + i * rw / 3
            pages.text(p, cx, y0, rw / 3, 24, lab.upper(), 7.5, "medium", T.muted)
            pages.value_unit(p, cx, y0 + 24, val, unit, 20)
        # indicateurs
        met = [(tr("Dérive"), num(se["derive"], ".1f", " mm")), (tr("Cercle de confiance"), "±" + num(se["conf"], ".1f", " mm")),
               ("R50", num(se["r50"], ".1f", " mm")), (tr("Rayon moyen"), num(se["mrad"], ".1f", " mm")),
               (tr("Écart extrême"), num(se["extreme"], ".1f", " mm")), ("σ X / σ Y", f"{se['sx']:.1f} / {se['sy']:.1f}"),
               (tr("Point moyen X / Y"), f"{se['mx']:+.1f} / {se['my']:+.1f}"), (tr("Dérive significative"), _sig(se))]
        for i, (lab, val) in enumerate(met):
            cx, cy = rx + (i % 4) * rw / 4, y0 + 84 + (i // 4) * 62
            pages.text(p, cx, cy, rw / 4, 24, lab, 7.5, "regular", T.muted)
            pages.text(p, cx, cy + 22, rw / 4, 28, val, 9.5, "medium", T.ink, mono=True)
        # rose de dérive et schéma du groupement
        dy = y0 + 232
        pages.hline(p, rx, dy - 10, rw)
        pages.compass(p, QPointF(rx + 74, dy + 78), 54, se["mx"], se["my"], se["conf"], small=True)
        pages.text(p, rx + 150, dy + 12, 120, 22, tr("Dérive").upper(), 7.5, "medium", T.muted)
        pages.text(p, rx + 150, dy + 36, 140, 36, num(se["derive"], ".1f", " mm"), 12, "semibold", T.ink, mono=True)
        pages.text(p, rx + 150, dy + 72, 150, 30, tr("à {clock}", clock=se["cadran"]), 9, "regular", T.text)
        pages.text(p, rx + 150, dy + 100, 150, 30, "±" + num(se["conf"], ".1f", " mm"), 9, "regular", T.accent, mono=True)
        pages.text(p, rx + 150, dy + 124, 150, 26, tr("échelle {s:g} mm", s=max(10, math.ceil((se["derive"] + (se["conf"] or 0)) * 1.15 / 5) * 5)),
                   7.5, "regular", T.muted)
        gx = rx + rw / 2 + 12
        pages.text(p, gx + 150, dy + 12, 150, 22, tr("Groupement").upper(), 7.5, "medium", T.muted)
        if g:
            pages.ellipse_diagram(p, QPointF(gx + 70, dy + 80), 130, g)
            pages.text(p, gx + 150, dy + 36, 150, 30, f"Ø {g['cercle']['d']:.1f} mm", 10, "semibold", T.ink, mono=True)
            pages.text(p, gx + 150, dy + 64, 150, 30, f"{g['cercle']['aire']:.0f} mm²", 9, "regular", T.text, mono=True)
            if g["ellipse"]:
                el = g["ellipse"]
                pages.text(p, gx + 150, dy + 88, 150, 46, f"{el['d1']:.0f}×{el['d2']:.0f} mm · {el['angle']:.0f}°", 8, "regular", T.muted, mono=True, wrap=True)
        # plombs
        ty = y0 + 380 + 22
        heads = ("#", tr("Carton"), "ISSF", tr("Dist."), "", tr("Dir."), tr("Conf."))
        offs = (0, 40, 120, 195, 290, 322, 392)
        for half in range(2):
            hx = X + half * (w / 2 + 6)
            for off, hd in zip(offs, heads):
                pages.text(p, hx + off, ty, 100, 30, hd, 7.5, "medium", T.muted)
            pages.hline(p, hx, ty + 30, w / 2 - 14, T.ink, 1.4)
        for k, (r, (sx, sy)) in enumerate(zip(x["rows"], pts)):
            half, row = divmod(k, rows)
            hx, ry = X + half * (w / 2 + 6), ty + 36 + row * 34
            a = scoring.score(sx, sy, "carton", s["calibre"], s["distance"], s["cote"])[1]
            b = scoring.score(sx, sy, "issf", s["calibre"], s["distance"], s["cote"])[1]
            pages.text(p, hx, ry, 36, 34, k + 1, 9, "regular", T.muted, mono=True)
            pages.text(p, hx + 40, ry, 74, 34, f"{a:.1f}", 9.5, "medium", T.ink, mono=True)
            pages.text(p, hx + 120, ry, 70, 34, f"{b:.1f}", 9, "regular", T.text, mono=True)
            pages.text(p, hx + 195, ry, 90, 34, f"{math.hypot(sx, sy):.1f} mm", 9, "regular", T.text, mono=True)
            pages.arrow_icon(p, QPointF(hx + 304, ry + 17), 12, sx, sy)
            pages.text(p, hx + 322, ry, 70, 34, scoring.clock(sx, sy), 9, "regular", T.text)
            conf = 1.0 if r["confiance"] is None else r["confiance"]
            low = not r["manuel"] and conf < controle.detection.SURE
            pages.text(p, hx + 392, ry, 100, 34, f"{conf:.0%}" + (" M" if r["manuel"] else ""), 9, "regular",
                       T.accent if low else T.text, mono=True)
            pages.hline(p, hx, ry + 33, w / 2 - 14, T.line, 1)
    return pages.Block(h, draw_)


GAP_CARD = 30


def build(store, sid, only=None, theme="print"):
    """Construit le document paginé (pages.Doc). only : cartons retenus pour le groupement et le point moyen."""
    T.use(theme)
    D = controle.collect(store, sid, only)
    s, st, cst, series = D["s"], D["st"], D["cst"], D["series"]
    ver = store.next_report_version(sid)
    did = doc_id(s)
    year = datetime.fromisoformat(s["debut"]).year
    meas, limits, user = controle.observations(D)
    blocks = []
    B = blocks.append
    sub = tr("Séance du {date} · {dist:g} m · calibre {cal:g} mm · carton {side:g} mm",
             date=when(s["debut"], "%d/%m/%Y"), dist=s["distance"], cal=s["calibre"], side=s["cote"])

    # ---------- 01 synthèse ----------
    B(pages.title_block(f"SESSION ANALYTICS / {year}", "Session Analysis Report", sub, when(s["debut"], "%d/%m/%Y")))
    B(pages.section("01", tr("Synthèse"), False))
    if not st:
        B(pages.para(tr("Aucun impact à analyser dans cette séance.")))
    else:
        sel = len(D["chosen"]) != len(series)
        B(pages.kpi_row([(tr("Total carton"), str(st["carton"]["total"]), "pts", tr("moyenne décimale {m:.2f} par plomb", m=st["carton"]["moy"])),
                         (tr("Équivalent ISSF"), str(st["issf"]["total"]), "pts", tr("estimatif, non homologué")),
                         (tr("Dérive"), num(cst["derive"], ".1f"), "mm", tr("à {c} du centre", c=cst["cadran"])),
                         ("R50", num(cst["r50"], ".1f"), "mm", tr("rayon contenant la moitié des impacts"))]))
        B(pages.kpi_row([(tr("Plombs"), str(D["n"]), "", tr("{k} carton(s) détaillé(s)", k=len(D["used"]))),
                         (tr("Cercle de confiance"), "±" + num(cst["conf"], ".1f"), "mm", tr("≈ 2σ/√n autour du point moyen")),
                         (tr("Complétude"), pct(D["completeness"]), "", tr("{n} impacts pour {e} attendus", n=D["n"], e=D["expected"])),
                         (tr("Confiance moyenne"), pct(D["conf"]["mean"] if D["conf"] else None), "", tr("détection automatique"))], 18))
        plot = draw.plot(cst_points(D), cst, 760, "carton", False, s["calibre"], s["cote"], extent=True)

        def chart(p, x, y, w):
            p.drawImage(QRectF(x, y, 450, 450), plot)
            cx = x + 540
            pages.text(p, cx, y, w - 540, 28, tr("Dérive du point moyen").upper(), 7.5, "medium", T.muted)
            pages.compass(p, QPointF(cx + 150, y + 170), 110, cst["mx"], cst["my"], cst["conf"])
            pages.text(p, cx, y + 320, w - 540, 40, f"{cst['derive']:.1f} mm · {cst['cadran']}", 11, "semibold", T.ink, Qt.AlignLeft, mono=True)
            verdict = (tr("Décalage supérieur au cercle de confiance.") if cst["significative"]
                       else tr("Décalage dans le cercle de confiance : non distinguable du bruit.")) if cst["conf"] is not None else ND
            pages.text(p, cx, y + 362, w - 540, 90, verdict, 9, "regular", T.text, wrap=True, align=Qt.AlignLeft)
        B(pages.Block(480, chart))
        B(pages.caption(tr("Impacts, point moyen (croix), cercle de confiance (doré), R50 (bleu), cercle et ellipse englobants.")
                        + (" " + tr("Calcul sur {k} carton(s) sélectionné(s) sur {n}.", k=len(D["chosen"]), n=len(series)) if sel else "")))
        first, last = interval(D)
        B(pages.kv_table([(tr("Date"), when(s["debut"], "%d/%m/%Y")), (tr("Lieu"), s["lieu"] or ND),
                          (tr("Première photo"), first or ND), (tr("Dernière photo"), last or ND),
                          (tr("Distance de tir"), f"{s['distance']:g} m"), (tr("Calibre"), f"{s['calibre']:g} mm")], 2))
        B(pages.kv_table([(tr("Images importées / utilisées"), f"{D['imported']} / {len(D['used'])}"),
                          (tr("Cartons validés à la main"), pct(D["validated"] / D["imported"] if D["imported"] else None)),
                          (tr("Impacts saisis à la main"), f"{D['manual']} ({pct(D['manual'] / D['n'] if D['n'] else None)})"),
                          (tr("Anomalies relevées"), str(len(D["anomalies"]))),
                          (tr("Contrôles de cohérence"), f"{sum(ok for _, ok, _ in D['checks'])} / {len(D['checks'])}"),
                          (tr("Doublons possibles"), str(len(D["pairs"])))], 2))

    # ---------- 02 analyse ----------
    if st:
        B(pages.section("02", tr("Analyse statistique")))
        B(pages.subtitle(tr("Données")))
        g = cst["groupe"]
        el = g["ellipse"] if g else None
        B(pages.kv_table([(tr("Effectif"), str(cst["n"])), (tr("Point moyen X"), num(cst["mx"], "+.2f", " mm")),
                          (tr("Point moyen Y"), num(cst["my"], "+.2f", " mm")), (tr("Dérive"), num(cst["derive"], ".2f", " mm")),
                          (tr("Direction"), cst["cadran"]), (tr("Cercle de confiance"), "±" + num(cst["conf"], ".2f", " mm")),
                          (tr("Dérive significative"), _sig(cst)), (tr("σ X"), num(cst["sx"], ".2f", " mm")), (tr("σ Y"), num(cst["sy"], ".2f", " mm")),
                          ("R50", num(cst["r50"], ".2f", " mm")), (tr("Rayon moyen"), num(cst["mrad"], ".2f", " mm")),
                          (tr("Écart extrême"), num(cst["extreme"], ".2f", " mm")),
                          (tr("Cercle englobant Ø"), num(g["cercle"]["d"], ".1f", " mm") if g else ND),
                          (tr("Surface du cercle"), num(g["cercle"]["aire"], ".0f", " mm²") if g else ND),
                          (tr("Ellipse D1 × D2"), f"{el['d1']:.1f} × {el['d2']:.1f} mm" if el else ND),
                          (tr("Angle de l'ellipse"), num(el["angle"], ".0f", "°") if el else ND),
                          (tr("Surface de l'ellipse"), num(el["aire"], ".0f", " mm²") if el else ND),
                          (tr("Impacts isolés"), str(len(cst["ecartes"])))], 2))
        B(pages.subtitle(tr("Résultat par carton")))
        rows = [(f"{card_id(store.card(se['carton_id']))} · {when(se['prise'], '%H:%M')}", se["carton"]["moy"],
                 f"{se['derive']:.1f} mm") for se in series]
        B(pages.bars_block(rows, 10.9, fmt="{:.2f}"))
        B(pages.caption(tr("Moyenne par plomb sur l'échelle du carton (0 à 10,9) ; à droite, dérive du point moyen du carton.")))
        B(pages.column_chart(st["carton"]["histo"], [str(v) for v in range(11)], tr("Répartition des valeurs (carton)"), 260))
        B(pages.subtitle(tr("Observations")))
        B(pages.box(tr("Observation mesurée"), meas or [ND], T.ok))
        B(pages.box(tr("Limite méthodologique"), limits, T.accent))
        B(pages.box(tr("Observation utilisateur"), user, T.muted))

        # ---------- 03 détail ----------
        B(pages.section("03", tr("Détail des cartons"), False))
        n_shown = len(D["used"])
        B(pages.para(tr("{a} carton(s) importé(s), {b} détaillé(s), {c} exclu(s).", a=D["imported"], b=n_shown, c=len(D["excluded"]))))
        hidden = [x for x in D["used"] if not x["included"]]
        if D["excluded"] or hidden:
            rows = [(card_id(x["card"]), str(x["n"]), when(x["card"]["prise"], "%H:%M"),
                     tr("carton d'essai") if x["reason"] == "essai" else tr("aucun impact")) for x in D["excluded"]]
            rows += [(card_id(x["card"]), str(x["n"]), when(x["card"]["prise"], "%H:%M"), tr("exclu du groupement par l'utilisateur"))
                     for x in hidden]
            blocks += pages.table([tr("Identifiant"), "N°", tr("Heure"), tr("Motif d'exclusion")], rows, [1.2, .6, .8, 3.4], mono_cols=(0, 1, 2))
        for x in D["items"]:
            if x["se"]:
                B(_card_block(D, x, x["se"], store))
    # ---------- 04 journal ----------
    B(pages.section("04", tr("Journal de session"), False))
    B(pages.subtitle(tr("Métadonnées")))
    mods = [x["card"]["prise"] for x in D["items"]]
    nval = D["validated"]
    B(pages.kv_table([(tr("Identifiant de session"), s["uid"] or ND), (tr("Identifiant du document"), did),
                      (tr("Création"), when(s["cree"]) if s["cree"] else ND), (tr("Dernière modification"), when(s["modifie"]) if s["modifie"] else ND),
                      (tr("Intervalle première → dernière photo"), interval_text(D)),
                      (tr("Moteur d'analyse"), f"{ENGINE} · v{__version__}"), (tr("Version du rapport"), f"v{ver}"),
                      (tr("Lieu"), s["lieu"] or ND),
                      (tr("Statut de validation"), tr("validée") if D["imported"] and nval == D["imported"] else tr("{a} / {b} cartons validés", a=nval, b=D["imported"]))], 1))
    B(pages.caption(tr("L'intervalle entre les photos n'est pas la durée de l'activité de tir.")))
    B(pages.subtitle(tr("Complétude")))
    B(pages.kv_table([(tr("Images importées"), str(D["imported"])), (tr("Images utilisées"), str(len(D["used"]))),
                      (tr("Images exclues"), str(len(D["excluded"]))), (tr("Impacts relevés"), str(D["n"])),
                      (tr("Impacts attendus"), str(D["expected"])), (tr("Taux de complétude"), pct(D["completeness"])),
                      (tr("Cartons validés"), f"{nval} / {D['imported']}"), (tr("Impacts saisis à la main"), str(D["manual"])),
                      (tr("Impacts automatiques sous le seuil"), str(D["low"])), (tr("Doublons possibles"), str(len(D["pairs"]))),
                      (tr("Anomalies"), str(len(D["anomalies"])))], 2))
    B(pages.subtitle(tr("Qualité de la reconnaissance")))
    cf = D["conf"]
    B(pages.kv_table([(tr("Confiance médiane"), pct(cf["median"]) if cf else ND), (tr("Confiance minimale"), pct(cf["min"]) if cf else ND),
                      (tr("Confiance moyenne"), pct(cf["mean"]) if cf else ND), (tr("Écart-type de la confiance"), num(cf["std"] * 100, ".1f", " pts") if cf else ND)], 2))
    rows = [(card_id(x["card"]), num(x["quality"]["nettete"], ".0f"), num(x["quality"]["eclairage"], ".0f"), num(x["quality"]["cadrage"], ".0f"),
             num(x["rms"], ".2f", " mm"), tr("oui") if x["card"]["valide"] else tr("non")) for x in D["items"]]
    blocks += pages.table([tr("Carton"), tr("Netteté"), tr("Éclairage"), tr("Cadrage"), tr("Calibrage"), tr("Validé")], rows,
                          [1, 1, 1, 1, 1.2, 1], [Qt.AlignLeft] + [Qt.AlignRight] * 5, mono_cols=(0, 1, 2, 3, 4))
    B(pages.caption(tr("Netteté, éclairage et cadrage : indices relatifs de 0 à 100 calculés sur l'image redressée, non métrologiques.")))
    B(pages.subtitle(tr("Contrôles de cohérence")))
    if D["checks"]:
        blocks += pages.table([tr("Contrôle"), tr("Valeurs"), ""], [(a, d, "✓" if ok else "✗") for a, ok, d in D["checks"]], [4.2, 1.2, .3],
                              [Qt.AlignLeft, Qt.AlignRight, Qt.AlignCenter], mono_cols=(1,))
    B(pages.caption(tr("Convention : « n.d. » = donnée absente ; « — » = sans objet ; « 0 » = zéro mesuré. Aucun arrondi ne masque un écart.")))
    B(pages.subtitle(tr("Anomalies")))
    if D["anomalies"]:
        blocks += pages.table([tr("Carton"), tr("Constat")], [(str(n), t) for n, t in D["anomalies"]], [.6, 5], mono_cols=(0,))
    else:
        B(pages.para(tr("Aucune anomalie relevée.")))
    B(pages.subtitle(tr("Historique")))
    months = OrderedDict()
    recent = []
    for ss in reversed(store.sessions()):
        stt = store.analyse(ss["id"])[0]
        if stt:
            key = ss["debut"][:7]
            months[key] = months.get(key, 0) + stt["n"]
            recent.append((ss, stt))
    keys = list(months)[-12:]
    B(pages.column_chart([months[k] for k in keys], [f"{k[5:]}/{k[2:4]}" for k in keys], tr("Plombs par mois"), 240))
    rows = [(when(ss["debut"], "%d/%m/%Y"), str(stt["n"]), str(stt["carton"]["total"]), f"{stt['carton']['moy']:.2f}", f"{stt['derive']:.1f}")
            for ss, stt in recent[-8:][::-1]]
    blocks += pages.table([tr("Séance"), tr("Plombs"), tr("Total"), tr("Moyenne"), tr("Dérive (mm)")], rows, [1.4, 1, 1, 1, 1],
                          [Qt.AlignLeft] + [Qt.AlignRight] * 4, mono_cols=(0, 1, 2, 3, 4))
    old = [(f"v{r['version']}", when(r["cree"]), r["format"], r["moteur"], r["empreinte"])
           for r in store.q("SELECT * FROM rapport WHERE session_id=? ORDER BY version DESC", sid)]
    B(pages.subtitle(tr("Versions du rapport")))
    blocks += pages.table([tr("Version"), tr("Date"), tr("Format"), tr("Moteur"), tr("Empreinte")],
                          [(f"v{ver}", tr("en cours"), "", __version__, "")] + old, [.8, 1.6, .8, .8, 1.8], mono_cols=(0, 1, 2, 3, 4))
    B(pages.subtitle(tr("Notes")))
    B(pages.para(s["notes"] or tr("Aucune note saisie.")))

    # ---------- annexe ----------
    B(pages.section("A", tr("Annexe méthodologique"), False))
    for head, body in methods():
        B(pages.subtitle(head))
        B(pages.para(body))
    return pages.Doc(blocks, "Session Analysis Report", did, tr("Session {uid} · {date}", uid=s["uid"] or ND, date=when(s["debut"], "%d/%m/%Y")),
                     f"Multipass Target Analyzer v{__version__}")


def cst_points(D):
    return [p for se in D["chosen"] for p in se["points"]]


def interval(D):
    t = sorted(x["card"]["prise"] for x in D["items"])
    return (when(t[0]), when(t[-1])) if t else (None, None)


def interval_text(D):
    t = sorted(datetime.fromisoformat(x["card"]["prise"]) for x in D["items"])
    if len(t) < 2:
        return NA
    m = int((t[-1] - t[0]).total_seconds() // 60)
    return f"{m // 60} h {m % 60:02d} min"


def methods():
    return [
        (tr("Détection et confiance"), tr("Les impacts sont détectés par plusieurs passes d'analyse d'image indépendantes ; la confiance de 0 à 100 % "
                                          "mesure leur accord. Un impact déplacé ou ajouté à la main est compté à 100 %.")),
        (tr("Calibrage"), tr("Chaque photo est redressée à partir des coins du carton, puis corrigée par un polynôme de degré 2 ; l'erreur résiduelle "
                             "du calibrage est indiquée par carton.")),
        (tr("Notation"), tr("Le plomb qui touche une ligne compte la zone supérieure. Les décimales se calculent entre les anneaux. "
                            "L'équivalent ISSF reporte les écarts mesurés à 10 m sur la cible ISSF ; c'est une estimation, non homologuée.")),
        (tr("Point moyen, dérive, R50"), tr("Le point moyen est la moyenne des positions ; la dérive est sa distance au centre. Le R50 est la médiane "
                                           "des distances au point moyen.")),
        (tr("Cercle de confiance"), tr("Rayon ≈ 2σ/√n, σ étant l'écart-type par axe. Une dérive plus petite que ce rayon ne se distingue pas du bruit "
                                       "d'échantillonnage. L'hypothèse est celle de tirs indépendants.")),
        (tr("Groupement"), tr("Cercle englobant minimal (diamètre incluant le calibre) et ellipse d'aire minimale de Khachiyan, avec ses axes D1 et D2 "
                              "et son angle depuis l'horizontale.")),
        (tr("Indices d'image"), tr("Netteté (variance du laplacien), homogénéité d'éclairage (écart des médianes de 9 zones du papier) et cadrage "
                                   "(part du carton couverte par la photo) sont des repères relatifs de 0 à 100.")),
        (tr("Ce que ce rapport n'établit pas"), tr("Il décrit des mesures. Il n'attribue pas de cause aux écarts et ne prescrit aucun réglage.")),
    ]


def export_pdf(store, sid, path, only=None):
    """PDF vectoriel en thème impression ; enregistre une version du rapport dans la base."""
    doc = build(store, sid, only=only, theme="print")
    s = store.session(sid)
    doc.pdf(path, title=f"Session Analysis Report {doc_id(s)}")
    store.log_report(sid, "pdf", path)
    return len(doc)
