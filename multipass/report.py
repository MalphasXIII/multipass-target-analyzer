"""Compte rendu de séance (HTML affichable et exportable en PDF)."""
import html
import math
from datetime import datetime

from PySide6.QtCore import QMarginsF, QPointF, QSizeF, Qt, QUrl
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument

from . import doublons, draw, scoring, vision
from .i18n import tr


ARROWS = "↑↗→↘↓↙←↖"


def arrow(x, y):
    """Flèche de la direction du plomb par rapport au centre (haut de la cible = ↑)."""
    if math.hypot(x, y) < 0.05:
        return "•"
    return ARROWS[round((math.degrees(math.atan2(x, y)) % 360) / 45) % 8]


def when(iso, fmt="%d/%m/%Y %H:%M"):
    return datetime.fromisoformat(iso).strftime(fmt)


def card_image(store, card, caliber=4.5):
    k = vision.S / store.scale(card["id"])          # pixels par mm réel
    img = QImage(str(store.root / card["image"])).convertToFormat(QImage.Format_ARGB32)
    if img.width() != vision.N:                      # carton archivé : remis à l'échelle
        img = img.scaled(vision.N, vision.N, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    for i, r in enumerate(store.shots(card["id"]), 1):
        pos = QPointF(vision.C + r["x"] * k, vision.C - r["y"] * k)
        draw.shot_mark(p, pos, caliber / 2 * k, draw.AMBER if r["douteux"] else draw.GREEN, str(i))
    p.end()
    return img


def build(store, sid, width=680, only=None):
    """Renvoie un QTextDocument."""
    s = store.session(sid)
    st, series, shots = store.analyse(sid)
    cards = store.cards(sid)
    num = {c_["id"]: n for n, c_ in enumerate(cards, 1)}
    chosen = [x for x in series if only is None or x["carton_id"] in only]
    cshots = [p for x in chosen for p in x["points"]]
    cst = scoring.stats(cshots, s["calibre"], s["distance"], s["cote"]) if cshots else None
    doc = QTextDocument()

    def res(name, image):
        doc.addResource(QTextDocument.ImageResource, QUrl(name), image)
        return name

    e = html.escape
    out = [f"<h1>{tr('Compte rendu de tir — {date}', date=when(s['debut'], '%d/%m/%Y'))}</h1>",
           f"<p>{e(s['titre']) + ' · ' if s['titre'] else ''}{e(s['arme'])} {e(s['plomb'])} · {s['distance']:g} m · {tr('carton de {side:g} mm · calibre {cal:g} mm', side=s['cote'], cal=s['calibre'])}"
           f"<br>{tr('{n} carton(s), de {a} à {b} (heures des photos)', n=len(cards), a=when(cards[0]['prise'], '%H:%M'), b=when(cards[-1]['prise'], '%H:%M'))}</p>"
           if cards else f"<p>{tr('Séance vide.')}</p>"]
    pending = sum(not c["valide"] for c in cards)
    if pending:
        out.append(f"<p style='color:#b45309'><b>{tr('Provisoire : {n} carton(s) non validé(s).', n=pending)}</b></p>")
    twins = doublons.find(store)
    seen = set()
    for n, c in enumerate(cards, 1):
        for hit in twins.get(c["id"], []):
            pair = frozenset((c["id"], hit["autre"]))
            if pair not in seen:
                seen.add(pair)
                out.append(f"<p style='color:#b91c1c'><b>{e(tr('Carton {n} — {what}.', n=n, what=doublons.describe(store, hit)))}</b></p>")
    marks = [r for c in cards for r in store.shots(c["id"])]
    auto = [r["confiance"] for r in marks if r["confiance"] is not None]
    if auto:
        out.append("<p>" + tr("Détection multipasse : {auto} impact(s) automatique(s), confiance moyenne {mean:.0%}, {check} à "
                            "vérifier ; {manual} sans note (saisie manuelle).", auto=len(auto), mean=sum(auto) / len(auto),
                            check=sum(r["douteux"] for r in marks), manual=len(marks) - len(auto)) + "</p>")
    if any(c["source_date"] != "photo" for c in cards):
        out.append(f"<p style='color:#b45309'>{tr('Certaines heures viennent de la date du fichier, pas de la prise de vue.')}</p>")
    if not st:
        doc.setHtml("".join(out) + f"<p>{tr('Aucun impact compté.')}</p>")
        return doc
    table = "<table border='1' cellspacing='0' cellpadding='4' width='100%'>"

    def row(cells, tag="td"):
        return "<tr>" + "".join(f"<{tag} align='center'>{c}</{tag}>" for c in cells) + "</tr>"

    c, i = st["carton"], st["issf"]
    out += [f"<h2>{tr('Résultat')}</h2>", table,
            row(["", tr("Total"), tr("Décimal"), tr("Moyenne"), "10", tr("Mouches")], "th"),
            row([tr("Carton"), f"{c['total']} / {10 * st['n']}", f"{c['dec']:.1f}", f"{c['moy']:.2f}", c["dix"], "–"]),
            row([tr("Équivalent ISSF 10 m"), f"{i['total']} / {10 * st['n']}", f"{i['dec']:.1f}", f"{i['moy']:.2f}", i["dix"], i["mouches"]]),
            "</table>",
            f"<h2>{tr('Séries (une par carton)')}</h2>", table,
            row([tr("N°"), tr("Heure"), tr("Plombs : valeurs ISSF décimales"), tr("Carton"), "ISSF", tr("ISSF déc."), tr("Cumul")], "th")]
    total = 0
    for n, se in enumerate(series, 1):
        total += se["issf"]["total"]
        values = " ".join(f"{scoring.score(x, y, 'issf', s['calibre'], s['distance'], s['cote'])[1]:.1f}" for x, y in se["points"])
        out.append(row([n, when(se["prise"], "%H:%M"), values, se["carton"]["total"], se["issf"]["total"],
                        f"{se['issf']['dec']:.1f}", total]))
    def drift_rows(t):
        return [table, row([tr("Point moyen X"), tr("Point moyen Y"), tr("Dérive"), tr("Rayon moyen"), "R50", tr("Écart extrême"),
                            "σ X / σ Y"], "th"),
                row([f"{t['mx']:+.1f} mm", f"{t['my']:+.1f} mm", tr("{drift:.1f} mm à {clock}", drift=t["derive"], clock=t["cadran"]),
                     f"{t['mrad']:.1f} mm", f"{t['r50']:.1f} mm", f"{t['extreme']:.1f} mm", f"{t['sx']:.1f} / {t['sy']:.1f}"]),
                "</table>"]

    def group_rows(t):
        g = t["groupe"]
        if not g:
            return []
        el = g["ellipse"]
        dash = "–"
        return [table, row([tr("Cercle englobant Ø"), tr("Surface du cercle"), tr("Ellipse D1 × D2"), tr("Angle de l'ellipse"),
                            tr("Surface de l'ellipse")], "th"),
                row([f"{g['cercle']['d']:.1f} mm", f"{g['cercle']['aire']:.0f} mm²",
                     f"{el['d1']:.1f} × {el['d2']:.1f} mm" if el else dash, f"{el['angle']:.0f}°" if el else dash,
                     f"{el['aire']:.0f} mm²" if el else dash]), "</table>"]

    out += ["</table>", f"<h2 style='page-break-before:always'>{tr('Groupement et dérive')}</h2>"]
    if not cst:
        out.append(f"<p>{tr('Aucun carton sélectionné.')}</p>")
    else:
        if len(chosen) < len(series):
            out.append("<p>" + tr("Cartons cumulés : {list}", list=", ".join(str(num[x["carton_id"]]) for x in chosen)) + "</p>")
        out += [f"<p><img src='{res('plot', draw.plot(cshots, cst, caliber=s['calibre'], side=s['cote'], extent=True))}' "
                f"width='460' height='460'><br><i>{tr('Croix rouge : point moyen. Cercle bleu : la moitié des plombs (R50). Cercle vert : plus petit cercle contenant tous les plombs. Ellipse violette : plus petite ellipse les contenant tous (angle depuis l’horizontale, vers le haut). Les dimensions incluent le diamètre du plomb.')}</i></p>"]
        out += drift_rows(cst) + ["<br>"] + group_rows(cst)
    out += [f"<h2 style='page-break-before:always'>{tr('Détail par carton')}</h2>"]
    for se in series:
        n = num[se["carton_id"]]
        out += [f"<h3>{tr('Carton')} {n} — {when(se['prise'], '%H:%M')}</h3>"] + drift_rows(se) + ["<br>"] + group_rows(se)
        out += ["<ul>"] + [f"<li>{e(a)}</li>" for a in scoring.advice(se, [se])] + ["</ul>", table,
                row(["#", tr("Carton"), "ISSF", tr("Direction"), tr("Distance au centre")], "th")]
        for k_, (x, y) in enumerate(se["points"], 1):
            out.append(row([k_, f"{scoring.score(x, y, 'carton', s['calibre'], s['distance'], s['cote'])[1]:.1f}",
                            f"{scoring.score(x, y, 'issf', s['calibre'], s['distance'], s['cote'])[1]:.1f}",
                            f"{arrow(x, y)} {scoring.clock(x, y)}", f"{math.hypot(x, y):.1f} mm"]))
        out.append("</table>")
    out += [f"<h2>{tr('Analyse')}</h2><ul>"] + [f"<li>{e(a)}</li>" for a in scoring.advice(st, series)] + ["</ul>"]
    out += [f"<h2>{tr('Répartition des valeurs (carton)')}</h2>", table,
            row(["0"] + [str(v) for v in range(1, 11)], "th"), row(c["histo"]), "</table>"]
    if len(series) > 1:
        labels = [str(n) for n in range(1, len(series) + 1)]
        a = draw.line_chart(tr("Moyenne par plomb, carton après carton"), labels, [x["carton"]["moy"] for x in series])
        b = draw.line_chart(tr("Dérive (mm), carton après carton"), labels, [x["derive"] for x in series])
        out.append(f"<p><img src='{res('a', a)}' width='{width}' height='{width * 240 // 900}'><br>"
                   f"<img src='{res('b', b)}' width='{width}' height='{width * 240 // 900}'></p>")
    if s["notes"]:
        out.append(f"<h2>{tr('Notes')}</h2><p>{e(s['notes'])}</p>")
    out.append(f"<h2>{tr('Cartons')}</h2><table cellpadding='4'>")
    thumbs = [(c_, card_image(store, c_, s["calibre"]).scaled(600, 600, Qt.KeepAspectRatio, Qt.SmoothTransformation)) for c_ in cards]
    for k in range(0, len(thumbs), 2):
        out.append("<tr>" + "".join(
            f"<td><img src='{res('c%d' % c_['id'], im)}' width='320' height='320'><br>"
            f"{tr('Carton')} {k + j + 1} — {when(c_['prise'], '%H:%M')}{tr(' (essai)') if c_['essai'] else ''}</td>"
            for j, (c_, im) in enumerate(thumbs[k:k + 2])) + "</tr>")
    out.append("</table>")
    doc.setHtml("".join(out))
    return doc


def export_pdf(store, sid, path, only=None):
    w = QPdfWriter(str(path))
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Millimeter)
    w.setResolution(96)
    doc = build(store, sid, only=only)
    doc.setPageSize(QSizeF(w.width(), w.height()))
    doc.print_(w)
