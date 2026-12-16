"""Compte rendu de séance : synthèse, analyse, détail des cartons, journal, annexe méthodologique."""
import math
from collections import OrderedDict
from datetime import datetime
import os
from pathlib import Path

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


def card_image(store, card, caliber=4.5, st=None, crop=False):
    """Carton redressé : impacts numérotés (bleu = saisi à la main), cercle de confiance, groupe, point moyen."""
    k = vision.S / store.scale(card["id"])          # pixels par mm réel
    img = QImage(str(store.root / card["image"])).convertToFormat(QImage.Format_ARGB32)
    if img.isNull():                                 # fichier absent ou illisible : le rapport se construit quand même
        img = QImage(vision.N, vision.N, QImage.Format_ARGB32)
        img.fill(QColor("#E4E7EB"))
        q = QPainter(img)
        q.setPen(QColor("#5B6573"))
        q.drawText(img.rect(), Qt.AlignCenter, tr("Image absente"))
        q.end()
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
    box = store.crop(card["id"]) if crop else None           # recadrage non destructif : seul le rendu change
    if box:
        img = img.copy(round(box[0] * img.width()), round(box[1] * img.height()),
                       round((box[2] - box[0]) * img.width()), round((box[3] - box[1]) * img.height()))
    return img


DEFAULT_LABELS = {
    "Standard": "{date} {heure} · {titre}\n{arme} · {distance} m · {calibre} mm\n{total} pts · dérive {derive} mm {cadran}",
    "Compact": "{date} · {total} pts · R50 {r50} mm",
    "Technique": "{date} {heure} · {arme} · {optique} · {munition} lot {lot}\nV0 {vitesse} m/s · BC {bc_modele} {bc} · {distance} m\n"
                 "Vent {vent} · {temperature} °C · {lumiere}\nDérive {derive} mm {cadran} · R50 {r50} · R95 {r95} · ES {extreme} mm",
}
DEFAULT_OPTIONS = {"fiche": True, "balistique": True, "mesures": True, "observations": True, "detail": True, "qualite": True,
                   "controles": True, "modifications": True, "historique": True, "notes": True}


class _Missing(dict):
    def __missing__(self, key):
        return "n.d."


def label_text(template, ctx):
    """Remplit un modèle d'étiquette ; un champ inconnu ou vide devient « n.d. » (jamais un zéro inventé)."""
    safe = _Missing({k: (v if v not in ("", None) else "n.d.") for k, v in ctx.items()})
    try:
        return template.format_map(safe)
    except (ValueError, IndexError, KeyError) as e:
        return tr("Modèle d'étiquette invalide ({error})", error=e)


