"""Compte rendu de séance (HTML affichable et exportable en PDF)."""
import html
from datetime import datetime

from PySide6.QtCore import QMarginsF, QPointF, QSizeF, Qt, QUrl
from PySide6.QtGui import QColor, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, QTextDocument

from . import doublons, draw, scoring, sheets, vision
from .i18n import tr


def when(iso, fmt="%d/%m/%Y %H:%M"):
    return datetime.fromisoformat(iso).strftime(fmt)


def card_image(store, card, caliber=4.5, st=None):
    """Carton redressé avec les impacts numérotés ; avec st : point moyen, cercle et ellipse englobants."""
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
    for i, r in enumerate(store.shots(card["id"]), 1):
        draw.shot_mark(p, at(r["x"], r["y"]), caliber / 2 * k, draw.AMBER if r["douteux"] else draw.GREEN, str(i))
    if st:
        m = at(st["mx"], st["my"])
        p.setPen(QPen(QColor(220, 38, 38), 7))
        p.drawLine(m + QPointF(-26, 0), m + QPointF(26, 0))
        p.drawLine(m + QPointF(0, -26), m + QPointF(0, 26))
    p.end()
    return img


def pic(doc, name, image, width):
    doc.addResource(QTextDocument.ImageResource, QUrl(name), image)
    return f"<p style='margin:0'><img src='{name}' width='{width}' height='{round(width * image.height() / image.width())}'></p>"


