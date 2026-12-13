"""Carton synthétique vu de travers : calibrage, détection, édition, export."""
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

from multipass import adjust, detection, report, scoring, vision

SHOTS = [(0, 3), (12, 14), (-18, 6), (8, -25), (-35, -20), (30, 33), (-9, -11), (22, -4)]   # mm, y vers le haut


def synthetic_photo(path):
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
    for x, y in SHOTS:
        cv2.circle(img, (int(c + x * s), int(c - y * s)), round(2.25 * s), 135, -1, cv2.LINE_AA)
    big = np.full((1500, 1500), 235, np.uint8)
    big[190:190 + vision.N, 190:190 + vision.N] = img
    src = np.float32([[0, 0], [1500, 0], [1500, 1500], [0, 1500]])
    dst = np.float32([[60, 30], [1450, 0], [1500, 1500], [0, 1440]])          # prise de vue inclinée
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
    print("OK")


if __name__ == "__main__":
    main()