def annotated_image(store, cid, template=None, crop=True):
    """Photo annotée : carton redressé avec impacts et mesures, bandeau de métadonnées en dessous (F01, F02, F07)."""
    c = store.card(cid)
    s = store.session(c["session_id"])
    pts = [(r["x"], r["y"]) for r in store.shots(cid)]
    se = scoring.stats(pts, s["calibre"], s["distance"], s["cote"]) if pts else None
    img = card_image(store, c, s["calibre"], se, crop=crop)
    text = label_text(template or DEFAULT_LABELS["Standard"], store.context(c["session_id"], cid))
    lines = text.split("\n")
    size = max(26, img.width() // 36)
    band = round(size * 1.5 * len(lines) + size)
    out = QImage(img.width(), img.height() + band, QImage.Format_ARGB32)
    out.fill(QColor("#0F1B2D"))
    q = QPainter(out)
    q.drawImage(0, 0, img)
    f = pages.font(1)
    f.setPixelSize(size)
    q.setFont(f)
    q.setPen(QColor("#F1F5F9"))
    for i, line in enumerate(lines):
        q.drawText(QRectF(size / 2, img.height() + size / 2 + i * size * 1.5, img.width() - size, size * 1.5), Qt.AlignLeft | Qt.AlignVCenter, line)
    q.end()
    return out


def export_annotated(store, cids, folder, template=None):
    """Écrit une image annotée (PNG) par carton ; renvoie les chemins."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for cid in cids:
        c = store.card(cid)
        path = folder / f"{c['prise'][:10]}_C{cid}_annote.png"
        if not annotated_image(store, cid, template).save(str(path)):
            raise OSError(tr("Écriture impossible ({error}).", error=path.name))
        out.append(path)
    return out


def export_event(store, eid, zip_path, mode="full", template=None):
    """Export groupé d'un événement : rapport PDF de chaque séance, photos annotées, notes, JSON (F08)."""
    import tempfile
    import zipfile
    ev = store.q("SELECT * FROM evenement WHERE id=?", eid)[0]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        names = []
        for s in store.event_sessions(eid):
            pdf = tmp / f"{s['debut'][:10]}_{s['uid']}.pdf"
            export_pdf(store, s["id"], pdf, mode=mode)
            names.append(pdf)
            names += export_annotated(store, [c["id"] for c in store.cards(s["id"])], tmp / "photos", template)
        (tmp / "notes.txt").write_text(f"{ev['nom']}\n{ev['debut']}\n\n{ev['notes']}\n", encoding="utf-8")
        names.append(tmp / "notes.txt")
        part = Path(str(zip_path) + ".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for n in names:
                z.write(n, n.relative_to(tmp))
        os.replace(part, zip_path)
    return len(names)


def _sig(st, short=False):
    """Position de la dérive par rapport au cercle indicatif (ce n'est pas un test statistique)."""
    if st["conf"] is None:
        return ND
    if short:
        return tr("hors") if st["significative"] else tr("dans")
    return tr("hors du cercle") if st["significative"] else tr("dans le cercle")


def long_date(iso):
    from PySide6.QtCore import QDate, QLocale
    from . import i18n
    d = datetime.fromisoformat(iso)
    return QLocale(i18n.current).toString(QDate(d.year, d.month, d.day), "d MMMM yyyy")


def _card_block(D, x, se, store):
    c, s, n = x["card"], D["s"], x["n"]
    pts = se["points"]
    rows = (len(pts) + 1) // 2
    photo = card_image(store, c, s["calibre"], se, crop=True)
    g = se["groupe"]
    status = tr("ESSAI") if c["essai"] else tr("VALIDÉ") if c["valide"] else tr("À VÉRIFIER")
    h = 56 + 380 + 20 + 34 + rows * 34 + 26 + GAP_CARD

    def draw_(p, X, Y, w):
        pages.text(p, X, Y, 140, 44, card_id(c), 12, "bold", T.ink, mono=True)
        pages.text(p, X + 120, Y, 520, 44, tr("Carton {n} · {time}", n=n, time=when(c["prise"], "%H:%M")), 11, "semibold", T.ink)
        col = T.ok if c["valide"] and not c["essai"] else T.muted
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
        met = [(tr("Dérive"), num(se["derive"], ".1f", " mm")), (tr("Cercle indicatif"), "±" + num(se["conf"], ".1f", " mm")),
               ("R50", num(se["r50"], ".1f", " mm")), (tr("Rayon moyen"), num(se["mrad"], ".1f", " mm")),
               (tr("Écart extrême"), num(se["extreme"], ".1f", " mm")), ("σ X / σ Y", f"{se['sx']:.1f} / {se['sy']:.1f}"),
               (tr("Point moyen X / Y"), f"{se['mx']:+.1f} / {se['my']:+.1f}"), (tr("Dérive / cercle"), _sig(se, True))]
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
        pages.text(p, rx + 150, dy + 100, 150, 30, "±" + num(se["conf"], ".1f", " mm"), 9, "regular", T.text, mono=True)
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
        heads = ("#", tr("Carton"), "ISSF", tr("Dist."), "", tr("Dir."), tr("Conf. algo"), tr("Origine"))
        offs = (0, 30, 92, 148, 238, 262, 318, 404)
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
            pages.text(p, hx + 30, ry, 60, 34, f"{a:.1f}", 9.5, "medium", T.ink, mono=True)
            pages.text(p, hx + 92, ry, 56, 34, f"{b:.1f}", 9, "regular", T.text, mono=True)
            pages.text(p, hx + 148, ry, 90, 34, f"{math.hypot(sx, sy):.1f} mm", 9, "regular", T.text, mono=True)
            pages.arrow_icon(p, QPointF(hx + 250, ry + 17), 12, sx, sy)
            pages.text(p, hx + 262, ry, 56, 34, scoring.clock(sx, sy), 9, "regular", T.text)
            conf = controle.algo_conf(r)
            low = conf is not None and not r["manuel"] and conf < controle.detection.SURE
            pages.text(p, hx + 318, ry, 80, 34, pct(conf) if conf is not None else NA, 9, "regular", T.bad if low else T.text, mono=True)
            origin = tr("Auto") if not r["manuel"] else tr("Corrigé") if r["conf_algo"] is not None else tr("Manuel")
            pages.text(p, hx + 404, ry, 110, 34, origin, 8.5, "regular", T.ink if r["manuel"] else T.muted)
            pages.hline(p, hx, ry + 33, w / 2 - 14, T.line, 1)
    return pages.Block(h, draw_)


GAP_CARD = 30


def build(store, sid, only=None, theme="print", mode="full", annex=True, options=None):
    """Construit le document paginé (pages.Doc). only : cartons retenus pour le groupement et le point moyen."""
    T.use(theme)
    opt = {**DEFAULT_OPTIONS, **(options or {})}                  # contenu du rapport personnalisable (F12)
    D = controle.collect(store, sid, only)
    s, st, cst, series = D["s"], D["st"], D["cst"], D["series"]
    ver = store.next_report_version(sid)
    did = doc_id(s)
    year = datetime.fromisoformat(s["debut"]).year
    meas, limits, user = controle.observations(D)
    blocks = []
    B = blocks.append

    def gated(key, start):
        """Retire du document ce qui a été écrit depuis `start` si l'option est désactivée."""
        if not opt.get(key, True):
            del blocks[start:]
    sub = tr("Séance du {date} · {dist:g} m · calibre {cal:g} mm · carton {side:g} mm",
             date=when(s["debut"], "%d/%m/%Y"), dist=s["distance"], cal=s["calibre"], side=s["cote"])

    # ---------- 01 synthèse ----------
    B(pages.title_block("MULTIPASS TARGET ANALYZER", f"V{__version__}", tr("Compte rendu de séance"), sub, did, long_date(s["debut"])))
    B(pages.kpi_row([(tr("Images"), str(D["imported"]), "", ""), (tr("Cartons détaillés"), str(len(D["used"])), "", ""),
                     (tr("Validation humaine"), pct(D["validated"] / D["imported"] if D["imported"] else None), "",
                      tr("{a} / {b} cartons validés", a=D["validated"], b=D["imported"]))], 18))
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
                         (tr("Cercle indicatif"), "±" + num(cst["conf"], ".1f"), "mm", tr("≈ 2σ/√n, approximation sans test formel")),
                         (tr("Inventaire"), f"{D['n']} / {D['expected']}", "", tr("relevés / attendus · écart {g} · {st}", g=f"{D['gap']:+d}" if D["gap"] else "0",
                                                                                    st=tr("à réconcilier") if D["gap"] else tr("complet"))),
                         (tr("Confiance algo."), pct(D["conf"]["mean"] if D["conf"] else None), "",
                          tr("détection automatique seule ({k} impacts)", k=D["conf"]["n"] if D["conf"] else 0))], 18))
        plot = draw.plot(cst_points(D), cst, 760, "carton", False, s["calibre"], s["cote"], extent=True)

        def chart(p, x, y, w):
            p.drawImage(QRectF(x, y, 430, 430), plot)
            cx = x + 540
            pages.text(p, cx, y, w - 540, 28, tr("Dérive du point moyen").upper(), 7.5, "medium", T.muted)
            pages.compass(p, QPointF(cx + 150, y + 170), 110, cst["mx"], cst["my"], cst["conf"])
            pages.text(p, cx, y + 320, w - 540, 40, f"{cst['derive']:.1f} mm · {cst['cadran']}", 11, "semibold", T.ink, Qt.AlignLeft, mono=True)
            verdict = (tr("Décalage hors du cercle indicatif : à confirmer sur davantage de tirs.") if cst["significative"]
                       else tr("Décalage dans le cercle indicatif : non distinguable du bruit d'échantillonnage.")) if cst["conf"] is not None else ND
            pages.text(p, cx, y + 362, w - 540, 90, verdict, 9, "regular", T.text, wrap=True, align=Qt.AlignLeft)
        B(pages.Block(460, chart))
        B(pages.caption(tr("Impacts, point moyen (croix), cercle indicatif (pointillé doré), R50 (bleu), cercle et ellipse englobants.")
                        + (" " + tr("Calcul sur {k} carton(s) sélectionné(s) sur {n}.", k=len(D["chosen"]), n=len(series)) if sel else "")))
        q = D["quality"]
        m0 = len(blocks)
        B(pages.gauges_block(tr("Qualité des photographies"), [(tr("Netteté"), q["nettete"]), (tr("Éclairage"), q["eclairage"]), (tr("Cadrage"), q["cadrage"])],
                             tr("Moyennes sur {k} image(s) ; indices relatifs sur 100, non métrologiques.", k=len(D["used"]))))
        gated("qualite", m0)


    def done():
        return pages.Doc(blocks, tr("Compte rendu de séance"), did, tr("Session {uid} · {date}", uid=s["uid"] or ND, date=when(s["debut"], "%d/%m/%Y")),
                         f"Multipass Target Analyzer v{__version__}")

    if mode == "short" and st:
        B(pages.section("02", tr("Résultats enregistrés"), False))
        rows = [(f"{card_id(c)} · {when(se['prise'], '%H:%M')}", se["carton"]["moy"], f"{se['derive']:.1f} mm")
                for se in series for c in [store.card(se["carton_id"])]]
        B(pages.bars_block(rows, 10.9, fmt="{:.2f}"))
        B(pages.caption(tr("Moyenne par plomb sur l'échelle du carton (0 à 10,9) ; à droite, dérive du point moyen du carton.")))
        B(pages.box(tr("Observation mesurée"), meas or [ND], T.ink))
        B(pages.section("03", tr("Statut des données et notes"), False))
        B(pages.kv_table(status_rows(D), 2))
        B(pages.box(tr("Limite méthodologique"), limits, T.muted))
        B(pages.subtitle(tr("Notes")))
        B(pages.para(s["notes"] or tr("Aucune note saisie.")))
        return done()

    # ---------- 02 analyse ----------
    if st:
        B(pages.section("02", tr("Analyse statistique")))
        m0 = len(blocks)
        B(pages.subtitle(tr("Matériel et conditions")))
        B(pages.kv_table(fiche_rows(store, s), 2))
        gated("fiche", m0)
        m0 = len(blocks)
        B(pages.subtitle(tr("Réglage et balistique")))
        B(pages.kv_table(ballistic_rows(cst, s), 2))
        B(pages.caption(tr("Correction géométrique à la distance de la séance, sans modèle de chute ; le sens indiqué ramène le point moyen sur le point visé.")))
        gated("balistique", m0)
        m0 = len(blocks)
        B(pages.subtitle(tr("Données")))
        g = cst["groupe"]
        el = g["ellipse"] if g else None
        B(pages.kv_table([(tr("Effectif"), str(cst["n"])), (tr("Point moyen X"), num(cst["mx"], "+.2f", " mm")),
                          (tr("Point moyen Y"), num(cst["my"], "+.2f", " mm")), (tr("Dérive"), num(cst["derive"], ".2f", " mm")),
                          (tr("Direction"), cst["cadran"]), (tr("Cercle indicatif"), "±" + num(cst["conf"], ".2f", " mm")),
                          (tr("Dérive par rapport au cercle"), _sig(cst)), (tr("σ X"), num(cst["sx"], ".2f", " mm")), (tr("σ Y"), num(cst["sy"], ".2f", " mm")),
                          ("R50 (CEP50)", num(cst["r50"], ".2f", " mm")), ("R95", num(cst["r95"], ".2f", " mm")),
                          (tr("Rayon moyen"), num(cst["mrad"], ".2f", " mm")), (tr("σ radial"), num(cst["sd_radial"], ".2f", " mm")),
                          (tr("Écart extrême"), num(cst["extreme"], ".2f", " mm")),
                          (tr("Score centré / actuel"), f"{cst['carton']['centre_dec']:.1f} / {cst['carton']['dec']:.1f}"),
                          (tr("Cercle englobant Ø"), num(g["cercle"]["d"], ".1f", " mm") if g else ND),
                          (tr("Surface du cercle"), num(g["cercle"]["aire"], ".0f", " mm²") if g else ND),
                          (tr("Ellipse D1 × D2"), f"{el['d1']:.1f} × {el['d2']:.1f} mm" if el else ND),
                          (tr("Angle de l'ellipse"), num(el["angle"], ".0f", "°") if el else ND),
                          (tr("Surface de l'ellipse"), num(el["aire"], ".0f", " mm²") if el else ND),
                          (tr("Impacts isolés"), str(len(cst["ecartes"])))], 2))
        gated("mesures", m0)
        B(pages.subtitle(tr("Résultat par carton")))
        rows = [(f"{card_id(store.card(se['carton_id']))} · {when(se['prise'], '%H:%M')}", se["carton"]["moy"],
                 f"{se['derive']:.1f} mm") for se in series]
        B(pages.bars_block(rows, 10.9, fmt="{:.2f}"))
        B(pages.caption(tr("Moyenne par plomb sur l'échelle du carton (0 à 10,9) ; à droite, dérive du point moyen du carton.")))
        B(pages.column_chart(st["carton"]["histo"], [str(v) for v in range(11)], tr("Répartition des valeurs (carton)"), 260))
        m0 = len(blocks)
        B(pages.subtitle(tr("Observations")))
        B(pages.box(tr("Observation mesurée"), meas or [ND], T.ink))
        B(pages.box(tr("Limite méthodologique"), limits, T.muted))
        B(pages.box(tr("Observation utilisateur"), user, T.text))
        tr_ = store.trend(sid)
        if tr_ and tr_["variation"] is not None:
            B(pages.box(tr("Repère d'évolution"), [tr("R50 des {k} dernières séances avec cette arme : {a:.1f} mm contre {b:.1f} mm avant ({v:+.0f} %). "
                                                    "Repère indicatif : peu de séances, conditions variables.", k=3, a=tr_["recent"], b=tr_["avant"],
                                                    v=100 * tr_["variation"])], T.muted))
        gated("observations", m0)

        # ---------- 03 détail ----------
        m3 = len(blocks)
        B(pages.section("03", tr("Détail des cartons"), False))
        n_shown = len(D["used"])
        B(pages.para(tr("{a} carton(s) importé(s), {b} détaillé(s), {c} exclu(s).", a=D["imported"], b=n_shown, c=len(D["excluded"]))))
        hidden = [x for x in D["used"] if not x["included"]]
        if D["excluded"] or hidden:
            rows = [(card_id(x["card"]), str(x["n"]), when(x["card"]["prise"], "%H:%M"),
                     tr("carton d'essai") if x["reason"] == "essai" else tr("aucun impact")) for x in D["excluded"]]
            heads_ = [tr("Identifiant"), "N°", tr("Heure"), tr("Statut"), tr("Motif d'exclusion")]
            rows = [r[:3] + (tr("exclu"),) + r[3:] for r in rows]
            rows += [(card_id(x["card"]), str(x["n"]), when(x["card"]["prise"], "%H:%M"), tr("exclu"), tr("exclu du groupement par l'utilisateur"))
                     for x in hidden]
            blocks += pages.table(heads_, rows, [1.2, .6, .8, .9, 3.0], mono_cols=(0, 1, 2))
        for x in D["items"]:
            if x["se"]:
                B(_card_block(D, x, x["se"], store))
        gated("detail", m3)
    # ---------- 04 journal ----------
    B(pages.section("04", tr("Journal de session"), False))
    B(pages.subtitle(tr("Métadonnées")))
    nval = D["validated"]
    B(pages.kv_table([(tr("Identifiant de session"), s["uid"] or ND), (tr("Identifiant du document"), did),
                      (tr("Création"), when(s["cree"]) if s["cree"] else ND), (tr("Dernière modification"), when(s["modifie"]) if s["modifie"] else ND),
                      (tr("Intervalle première → dernière photo"), interval_text(D)),
                      (tr("Moteur d'analyse"), f"{ENGINE} · v{__version__}"), (tr("Version du rapport"), f"v{ver}"),
                      (tr("Lieu"), s["lieu"] or ND),
                      (tr("Statut de validation"), tr("validée") if D["imported"] and nval == D["imported"] else tr("{a} / {b} cartons validés", a=nval, b=D["imported"]))], 1))
    B(pages.caption(tr("L'intervalle entre les photos n'est pas la durée de l'activité de tir.")))
    B(pages.subtitle(tr("Inventaire des impacts")))
    B(pages.kpi_row([(tr("Éléments attendus"), str(D["expected"]), "", ""), (tr("Éléments relevés"), str(D["n"]), "", ""),
                     (tr("Écart d'inventaire"), f"{D['gap']:+d}" if D["gap"] else "0", "", ""),
                     (tr("Statut"), tr("À réconcilier") if D["gap"] else tr("Complet"), "", "")], 18))
    B(pages.kv_table([(tr("Images importées"), str(D["imported"])), (tr("Images utilisées"), str(len(D["used"]))),
                      (tr("Images exclues"), str(len(D["excluded"]))), (tr("Taux de complétude"), pct(D["completeness"]) if D["completeness"] is not None and D["completeness"] <= 1 else NA),
                      (tr("Cartons validés"), f"{nval} / {D['imported']}"), (tr("Doublons possibles"), str(len(D["pairs"])))], 2))
    B(pages.subtitle(tr("Origine des données")))
    B(pages.kv_table([(tr("Impacts détectés automatiquement"), str(D["n"] - D["manual"])), (tr("Impacts saisis ou corrigés à la main"), str(D["manual"])),
                      (tr("Part saisie ou corrigée à la main"), pct(D["manual"] / D["n"] if D["n"] else None)),
                      (tr("Impacts automatiques sous le seuil"), str(D["low"]))], 2))
    B(pages.caption(tr("La confiance algorithmique mesure l'accord entre les passes de détection ; la validation humaine est une information distincte. "
                       "Une saisie manuelle n'entre pas dans la confiance moyenne du moteur.")))
    m0 = len(blocks)
    B(pages.subtitle(tr("Qualité de la reconnaissance")))
    cf = D["conf"]
    B(pages.kv_table([(tr("Confiance algorithmique médiane"), pct(cf["median"]) if cf else ND), (tr("Confiance algorithmique minimale"), pct(cf["min"]) if cf else ND),
                      (tr("Confiance algorithmique moyenne"), pct(cf["mean"]) if cf else ND), (tr("Écart-type de la confiance"), num(cf["std"] * 100, ".1f", " pts") if cf else ND)], 2))
    rows = [(card_id(x["card"]), num(x["quality"]["nettete"], ".0f"), num(x["quality"]["eclairage"], ".0f"), num(x["quality"]["cadrage"], ".0f"),
             num(x["rms"], ".2f", " mm"), tr("Validé") if x["card"]["valide"] else tr("À vérifier")) for x in D["items"]]
    blocks += pages.table([tr("Carton"), tr("Netteté"), tr("Éclairage"), tr("Cadrage"), tr("Calibrage"), tr("Statut")], rows,
                          [1, 1, 1, 1, 1.2, 1.2], [Qt.AlignLeft] + [Qt.AlignRight] * 4 + [Qt.AlignLeft], mono_cols=(0, 1, 2, 3, 4))
    B(pages.caption(tr("Netteté, éclairage et cadrage : indices relatifs de 0 à 100 calculés sur l'image redressée, non métrologiques.")))
    gated("qualite", m0)
    m0 = len(blocks)
    B(pages.subtitle(tr("Cohérence interne des calculs")))
    if D["checks"]:
        blocks += pages.table([tr("Contrôle"), tr("Valeurs"), ""], [(a, d, "✓" if ok else "✗") for a, ok, d in D["checks"]], [4.2, 1.2, .3],
                              [Qt.AlignLeft, Qt.AlignRight, Qt.AlignCenter], mono_cols=(1,))
    B(pages.caption(tr("Ces contrôles vérifient que les totaux sont cohérents entre eux ; ils ne garantissent pas la conformité des données sources. "
                       "Convention : « n.d. » = donnée absente ; « — » = sans objet ; « 0 » = zéro mesuré. Aucun arrondi ne masque un écart.")))
    B(pages.subtitle(tr("Conformité des données sources")))
    if D["anomalies"]:
        blocks += pages.table([tr("Carton"), tr("Constat")], [(str(n), t) for n, t in D["anomalies"]], [.6, 5], mono_cols=(0,))
    else:
        B(pages.para(tr("Aucune anomalie relevée.")))
    gated("controles", m0)
    m0 = len(blocks)
    B(pages.subtitle(tr("Journal des modifications")))
    if D["journal"]:
        rows = [(when(j["cree"]), f"C{j['carton_id']}", safe(j["nature"]), safe(j["avant"]) or NA, safe(j["apres"]) or NA, j["motif"] or NA, f"v{j['moteur']}")
                for j in D["journal"][-40:]]
        blocks += pages.table([tr("Date"), tr("Carton"), tr("Nature"), tr("Valeur originale"), tr("Valeur modifiée"), tr("Motif"), tr("Moteur")], rows,
                              [1.5, .7, 1.2, 1.5, 1.6, .7, .7], mono_cols=(0, 1, 3, 4, 6))
        if len(D["journal"]) > 40:
            B(pages.caption(tr("{n} modifications au total ; les 40 plus récentes sont listées (journal complet dans l'export JSON).", n=len(D["journal"]))))
    else:
        B(pages.para(tr("Aucune modification manuelle enregistrée.")))
    B(pages.caption(tr("Le journal commence à la version 1.2.0 : les modifications antérieures ne sont pas tracées.")))
    gated("modifications", m0)
    m0 = len(blocks)
    B(pages.subtitle(tr("Historique")))
    cal = D["calendar"]
    y, m = int(cal["month"][:4]), int(cal["month"][5:])
    from PySide6.QtCore import QLocale
    from . import i18n
    loc = QLocale(i18n.current)
    month_name = loc.monthName(m, QLocale.LongFormat).capitalize() + f" {y}"
    names = [loc.dayName(d, QLocale.NarrowFormat).upper() for d in range(1, 8)]
    B(pages.calendar_block(y, m, cal["days"], [(tr("Séances"), str(cal["sessions"])), (tr("Jours actifs"), str(cal["active"])),
                                                (tr("Données archivées"), str(cal["shots"]))], month_name, names))
    recent = [(ss, stt) for ss in store.sessions() for stt in [store.analyse(ss["id"])[0]] if stt]
    rows = [(when(ss["debut"], "%d/%m/%Y"), str(stt["n"]), str(stt["carton"]["total"]), f"{stt['carton']['moy']:.2f}", f"{stt['derive']:.1f}")
            for ss, stt in recent[:8]]
    blocks += pages.table([tr("Séance"), tr("Plombs"), tr("Total"), tr("Moyenne"), tr("Dérive (mm)")], rows, [1.4, 1, 1, 1, 1],
                          [Qt.AlignLeft] + [Qt.AlignRight] * 4, mono_cols=(0, 1, 2, 3, 4))
    old = [(f"v{r['version']}", when(r["cree"]), r["format"], r["moteur"], r["empreinte"])
           for r in store.q("SELECT * FROM rapport WHERE session_id=? ORDER BY version DESC", sid)]
    B(pages.subtitle(tr("Versions du rapport")))
    blocks += pages.table([tr("Version"), tr("Date"), tr("Format"), tr("Moteur"), tr("Empreinte")],
                          [(f"v{ver}", tr("en cours"), "", __version__, "")] + old, [.8, 1.6, .8, .8, 1.8], mono_cols=(0, 1, 2, 3, 4))
    gated("historique", m0)
    m0 = len(blocks)
    B(pages.subtitle(tr("Notes")))
    B(pages.para(s["notes"] or tr("Aucune note saisie.")))
    gated("notes", m0)

    # ---------- annexe (facultative : elle ne change pas d'une séance à l'autre) ----------
    if annex:
        B(pages.section("A", tr("Annexe méthodologique"), False))
        for head, body in methods():
            B(pages.subtitle(head))
            B(pages.para(body))
    return done()