def build(store, sid, width=680, only=None):
    """Renvoie un QTextDocument."""
    s = store.session(sid)
    st, series, shots = store.analyse(sid)
    cards = store.cards(sid)
    num = {c_["id"]: n for n, c_ in enumerate(cards, 1)}
    chosen = [x for x in series if only is None or x["carton_id"] in only]
    cshots = [p_ for x in chosen for p_ in x["points"]]
    cst = scoring.stats(cshots, s["calibre"], s["distance"], s["cote"]) if cshots else None
    doc = QTextDocument()
    fmt = doc.rootFrame().frameFormat()
    fmt.setBackground(QColor("#f3f4f6"))
    doc.rootFrame().setFrameFormat(fmt)
    e = html.escape
    out = []
    img = lambda name, image: out.append(pic(doc, name, image, width))
    gap = "<p style='margin:0; font-size:6pt'>&nbsp;</p>"

    date = when(s["debut"], "%d/%m/%Y")
    lines = [" · ".join(x for x in (s["titre"], f"{s['arme']} {s['plomb']}".strip(), f"{s['distance']:g} m",
                                    tr("carton de {side:g} mm · calibre {cal:g} mm", side=s["cote"], cal=s["calibre"])) if x)]
    if cards:
        lines.append(tr("{n} carton(s), de {a} à {b} (heures des photos)", n=len(cards), a=when(cards[0]["prise"], "%H:%M"),
                        b=when(cards[-1]["prise"], "%H:%M")))
    big = [(tr("Total"), f"{st['carton']['total']} / {10 * st['n']}"), (tr("Moyenne"), f"{st['carton']['moy']:.2f}"),
           (tr("Plombs"), str(st["n"]))] if st else []
    img("banner", sheets.banner(tr("Compte rendu de tir — {date}", date=date), lines, big))
    out.append(gap)

    pending = sum(not c_["valide"] for c_ in cards)
    if pending:
        out.append(sheets.callout([f"<b>{tr('Provisoire : {n} carton(s) non validé(s).', n=pending)}</b>"], "warn"))
    twins, seen = doublons.find(store), set()
    for n, c_ in enumerate(cards, 1):
        for hit in twins.get(c_["id"], []):
            pair = frozenset((c_["id"], hit["autre"]))
            if pair not in seen:
                seen.add(pair)
                out.append(sheets.callout([f"<b>{e(tr('Carton {n} — {what}.', n=n, what=doublons.describe(store, hit)))}</b>"], "bad"))
    marks = [r for c_ in cards for r in store.shots(c_["id"])]
    auto = [r["confiance"] for r in marks if r["confiance"] is not None]
    if auto:
        out.append(sheets.callout([tr("Détection multipasse : {auto} impact(s) automatique(s), confiance moyenne {mean:.0%}, {check} à "
                                      "vérifier ; {manual} sans note (saisie manuelle).", auto=len(auto), mean=sum(auto) / len(auto),
                                      check=sum(r["douteux"] for r in marks), manual=len(marks) - len(auto))], "info"))
    if any(c_["source_date"] != "photo" for c_ in cards):
        out.append(sheets.callout([tr("Certaines heures viennent de la date du fichier, pas de la prise de vue.")], "warn"))
    if not st:
        out.append(sheets.callout([tr("Aucun impact compté.")], "info") if cards else sheets.callout([tr("Séance vide.")], "info"))
        return doc_html(doc, out)

    c_, i_ = st["carton"], st["issf"]
    n_ = st["n"]
    img("results", sheets.results(tr("Résultat"), [
        (tr("Carton"), c_["moy"], [(tr("Total"), c_["total"], f"/ {10 * n_}"), (tr("Décimal"), f"{c_['dec']:.1f}", f"/ {10.9 * n_:.0f}"),
                                   (tr("Moyenne"), f"{c_['moy']:.2f}", "/ 10.9"), (tr("Dix"), c_["dix"], f"{c_['dix'] / n_:.0%}")]),
        (tr("Équivalent ISSF 10 m"), i_["moy"], [(tr("Total"), i_["total"], f"/ {10 * n_}"), (tr("Décimal"), f"{i_['dec']:.1f}", f"/ {10.9 * n_:.0f}"),
                                                 (tr("Moyenne"), f"{i_['moy']:.2f}", "/ 10.9"), (tr("Mouches"), i_["mouches"], f"{i_['mouches'] / n_:.0%}")])]))
    out.append(gap)
    if len(series) > 1:
        labels = [f"{num[x['carton_id']]}\n{when(x['prise'], '%H:%M')}" for x in series]
        img("series", sheets.series(tr("Séries (une par carton)"), labels, [x["carton"]["moy"] for x in series],
                                    [x["derive"] for x in series], tr("Moyenne par plomb, carton après carton"),
                                    tr("Dérive (mm), carton après carton")))
        out.append(gap)
    if not cst:
        img("cumulh", sheets.section(tr("Groupement et dérive")))
        out.append(sheets.callout([tr("Aucun carton sélectionné.")], "info"))
    else:
        title = tr("Groupement et dérive")
        if len(chosen) < len(series):
            title += " — " + tr("Cartons cumulés : {list}", list=", ".join(str(num[x["carton_id"]]) for x in chosen))
        plot = draw.plot(cshots, cst, size=840, caliber=s["calibre"], side=s["cote"], extent=True)
        img("cumul", sheets.cumul_page(title, plot, cst))
        out.append(f"<p style='color:#6b7280; font-size:8pt'><i>{e(tr('Croix rouge : point moyen. Cercle bleu : la moitié des plombs (R50). Cercle vert : plus petit cercle contenant tous les plombs. Ellipse violette : plus petite ellipse les contenant tous (angle depuis l’horizontale, vers le haut). Les dimensions incluent le diamètre du plomb.'))}</i></p>")
    out.append(gap)
    img("detailh", sheets.section(tr("Détail par carton")))
    for se in series:
        n = num[se["carton_id"]]
        card = store.card(se["carton_id"])
        photo = card_image(store, card, s["calibre"], se)
        img(f"card{card['id']}", sheets.card_page(photo, se, s, n, when(se["prise"], "%H:%M"), None))
        out.append(sheets.callout([f"• {e(a)}" for a in scoring.advice(se, [se])], "info"))
    img("histo", sheets.histogram(tr("Répartition des valeurs (carton)"), c_["histo"]))
    out.append(gap)
    out.append(f"<p style='margin:0; font-size:15pt; font-weight:bold; color:#14213d'>{tr('Analyse')}</p>")
    out.append(sheets.callout([f"• {e(a)}" for a in scoring.advice(st, series)], "info"))
    if s["notes"]:
        out.append(f"<p style='margin:0; font-size:15pt; font-weight:bold; color:#14213d'>{tr('Notes')}</p>")
        out.append(sheets.callout([e(s["notes"])], "info"))
    return doc_html(doc, out)


def doc_html(doc, out):
    doc.setHtml("<body style='background-color:#f3f4f6; color:#1f2937'>" + "".join(out) + "</body>")
    return doc


def export_pdf(store, sid, path, only=None):
    w = QPdfWriter(str(path))
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Millimeter)
    w.setResolution(96)
    doc = build(store, sid, only=only)
    doc.setPageSize(QSizeF(w.width(), w.height()))
    doc.print_(w)
