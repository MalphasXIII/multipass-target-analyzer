"""Carton synthétique vu de travers : calibrage, détection, édition, export."""
import math
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from multipass import adjust, detection, doublons, report, scoring, vision

SHOTS = [(0, 3), (12, 14), (-18, 6), (8, -25), (-35, -20), (30, 33), (-9, -11), (22, -4)]   # mm, y vers le haut


def synthetic_photo(path, corners=((60, 30), (1450, 0), (1500, 1500), (0, 1440)), shots=SHOTS):
    s, c = 8, vision.C
    img = np.full((vision.N, vision.N), 222, np.uint8)
    cv2.circle(img, (int(c), int(c)), round(vision.BLACK * s), 28, -1, cv2.LINE_AA)
    for v in range(1, 11):
        r = vision.ring_radius(v)
        if v != 7:
            cv2.circle(img, (int(c), int(c)), round(r * s), 225 if r < vision.BLACK else 25, 6, cv2.LINE_AA)
    for d in range(1, 9):
        for i, (x, y) in enumerate(vision.digit_positions(d)):
            (w, h), _ = cv2.getTextSize(str(d), cv2.FONT_HERSHEY_SIMPLEX, .9, 2)
            cv2.putText(img, str(d), (x - w // 2, y + h // 2), cv2.FONT_HERSHEY_SIMPLEX, .9,
                        225 if d >= 7 else 25, 2, cv2.LINE_AA)
    for x, y in shots:
        cv2.circle(img, (int(c + x * s), int(c - y * s)), round(2.25 * s), 135, -1, cv2.LINE_AA)
    big = np.full((1500, 1500), 235, np.uint8)
    big[190:190 + vision.N, 190:190 + vision.N] = img
    src = np.float32([[0, 0], [1500, 0], [1500, 1500], [0, 1500]])
    dst = np.float32(corners)          # prise de vue inclinée
    out = cv2.warpPerspective(big, cv2.getPerspectiveTransform(src, dst), (1500, 1500), borderValue=235)
    cv2.imwrite(str(path), cv2.cvtColor(out, cv2.COLOR_GRAY2BGR))


def main():
    tmp = Path(tempfile.mkdtemp())
    os.environ["MULTIPASS_HOME"] = str(tmp / "base")
    app = QApplication.instance() or QApplication([])
    from multipass.app import Window
    from multipass.store import Store

    photo = tmp / "carton.png"
    synthetic_photo(photo)
    # la sélection n'invente rien sous le plancher et ne dépasse pas le nombre de plombs
    fake = [(.9, 0, 0), (.85, 1, 0), (.3, 20, 0), (.05, 40, 0)]
    assert [p for _, _, p in detection.select(fake, 10)] == [.9, .3]
    assert [p for _, _, p in detection.select(fake, 1)] == [.9]
    store = Store()
    window = Window(store)
    window.show()
    window.do_import([str(photo)])
    app.processEvents()

    found = [(r["x"], r["y"]) for r in store.shots(window.cid)]
    errors = [min(np.hypot(x - a, y - b) for a, b in found) for x, y in SHOTS]
    print(f"{len(found)} impacts trouvés sur {len(SHOTS)}, erreur max {max(errors):.2f} mm")
    assert len(found) == len(SHOTS) and max(errors) < 0.8
    conf = [r["confiance"] for r in store.shots(window.cid)]
    print("confiance :", " ".join(f"{c:.0%}" for c in conf))
    assert all(0 < c <= 1 for c in conf)
    sid0 = store.shots(window.cid)[0]["id"]
    store.move_shot(window.cid, sid0, 1.0, 1.0)
    new = store.add_shot(window.cid, 2.0, 2.0)
    byid = {r["id"]: r for r in store.shots(window.cid)}
    assert byid[sid0]["confiance"] == 1.0 and byid[sid0]["manuel"]
    assert byid[new]["confiance"] == 1.0 and byid[new]["manuel"]
    assert not any(r["manuel"] for i, r in byid.items() if i not in (sid0, new))
    assert byid[sid0]["conf_algo"] is not None and byid[new]["conf_algo"] is None     # la confiance du moteur est conservée
    kinds = [j["nature"] for j in store.q("SELECT nature FROM journal WHERE session_id=?", store.card(window.cid)["session_id"])]
    assert "déplacement" in kinds and "ajout" in kinds, kinds
    store.delete_shot(new)
    store.restore(window.cid, store.snapshot(window.cid))

    canvas, n = window.canvas, len(found)
    canvas.mode = "add"
    target = canvas.to_screen(-40, 40).toPoint()
    QTest.mouseClick(canvas, Qt.LeftButton, pos=target)
    assert len(store.shots(window.cid)) == n + 1
    QTest.keyClick(canvas, Qt.Key_Right, Qt.ShiftModifier)
    assert abs(store.shots(window.cid)[-1]["x"] + 39) < 0.6
    canvas.mode = "move"
    start = store.shots(window.cid)[-1]
    QTest.mousePress(canvas, Qt.LeftButton, pos=canvas.to_screen(start["x"], start["y"]).toPoint())
    QTest.mouseMove(canvas, canvas.to_screen(40, 40).toPoint())
    QTest.mouseRelease(canvas, Qt.LeftButton, pos=canvas.to_screen(40, 40).toPoint())
    assert abs(store.shots(window.cid)[-1]["x"] - 40) < 0.6
    canvas.mode = "del"
    QTest.mouseClick(canvas, Qt.LeftButton, pos=canvas.to_screen(40, 40).toPoint())
    assert len(store.shots(window.cid)) == n
    canvas.undo()
    assert len(store.shots(window.cid)) == n + 1
    canvas.undo()

    # réglages d'affichage : ils changent l'image montrée, pas les données
    table = adjust.lut(30, 100, 200)
    assert table[30] == 0 and table[200] == 255 and abs(int(table[100]) - 128) <= 1
    shots_before, shown = store.shots(window.cid), canvas.pix.toImage()
    window.auto_levels()
    black, _, white = window.histogram.levels
    assert black > 0 and white < 255
    for name in adjust.RENDERS:
        window.render.setCurrentText(name)
        app.processEvents()
    assert canvas.pix.toImage() != shown and store.shots(window.cid) == shots_before
    canvas.zoom_by(3)
    start = (canvas.offset.x(), canvas.offset.y())
    QTest.mousePress(canvas, Qt.MiddleButton, pos=canvas.rect().center())
    QTest.mouseMove(canvas, canvas.rect().center() + canvas.rect().center() / 4)
    QTest.mouseRelease(canvas, Qt.MiddleButton, pos=canvas.rect().center() + canvas.rect().center() / 4)
    assert canvas.zoom == 3 and (canvas.offset.x(), canvas.offset.y()) != start
    window.reset_display()
    assert canvas.zoom == 1 and canvas.pix.toImage() == shown

    # le côté du carton met tout à l'échelle
    before = store.shots(window.cid)[0]["x"]
    store.set("session", window.sid, "cote", 280)
    assert abs(store.shots(window.cid)[0]["x"] - 2 * before) < 1e-6
    assert abs(scoring.radius("carton", 1, 280) - 2 * scoring.radius("carton", 1, 140)) < 1e-9
    store.set("session", window.sid, "cote", 140)

    pts = lambda: sorted((round(r["x"], 3), round(r["y"], 3)) for r in store.shots(window.cid))
    a = pts()
    for _ in range(4):
        window.rotate()
    assert pts() == a
    store.redetect(window.cid)
    assert len(store.shots(window.cid)) == len(SHOTS)
    report.export_pdf(store, window.sid, tmp / "rapport.pdf")
    store.export_csv(tmp / "tirs.csv")
    store.backup(tmp / "sauvegarde.zip")
    for i in range(4):
        window.tabs.setCurrentIndex(i)
        app.processEvents()
    assert (tmp / "rapport.pdf").stat().st_size > 5000

    # seconde photo du même carton, autre angle : signalée ; autre carton : non
    assert not doublons.find(store)
    again, other = tmp / "encore.png", tmp / "autre.png"
    synthetic_photo(again, ((0, 0), (1500, 50), (1440, 1470), (40, 1500)))
    synthetic_photo(other, shots=[(-x, -y) for x, y in SHOTS])
    first = window.cid
    store.import_photos([str(again), str(other)])
    twins = doublons.find(store)
    print("doublons :", [doublons.describe(store, h) for h in twins.get(first, [])])
    assert len(twins) == 2 and twins[first][0]["niveau"] == "probable"
    window.tabs.setCurrentIndex(0)
    window.reload_cards(first)
    assert window.distinct.isVisibleTo(window) and "doublon" in window.cards.item(window.cards.currentRow()).text()
    window.mark_distinct()
    assert not doublons.find(store) and not window.distinct.isVisibleTo(window)

    # la validation archive les images ; le carton reste affichable et ré-analysable
    card = store.card(first)
    size = lambda: sum((store.root / store.card(first)[k]).stat().st_size for k in ("photo", "image"))
    heavy, shots_before = size(), len(store.shots(first))
    window.reload_cards(first)
    window.tabs.setCurrentIndex(0)
    window.validate()
    assert size() < heavy / 2 and len(store.shots(first)) == shots_before
    print(f"archivage : {heavy // 1024} Ko -> {size() // 1024} Ko")
    window.reload_cards(first)
    assert canvas.pix.width() < vision.N
    canvas.mode = "add"
    QTest.mouseClick(canvas, Qt.LeftButton, pos=canvas.to_screen(-40, 40).toPoint())
    assert abs(store.shots(first)[-1]["x"] + 40) < 0.6                     # l'échelle tient
    window.rotate()
    store.redetect(first)
    assert len(store.shots(first)) == len(SHOTS)
    report.export_pdf(store, window.sid, tmp / "rapport2.pdf")

    # scinder une journée en deux séances, cumuler au choix, refusionner
    sid = window.sid
    cards = store.cards(sid)
    total = len(store.analyse(sid)[2])
    assert store.split_session(cards[0]["id"]) is None
    window.reload_cards(cards[1]["id"])
    window.split_session()
    new = window.sid
    assert new != sid and len(store.cards(sid)) == 1 and len(store.cards(new)) == len(cards) - 1
    window.tabs.setCurrentIndex(2)
    assert window.selected_sessions() == [new]
    window.pick({sid, new})
    assert "2 séance(s)" in window.synth_text.text() and f"{total} plombs" in window.synth_text.text()
    window.picker.item(0).setCheckState(Qt.Unchecked)
    assert len(window.selected_sessions()) == 1
    window.pick(set())
    assert "Aucun impact" in window.synth_text.text()
    window.pick(None)
    assert store.merge_previous(new) == sid and len(store.cards(sid)) == len(cards)
    window.reload_sessions(sid)

    # ombre portée à bord franc sur le visuel : le recalage doit tenir
    shaded = cv2.imread(str(photo))
    shaded[760:, :] = (shaded[760:, :] * .3).astype(np.uint8)
    geom, _ = vision.register(shaded)
    clean, _ = vision.register(cv2.imread(str(photo)))
    shift = np.hypot(*np.subtract(geom["center"], clean["center"]))
    print(f"avec ombre : calibrage {geom['rms'][1]:.2f} mm, centre déplacé de {shift:.1f} px")
    assert geom["rms"][1] < vision.GOOD_RMS and shift < 6
    # groupement : cercle et ellipse englobants, sélection des cartons du rapport
    ring = [(10 * math.cos(a), 10 * math.sin(a)) for a in np.linspace(0, 6.2, 9)[:-1]]
    g = scoring.group(ring, 4.5)
    assert abs(g["cercle"]["d"] - 24.5) < .2 and abs(g["ellipse"]["d1"] - 24.5) < .5
    line = scoring.group([(-20, 0), (20, 0), (0, 5), (5, -5)], 4.5)         # ellipse allongée à l'horizontale
    assert line["ellipse"]["angle"] < 15 or line["ellipse"]["angle"] > 165
    assert line["ellipse"]["d1"] > line["ellipse"]["d2"] and abs(line["cercle"]["d"] - 44.5) < .2
    assert scoring.group([(0, 0), (3, 4)], 4.5)["ellipse"] is None
    window.tabs.setCurrentIndex(1)
    window.report_all(True)
    pages_ = window.report_doc
    assert pages_ is not None and len(pages_) >= 4 and len(window.report_images) == len(pages_)
    assert window.report_images[0].width() == 1240 and window.report_images[0].height() == 1754
    from multipass import controle, pages as pg
    D = controle.collect(store, window.sid)
    assert D["checks"] and all(ok for _, ok, _ in D["checks"]), D["checks"]
    assert D["cst"]["conf"] and D["cst"]["conf"] == D["st"]["conf"]
    assert len(report.build(store, window.sid, mode="short")) <= 3
    assert len(report.build(store, window.sid, annex=False)) <= len(pages_)
    assert D["gap"] == D["n"] - D["expected"]
    for th in ("print", "screen"):
        assert len(report.build(store, window.sid, theme=th)) == len(pages_)
    report.build(store, window.sid, theme="print")
    n0 = store.next_report_version(window.sid)
    report.export_pdf(store, window.sid, tmp / "version.pdf")
    assert store.next_report_version(window.sid) == n0 + 1
    store.export_json(tmp / "tout.json")
    import json as _json
    js = _json.loads((tmp / "tout.json").read_text())
    assert js["seances"] and js["seances"][0]["rapports"] and "conf" in js["seances"][0]["statistiques"]
    first = window.rlist.item(0)
    first.setCheckState(Qt.Unchecked)
    assert window.report_only() is not None
    report.export_pdf(store, window.sid, tmp / "partiel.pdf", window.report_only())
    window.report_all(True)
    # changement de langue à chaud : chaque vue se construit, et le choix est mémorisé
    from multipass import i18n
    from multipass.app import start
    for code, word in (("en", "Cards"), ("hi", "कार्ड"), ("fr", "Cartons")):
        window.set_language(code)
        window = app.window
        assert i18n.current == code and window.tabs.tabText(0) == word
        for i in range(4):
            window.tabs.setCurrentIndex(i)
            app.processEvents()
        window.tabs.setCurrentIndex(0)
        report.export_pdf(store, window.sid, tmp / f"rapport_{code}.pdf")
    window.set_language("hi")
    window.side.setValue(150)
    assert i18n.read_settings(store.root / "reglages.json") == {"langue": "hi", "cote": 150}
    window = start(store)
    assert i18n.current == "hi" and window.side.value() == 150
    i18n.current = "fr"
    print("OK")


if __name__ == "__main__":
    main()