def fiche_rows(store, s):
    """Matériel, munition, conditions et champs personnalisés ; une donnée non saisie reste « n.d. »."""
    def v(x, spec="", unit=""):
        return ND if x in (None, "") else (f"{x:{spec}}" if spec else str(x)) + unit
    rows = [(tr("Arme"), v(s["arme"])), (tr("Optique"), v(s["optique"])), (tr("Zérotage"), v(s["zerotage"])), (tr("Plomb"), v(s["plomb"])),
            (tr("Munition"), v(s["munition"])), (tr("Lot"), v(s["lot"])), (tr("Vent"), v(s["vent"])),
            (tr("Température"), v(s["temperature"], ".0f", " °C")), (tr("Luminosité"), v(s["lumiere"])), (tr("Ressenti"), v(s["ressenti"])),
            (tr("Coups cumulés avec cette arme"), str(store.weapon_total_until(s["id"])))]
    rows += [(n, v(val)) for n, val in store.champ_values(s["id"])]
    return rows


def ballistic_rows(cst, s):
    c = cst["corr"]
    unit = s["clic_unite"] or "MOA"
    way = lambda a, neg, pos: neg if a["mm"] < 0 else pos
    w, h = c["vent"], c["hauteur"]
    return [(tr("Dérive : sens"), way(w, tr("à gauche"), tr("à droite"))), (tr("Dérive : clics"), f"{abs(w['clics']):.1f}"),
            (tr("Dérive : MIL / MOA"), f"{abs(w['mil']):.2f} / {abs(w['moa']):.2f}"),
            (tr("Hauteur : sens"), way(h, tr("vers le bas"), tr("vers le haut"))), (tr("Hauteur : clics"), f"{abs(h['clics']):.1f}"),
            (tr("Hauteur : MIL / MOA"), f"{abs(h['mil']):.2f} / {abs(h['moa']):.2f}"),
            (tr("Valeur d'un clic"), f"{s['clic'] or ND} {unit}"), (tr("Distance"), f"{s['distance']:g} m"),
            (tr("Calibre"), f"{s['calibre']:g} mm"), (tr("Vitesse initiale"), ND if s["vitesse"] is None else f"{s['vitesse']:.0f} m/s"),
            (tr("Coefficient balistique"), ND if s["bc"] is None else f"{s['bc_modele'] or 'G1'} {s['bc']:.3f}"),
            (tr("Valeurs en mm"), f"{abs(w['mm']):.1f} / {abs(h['mm']):.1f}")]


