"""Compte rendu de séance (HTML affichable et exportable en PDF)."""
import html
from datetime import datetime

from PySide6.QtCore import QMarginsF, QPointF, QSizeF, Qt, QUrl
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument

from . import doublons, draw, scoring, vision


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


def build(store, sid, width=680):
    """Renvoie un QTextDocument."""
    s = store.session(sid)
    st, series, shots = store.analyse(sid)
    cards = store.cards(sid)
    doc = QTextDocument()

    def res(name, image):
        doc.addResource(QTextDocument.ImageResource, QUrl(name), image)
        return name

    e = html.escape
    out = [f"<h1>Compte rendu de tir — {when(s['debut'], '%d/%m/%Y')}</h1>",
           f"<p>{e(s['titre']) + ' · ' if s['titre'] else ''}{e(s['arme'])} {e(s['plomb'])} · {s['distance']:g} m · carton de {s['cote']:g} mm · calibre {s['calibre']:g} mm"
           f"<br>{len(cards)} carton(s), de {when(cards[0]['prise'], '%H:%M')} à {when(cards[-1]['prise'], '%H:%M')} "
           f"(heures des photos)</p>" if cards else "<p>Séance vide.</p>"]
    pending = sum(not c["valide"] for c in cards)
    if pending:
        out.append(f"<p style='color:#b45309'><b>Provisoire : {pending} carton(s) non validé(s).</b></p>")
    twins = doublons.find(store)
    seen = set()
    for n, c in enumerate(cards, 1):
        for hit in twins.get(c["id"], []):
            pair = frozenset((c["id"], hit["autre"]))
            if pair not in seen:
                seen.add(pair)
                out.append(f"<p style='color:#b91c1c'><b>Carton {n} — {e(doublons.describe(store, hit))}.</b></p>")
    marks = [r for c in cards for r in store.shots(c["id"])]
    auto = [r["confiance"] for r in marks if r["confiance"] is not None]
    if auto:
        out.append(f"<p>Détection multipasse : {len(auto)} impact(s) automatique(s), confiance moyenne "
                   f"{sum(auto) / len(auto):.0%}, {sum(r['douteux'] for r in marks)} à vérifier ; "
                   f"{len(marks) - len(auto)} sans note (saisie manuelle).</p>")
    if any(c["source_date"] != "photo" for c in cards):
        out.append("<p style='color:#b45309'>Certaines heures viennent de la date du fichier, pas de la prise de vue.</p>")
    if not st:
        doc.setHtml("".join(out) + "<p>Aucun impact compté.</p>")
        return doc
    table = "<table border='1' cellspacing='0' cellpadding='4' width='100%'>"

    def row(cells, tag="td"):
        return "<tr>" + "".join(f"<{tag} align='center'>{c}</{tag}>" for c in cells) + "</tr>"

    c, i = st["carton"], st["issf"]
    out += ["<h2>Résultat</h2>", table,
            row(["", "Total", "Décimal", "Moyenne", "10", "Mouches"], "th"),
            row(["Carton", f"{c['total']} / {10 * st['n']}", f"{c['dec']:.1f}", f"{c['moy']:.2f}", c["dix"], "–"]),
            row(["Équivalent ISSF 10 m", f"{i['total']} / {10 * st['n']}", f"{i['dec']:.1f}", f"{i['moy']:.2f}", i["dix"], i["mouches"]]),
            "</table>",
            "<h2>Séries (une par carton)</h2>", table,
            row(["N°", "Heure", "Plombs : valeurs ISSF décimales", "Carton", "ISSF", "ISSF déc.", "Cumul"], "th")]
    total = 0
    for n, se in enumerate(series, 1):
        total += se["issf"]["total"]
        values = " ".join(f"{scoring.score(x, y, 'issf', s['calibre'], s['distance'], s['cote'])[1]:.1f}" for x, y in se["points"])
        out.append(row([n, when(se["prise"], "%H:%M"), values, se["carton"]["total"], se["issf"]["total"],
                        f"{se['issf']['dec']:.1f}", total]))
    out += ["</table>", "<h2 style='page-break-before:always'>Groupement et dérive</h2>",
            f"<p><img src='{res('plot', draw.plot(shots, st, caliber=s['calibre'], side=s['cote']))}' width='460' height='460'><br>"
            "<i>Croix rouge : point moyen. Cercle bleu : la moitié des plombs (R50).</i></p>", table,
            row(["Point moyen X", "Point moyen Y", "Dérive", "Rayon moyen", "R50", "Écart extrême", "σ X / σ Y"], "th"),
            row([f"{st['mx']:+.1f} mm", f"{st['my']:+.1f} mm", f"{st['derive']:.1f} mm à {st['cadran']}",
                 f"{st['mrad']:.1f} mm", f"{st['r50']:.1f} mm", f"{st['extreme']:.1f} mm",
                 f"{st['sx']:.1f} / {st['sy']:.1f}"]), "</table>"]
    out += ["<h2>Analyse</h2><ul>"] + [f"<li>{e(a)}</li>" for a in scoring.advice(st, series)] + ["</ul>"]
    out += ["<h2>Répartition des valeurs (carton)</h2>", table,
            row(["0"] + [str(v) for v in range(1, 11)], "th"), row(c["histo"]), "</table>"]
    if len(series) > 1:
        labels = [str(n) for n in range(1, len(series) + 1)]
        a = draw.line_chart("Moyenne par plomb, carton après carton", labels, [x["carton"]["moy"] for x in series])
        b = draw.line_chart("Dérive (mm), carton après carton", labels, [x["derive"] for x in series])
        out.append(f"<p><img src='{res('a', a)}' width='{width}' height='{width * 240 // 900}'><br>"
                   f"<img src='{res('b', b)}' width='{width}' height='{width * 240 // 900}'></p>")
    if s["notes"]:
        out.append(f"<h2>Notes</h2><p>{e(s['notes'])}</p>")
    out.append("<h2>Cartons</h2><table cellpadding='4'>")
    thumbs = [(c_, card_image(store, c_, s["calibre"]).scaled(600, 600, Qt.KeepAspectRatio, Qt.SmoothTransformation)) for c_ in cards]
    for k in range(0, len(thumbs), 2):
        out.append("<tr>" + "".join(
            f"<td><img src='{res('c%d' % c_['id'], im)}' width='320' height='320'><br>"
            f"Carton {k + j + 1} — {when(c_['prise'], '%H:%M')}{' (essai)' if c_['essai'] else ''}</td>"
            for j, (c_, im) in enumerate(thumbs[k:k + 2])) + "</tr>")
    out.append("</table>")
    doc.setHtml("".join(out))
    return doc


def export_pdf(store, sid, path):
    w = QPdfWriter(str(path))
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Millimeter)
    w.setResolution(96)
    doc = build(store, sid)
    doc.setPageSize(QSizeF(w.width(), w.height()))
    doc.print_(w)