def safe(text):
    """Traduit une valeur du journal si elle a une traduction, sinon la laisse telle quelle."""
    try:
        return tr(text)
    except KeyError:
        return text


def status_rows(D):
    return [(tr("Images importées / utilisées"), f"{D['imported']} / {len(D['used'])}"),
            (tr("Validation humaine"), pct(D["validated"] / D["imported"] if D["imported"] else None)),
            (tr("Impacts saisis ou corrigés à la main"), f"{D['manual']} ({pct(D['manual'] / D['n'] if D['n'] else None)})"),
            (tr("Inventaire relevés / attendus"), f"{D['n']} / {D['expected']} ({D['gap']:+d})" if D["gap"] else f"{D['n']} / {D['expected']}"),
            (tr("Anomalies relevées"), str(len(D["anomalies"]))),
            (tr("Cohérence interne des calculs"), f"{sum(ok for _, ok, _ in D['checks'])} / {len(D['checks'])}")]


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
        (tr("Détection et confiance"), tr("Les impacts sont détectés par plusieurs passes d'analyse d'image indépendantes ; la confiance algorithmique "
                                          "de 0 à 100 % mesure leur accord. Elle est distincte de la validation humaine : un impact déplacé ou ajouté à la main est "
                                          "marqué comme tel (origine « Corrigé » ou « Manuel »), n'entre pas dans la confiance moyenne du moteur, et sa confiance "
                                          "algorithmique d'origine est conservée lorsqu'elle existe.")),
        (tr("Calibrage"), tr("Chaque photo est redressée à partir des coins du carton, puis corrigée par un polynôme de degré 2 ; l'erreur résiduelle "
                             "du calibrage est indiquée par carton.")),
        (tr("Notation"), tr("Le plomb qui touche une ligne compte la zone supérieure. Les décimales se calculent entre les anneaux. "
                            "L'équivalent ISSF reporte les écarts mesurés à 10 m sur la cible ISSF ; c'est une estimation, non homologuée.")),
        (tr("Point moyen, dérive, R50"), tr("Le point moyen est la moyenne des positions ; la dérive est sa distance au centre. Le R50 est la médiane "
                                           "des distances au point moyen.")),
        (tr("Cercle indicatif"), tr("Rayon ≈ 2σ/√n, σ étant l'écart-type par axe : une approximation, pas un test statistique validé. Elle suppose des tirs "
                                    "indépendants et une dispersion proche d'une loi normale. Une dérive dans le cercle ne se distingue pas du bruit "
                                    "d'échantillonnage ; une dérive hors du cercle est un signal à confirmer, non une preuve.")),
        (tr("Groupement"), tr("Cercle englobant minimal (diamètre incluant le calibre) et ellipse d'aire minimale de Khachiyan, avec ses axes D1 et D2 "
                              "et son angle depuis l'horizontale.")),
        (tr("Indices d'image"), tr("Netteté (variance du laplacien), homogénéité d'éclairage (écart des médianes de 9 zones du papier) et cadrage "
                                   "(part du carton couverte par la photo) sont des repères relatifs de 0 à 100.")),
        (tr("Ce que ce rapport n'établit pas"), tr("Il décrit des mesures. Il n'attribue pas de cause aux écarts et ne prescrit aucun réglage.")),
    ]


def export_pdf(store, sid, path, only=None, mode="full", annex=True, options=None):
    """PDF vectoriel en thème impression ; enregistre une version du rapport dans la base."""
    doc = build(store, sid, only=only, theme="print", mode=mode, annex=annex, options=options)
    s = store.session(sid)
    doc.pdf(path, title=f"{tr('Compte rendu de séance')} {doc_id(s)}")
    store.log_report(sid, "pdf " + ("synthétique" if mode == "short" else "complet"), path)
    return len(doc)
