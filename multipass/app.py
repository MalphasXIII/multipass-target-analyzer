"""Interface graphique."""
import json
import math
import sys
from datetime import datetime

import cv2
import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDateTimeEdit, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QProgressDialog, QPushButton, QScrollArea, QSpinBox, QSplitter, QTabWidget,
                               QTextBrowser, QVBoxLayout, QWidget)

from . import adjust, doublons, draw, report, scoring, vision
from .store import Store


class Canvas(QWidget):
    """Carton affiché, avec trois modes : déplacer, ajouter, retirer."""
    changed = Signal()
    loaded = Signal(object)                 # image d'origine, pour l'histogramme
    MAX_ZOOM = 12.0

    def __init__(self, store):
        super().__init__()
        self.store, self.card, self.pix, self.drag, self.selected = store, None, None, None, None
        self.zoom, self.offset, self.marks, self.rings, self.caliber = 1.0, QPointF(), True, False, 4.5
        self.mode, self.history = "move", {}
        self.base, self.levels, self.render, self.pan = None, adjust.DEFAULT, adjust.RENDERS[0], None
        self.setMinimumSize(440, 440)
        self.setFocusPolicy(Qt.StrongFocus)

    def show_card(self, card, caliber=4.5):
        if not card or not self.card or card["id"] != self.card["id"]:
            self.zoom, self.offset, self.selected = 1.0, QPointF(), None
        self.card, self.caliber = card, caliber
        bgr = cv2.imread(str(self.store.root / card["image"])) if card else None
        self.base = None if bgr is None else cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        self.loaded.emit(self.base)
        self.refresh_pixmap()

    def refresh_pixmap(self):
        if self.base is None:
            self.pix = None
        else:
            img = np.ascontiguousarray(adjust.apply(self.base, self.levels, self.render))
            h, w = img.shape[:2]
            self.pix = QPixmap.fromImage(QImage(img.data, w, h, 3 * w, QImage.Format_RGB888).copy())
        self.update()

    def set_display(self, levels=None, render=None):
        self.levels = tuple(levels) if levels else self.levels
        self.render = render or self.render
        self.refresh_pixmap()

    def frame(self):
        k = min(self.width(), self.height()) / vision.N * self.zoom
        origin = QPointF((self.width() - vision.N * k) / 2, (self.height() - vision.N * k) / 2) + self.offset
        return origin, k

    def px_per_mm(self):
        return vision.S / self.store.scale(self.card["id"]) * self.frame()[1]

    def to_screen(self, x, y):
        o, k = self.frame()
        return o + QPointF(vision.C * k, vision.C * k) + QPointF(x, -y) * self.px_per_mm()

    def to_mm(self, pos):
        o, k = self.frame()
        q = (pos - o - QPointF(vision.C * k, vision.C * k)) / self.px_per_mm()
        return q.x(), -q.y()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        if not self.pix:
            p.drawText(self.rect(), Qt.AlignCenter, "Importe des photos, ou choisis une séance à gauche.")
            return
        o, k = self.frame()
        p.drawPixmap(QRectF(o.x(), o.y(), vision.N * k, vision.N * k), self.pix, QRectF(self.pix.rect()))
        if self.rings:                       # contrôle du calibrage : anneaux théoriques et centre
            centre = o + QPointF(vision.C, vision.C) * k
            p.setPen(QPen(QColor(0, 200, 255), 1))
            for v in range(1, 11):
                r = vision.ring_radius(v) * vision.S * k
                p.drawEllipse(centre, r, r)
            p.drawLine(centre - QPointF(12, 0), centre + QPointF(12, 0))
            p.drawLine(centre - QPointF(0, 12), centre + QPointF(0, 12))
        if not self.marks:
            return
        r_px = self.caliber / 2 * self.px_per_mm()
        for i, r in enumerate(self.store.shots(self.card["id"]), 1):
            pos = self.to_screen(r["x"], r["y"])
            draw.shot_mark(p, pos, r_px, draw.AMBER if r["douteux"] else draw.GREEN, str(i))
            if r["id"] == self.selected:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(draw.BLUE, 3))
                p.drawEllipse(pos, r_px * 1.4, r_px * 1.4)

    def nearest(self, pos):
        best = None
        for r in self.store.shots(self.card["id"]):
            q = self.to_screen(r["x"], r["y"]) - pos
            d = math.hypot(q.x(), q.y())
            if d < max(10, self.caliber / 2 * self.px_per_mm() * 1.3) and (not best or d < best[0]):
                best = (d, r["id"])
        return best and best[1]

    def remember(self):
        cid = self.card["id"]
        self.history.setdefault(cid, []).append(self.store.snapshot(cid))

    def undo(self):
        if self.card and self.history.get(self.card["id"]):
            self.store.restore(self.card["id"], self.history[self.card["id"]].pop())
            self.selected = None
            self.edited()

    def edited(self):
        self.store.set("carton", self.card["id"], "valide", 0)
        self.update()
        self.changed.emit()

    def remove(self, shot_id):
        self.remember()
        self.store.delete_shot(shot_id)
        self.selected = None
        self.edited()

    def mousePressEvent(self, ev):
        if not self.card:
            return
        self.setFocus()
        if ev.button() == Qt.MiddleButton or (not self.marks and ev.button() == Qt.LeftButton):
            self.pan = ev.position()
            return
        if not self.marks:
            return
        hit = self.nearest(ev.position())
        if ev.button() == Qt.RightButton or (ev.button() == Qt.LeftButton and self.mode == "del"):
            if hit:
                self.remove(hit)
        elif ev.button() == Qt.LeftButton:
            if self.mode == "add":           # y compris sur un impact existant (trous fusionnés)
                self.remember()
                self.selected = self.store.add_shot(self.card["id"], *self.to_mm(ev.position()))
                self.edited()
            else:
                self.selected = hit
                if hit:
                    self.remember()
                    self.drag = hit
                else:
                    self.pan = ev.position()         # glisser dans le vide : déplacer la vue
                self.update()

    def mouseMoveEvent(self, ev):
        if self.pan is not None:
            if self.zoom > 1:
                self.offset += ev.position() - self.pan
                self.update()
            self.pan = ev.position()
        elif self.drag:
            self.store.move_shot(self.card["id"], self.drag, *self.to_mm(ev.position()))
            self.update()

    def mouseReleaseEvent(self, _):
        self.pan = None
        if self.drag:
            self.drag = None
            self.edited()

    def keyPressEvent(self, ev):
        arrows = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, 1), Qt.Key_Down: (0, -1)}
        if not self.card or not self.selected:
            return super().keyPressEvent(ev)
        if ev.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.remove(self.selected)
        elif ev.key() in arrows:
            step = 1.0 if ev.modifiers() & Qt.ShiftModifier else 0.1
            shot = next(r for r in self.store.shots(self.card["id"]) if r["id"] == self.selected)
            dx, dy = arrows[ev.key()]
            self.remember()
            self.store.move_shot(self.card["id"], self.selected, shot["x"] + dx * step, shot["y"] + dy * step)
            self.edited()
        else:
            super().keyPressEvent(ev)

    def zoom_by(self, factor, pos=None):
        """Zoom en gardant fixe le point visé (le centre de la vue par défaut)."""
        o, _ = self.frame()
        pos = pos if pos is not None else QPointF(self.width() / 2, self.height() / 2)
        new = min(self.MAX_ZOOM, max(1.0, self.zoom * factor))
        target = pos - (pos - o) * (new / self.zoom)
        self.zoom = new
        o2, _ = self.frame()
        self.offset += target - o2
        if new == 1.0:
            self.offset = QPointF()
        self.update()

    def fit(self):
        self.zoom, self.offset = 1.0, QPointF()
        self.update()

    def wheelEvent(self, ev):
        self.zoom_by(1.0015 ** ev.angleDelta().y(), ev.position())

    def event(self, ev):
        if ev.type() == QEvent.NativeGesture and ev.gestureType() == Qt.ZoomNativeGesture:   # pincer (trackpad)
            self.zoom_by(1 + ev.value(), ev.position())
            return True
        return super().event(ev)


class Window(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store, self.sid, self.cid = store, None, None
        self.twins = {}
        self.chosen = None                  # séances cumulées : None = la courante
        self.setWindowTitle("Multipass Target Analyzer")
        self.resize(1400, 880)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.addWidget(QLabel("Côté du carton (mm)"))
        self.side = QDoubleSpinBox()
        self.side.setRange(50, 600)
        self.settings = self.store.root / "reglages.json"
        self.side.setValue(json.loads(self.settings.read_text())["cote"] if self.settings.exists() else 140)
        self.side.valueChanged.connect(lambda v: self.settings.write_text(json.dumps({"cote": v})))
        lv.addWidget(self.side)
        self.button(lv, "Importer des photos…", self.import_dialog)
        lv.addWidget(QLabel("Séances"))
        self.sessions = QListWidget()
        self.sessions.currentItemChanged.connect(lambda it, _: it and self.open_session(it.data(Qt.UserRole)))
        lv.addWidget(self.sessions, 1)
        b = self.button(lv, "Scinder au carton choisi", self.split_session)
        b.setToolTip("Le carton sélectionné et les suivants forment une nouvelle séance")
        self.button(lv, "Fusionner avec la précédente", self.merge_session)
        self.button(lv, "Supprimer la séance", self.delete_session)
        self.button(lv, "Exporter tout en CSV…", self.export_csv)
        self.button(lv, "Sauvegarder la base…", self.backup)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.cards_tab(), "Cartons")
        self.tabs.addTab(self.report_tab(), "Compte rendu")
        self.tabs.addTab(self.synth_tab(), "Impacts cumulés")
        self.tabs.addTab(self.progress_tab(), "Progression")
        self.tabs.currentChanged.connect(lambda _: self.refresh_views())
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(self.tabs)
        split.setSizes([230, 1170])
        self.setCentralWidget(split)
        self.reload_sessions()

    def button(self, layout, text, slot):
        b = QPushButton(text)
        b.clicked.connect(lambda _=False: slot())
        layout.addWidget(b)
        return b

    def cards_tab(self):
        w = QWidget()
        h = QHBoxLayout(w)
        self.cards = QListWidget()
        self.cards.setFixedWidth(210)
        self.cards.currentItemChanged.connect(lambda it, _: it and self.open_card(it.data(Qt.UserRole)))
        h.addWidget(self.cards)
        self.canvas = Canvas(self.store)
        self.canvas.changed.connect(self.card_changed)
        h.addLayout(self.view_column(), 1)

        side = QWidget()
        v = QVBoxLayout(side)
        tools = QHBoxLayout()
        self.modes = QButtonGroup(self)
        for text, mode, key in (("Déplacer (D)", "move", "D"), ("Ajouter (A)", "add", "A"), ("Retirer (R)", "del", "R")):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setChecked(mode == "move")
            b.setShortcut(QKeySequence(key))
            b.clicked.connect(lambda _=False, m=mode: setattr(self.canvas, "mode", m))
            self.modes.addButton(b)
            tools.addWidget(b)
        v.addLayout(tools)
        self.button(v, "Annuler (⌘Z)", self.canvas.undo)
        QShortcut(QKeySequence.Undo, self, self.canvas.undo)
        form = QFormLayout()
        self.when = QDateTimeEdit()
        self.when.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.when.editingFinished.connect(self.save_when)
        self.expected = QSpinBox()
        self.expected.setRange(1, 60)
        self.expected.valueChanged.connect(lambda n: self.save_card("attendus", n))
        self.sighter = QCheckBox("Carton d'essai (hors score)")
        self.sighter.toggled.connect(lambda b: self.save_card("essai", int(b)))
        form.addRow("Heure", self.when)
        form.addRow("Plombs tirés", self.expected)
        form.addRow(self.sighter)
        v.addLayout(form)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.summary.setAlignment(Qt.AlignTop)
        scroll.setWidget(self.summary)
        v.addWidget(scroll, 1)
        self.marks = QCheckBox("Afficher les impacts")
        self.marks.setChecked(True)
        self.marks.toggled.connect(self.toggle_marks)
        v.addWidget(self.marks)
        rings = QCheckBox("Contrôler le calibrage")
        rings.toggled.connect(lambda on: (setattr(self.canvas, "rings", on), self.canvas.update()))
        v.addWidget(rings)
        self.button(v, "Valider ce carton ✓", self.validate)
        self.distinct = self.button(v, "Ce sont deux cartons différents", self.mark_distinct)
        self.distinct.setVisible(False)
        self.button(v, "Pivoter de 90°", self.rotate)
        self.button(v, "Relancer la détection", self.redetect)
        self.button(v, "Voir la photo d'origine", self.original)
        self.button(v, "Supprimer ce carton", self.delete_card)
        help_ = QLabel("Clic droit : retirer\nZoom : molette, pincement ou + / − · glisser le fond pour se déplacer\nImpact sélectionné : flèches (0,1 mm), "
                       "Maj+flèches (1 mm), Suppr\nOrange : à vérifier\nAprès avoir changé « Plombs tirés » : relancer la détection")
        help_.setWordWrap(True)
        help_.setStyleSheet("color: gray")
        v.addWidget(help_)
        side.setFixedWidth(310)
        h.addWidget(side)
        return w

    def view_column(self):
        """Barre d'image, carton et histogramme."""
        column = QVBoxLayout()
        bar = QHBoxLayout()
        for text, slot, keys, tip in (("Zoom −", lambda: self.canvas.zoom_by(1 / 1.5), "-", "Touche -"),
                                      ("Zoom +", lambda: self.canvas.zoom_by(1.5), "+", "Touche +"),
                                      ("Ajuster", self.canvas.fit, "0", "Image entière (touche 0)")):
            b = self.button(bar, text, slot)
            b.setToolTip(tip)
            QShortcut(QKeySequence(keys), self, slot)
        bar.addStretch(1)
        self.render = QComboBox()
        self.render.addItems(adjust.RENDERS)
        self.render.currentTextChanged.connect(lambda t: self.canvas.set_display(render=t))
        bar.addWidget(self.render)
        self.histogram = adjust.Histogram()
        self.button(bar, "Niveaux auto", self.auto_levels)
        self.button(bar, "Réinitialiser", self.reset_display)
        self.histogram.changed.connect(lambda: self.canvas.set_display(levels=self.histogram.levels))
        self.canvas.loaded.connect(self.histogram.set_image)
        column.addLayout(bar)
        column.addWidget(self.canvas, 1)
        column.addWidget(self.histogram)
        return column

    def auto_levels(self):
        if self.canvas.base is not None:
            self.histogram.set_levels(*adjust.auto_levels(self.canvas.base))

    def reset_display(self):
        self.render.setCurrentIndex(0)
        self.histogram.set_levels(*adjust.DEFAULT)
        self.canvas.fit()

    def report_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        form = QHBoxLayout()
        self.fields = {}
        for key, label in (("titre", "Titre"), ("arme", "Arme"), ("plomb", "Plomb"), ("notes", "Notes")):
            form.addWidget(QLabel(label))
            e = QLineEdit()
            e.editingFinished.connect(lambda k=key: self.save_session(k, self.fields[k].text()))
            self.fields[key] = e
            form.addWidget(e, 2 if key == "notes" else 1)
        for key, label, lo, hi in (("cote", "Carton (mm)", 50, 600), ("distance", "Distance (m)", 1, 100), ("calibre", "Calibre (mm)", 2, 12)):
            form.addWidget(QLabel(label))
            s = QDoubleSpinBox()
            s.setRange(lo, hi)
            s.setKeyboardTracking(False)
            s.valueChanged.connect(lambda val, k=key: self.save_session(k, val))
            self.fields[key] = s
            form.addWidget(s)
        v.addLayout(form)
        self.report = QTextBrowser()
        v.addWidget(self.report)
        self.button(v, "Exporter en PDF…", self.export_pdf)
        return w

    def synth_tab(self):
        w = QWidget()
        h = QHBoxLayout(w)
        side = QVBoxLayout()
        side.addWidget(QLabel("Séances cumulées"))
        self.picker = QListWidget()
        self.picker.itemChanged.connect(lambda _: self.picked())
        side.addWidget(self.picker, 1)
        for text, choose in (("Toutes", lambda: {s["id"] for s in self.store.sessions()}),
                             ("Aucune", set), ("Séance courante", lambda: None)):
            self.button(side, text, lambda c=choose: self.pick(c()))
        box = QWidget()
        box.setLayout(side)
        box.setFixedWidth(230)
        h.addWidget(box)
        v = QVBoxLayout()
        options = QHBoxLayout()
        self.heat = QCheckBox("Carte de chaleur")
        self.issf = QCheckBox("Sur cible ISSF")
        for c in (self.heat, self.issf):
            c.toggled.connect(lambda _: self.refresh_views())
            options.addWidget(c)
        options.addStretch()
        v.addLayout(options)
        self.synth = QLabel(alignment=Qt.AlignCenter)
        v.addWidget(self.synth, 1)
        self.synth_text = QLabel(alignment=Qt.AlignCenter)
        self.synth_text.setWordWrap(True)
        v.addWidget(self.synth_text)
        h.addLayout(v, 1)
        return w

    def pick(self, sids):
        """None : suivre la séance courante."""
        self.chosen = sids
        self.refresh_views()

    def picked(self):
        self.pick({self.picker.item(i).data(Qt.UserRole) for i in range(self.picker.count())
                   if self.picker.item(i).checkState() == Qt.Checked})

    def selected_sessions(self):
        if self.chosen is None:
            return [self.sid] if self.sid else []
        return [s["id"] for s in self.store.sessions() if s["id"] in self.chosen]

    def fill_picker(self):
        sids = set(self.selected_sessions())
        self.picker.blockSignals(True)
        self.picker.clear()
        for s in self.store.sessions():
            st = self.store.analyse(s["id"])[0]
            it = QListWidgetItem(report.when(s["debut"]) + (f" · {st['n']} pl." if st else ""))
            it.setData(Qt.UserRole, s["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if s["id"] in sids else Qt.Unchecked)
            self.picker.addItem(it)
        self.picker.blockSignals(False)

    def show_cumulated(self):
        self.fill_picker()
        picked = [(self.store.session(sid), *self.store.analyse(sid)[::2]) for sid in self.selected_sessions()]
        picked = [(s, st, shots) for s, st, shots in picked if st]
        shots = [p for _, _, pts in picked for p in pts]
        first = picked[0][0] if picked else None
        cote = first["cote"] if first else 140
        st = scoring.stats(shots, first["calibre"], first["distance"], cote) if shots else None
        img = draw.plot(shots, st, face="issf" if self.issf.isChecked() else "carton", heat=self.heat.isChecked(), side=cote)
        size = max(300, min(self.tabs.width() - 260, self.tabs.height() - 130))
        self.synth.setPixmap(QPixmap.fromImage(img).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if not st:
            self.synth_text.setText("Aucun impact : coche au moins une séance.")
            return
        # chaque séance est notée avec ses propres réglages, puis on moyenne par plomb
        mean = {face: sum(x[face]["moy"] * x["n"] for _, x, _ in picked) / st["n"] for face in scoring.FACES}
        text = (f"{len(picked)} séance(s) · {st['n']} plombs · moyenne {mean['carton']:.2f} "
                f"(ISSF {mean['issf']:.2f}) · dérive {st['derive']:.1f} mm à {st['cadran']} · R50 {st['r50']:.1f} mm")
        if len({(s["distance"], s["cote"]) for s, _, _ in picked}) > 1:
            text += "<br><span style='color:#d97706'>Distances ou cartons différents : groupement peu comparable.</span>"
        self.synth_text.setText(text)

    def split_session(self):
        if not self.cid:
            return
        new = self.store.split_session(self.cid)
        if new is None:
            QMessageBox.information(self, "Scinder", "Choisis le premier carton de la seconde séance "
                                                     "(pas le premier de la liste).")
            return
        self.reload_sessions(new)

    def merge_session(self):
        if not self.sid:
            return
        if self.store.previous_same_day(self.sid) is None:
            QMessageBox.information(self, "Fusionner", "Pas de séance antérieure le même jour.")
            return
        if self.confirm("Rattacher ces cartons à la séance précédente du même jour ?"):
            self.reload_sessions(self.store.merge_previous(self.sid))

    def progress_tab(self):
        area = QScrollArea()
        area.setWidgetResizable(True)
        self.progress = QLabel(alignment=Qt.AlignTop | Qt.AlignHCenter)
        area.setWidget(self.progress)
        return area

    # ----- données -----
    def reload_sessions(self, select=None):
        self.sessions.blockSignals(True)
        self.sessions.clear()
        rows = self.store.sessions()
        for s in rows:
            st = self.store.analyse(s["id"])[0]
            text = report.when(s["debut"]) + (f"\n{st['n']} plombs · moy. {st['carton']['moy']:.2f}" if st else "")
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, s["id"])
            self.sessions.addItem(it)
        self.sessions.blockSignals(False)
        ids = [s["id"] for s in rows]
        if ids:
            self.sessions.setCurrentRow(ids.index(select) if select in ids else 0)
            self.open_session(ids[self.sessions.currentRow()])
        else:
            self.sid = None
            self.open_card(None)
            self.cards.clear()
            self.refresh_views()

    def open_session(self, sid):
        self.sid = sid
        s = self.store.session(sid)
        for k, widget in self.fields.items():
            widget.blockSignals(True)
            widget.setText(s[k]) if isinstance(widget, QLineEdit) else widget.setValue(s[k])
            widget.blockSignals(False)
        self.reload_cards()
        self.refresh_views()

    def card_label(self, n, c):
        count = len(self.store.shots(c["id"]))
        flag = "✓" if c["valide"] else "⚠︎" if count != c["attendus"] else "•"
        twin = " · ⧉ doublon ?" if c["id"] in self.twins else ""
        return f"{flag}  Carton {n} · {report.when(c['prise'], '%H:%M')}\n     {count}/{c['attendus']} impacts{twin}"

    def reload_cards(self, select=None):
        self.twins = doublons.find(self.store)
        self.cards.blockSignals(True)
        self.cards.clear()
        rows = self.store.cards(self.sid)
        for n, c in enumerate(rows, 1):
            it = QListWidgetItem(self.card_label(n, c))
            it.setData(Qt.UserRole, c["id"])
            self.cards.addItem(it)
        ids = [c["id"] for c in rows]
        if ids:
            self.cards.setCurrentRow(ids.index(select) if select in ids else 0)
        self.cards.blockSignals(False)
        self.open_card(ids[self.cards.currentRow()] if ids else None)

    def open_card(self, cid):
        self.cid = cid
        if cid is None:
            self.canvas.show_card(None)
            self.summary.clear()
            return
        c, s = self.store.card(cid), self.store.session(self.sid)
        for widget, value in ((self.expected, c["attendus"]), (self.sighter, bool(c["essai"])),
                              (self.when, datetime.fromisoformat(c["prise"]))):
            widget.blockSignals(True)
            if widget is self.expected:
                widget.setValue(value)
            elif widget is self.sighter:
                widget.setChecked(value)
            else:
                widget.setDateTime(value)
            widget.blockSignals(False)
        self.canvas.show_card(c, s["calibre"])
        self.update_summary()

    def update_summary(self):
        c, s = self.store.card(self.cid), self.store.session(self.sid)
        rows = self.store.shots(self.cid)
        st = scoring.stats([(r["x"], r["y"]) for r in rows], s["calibre"], s["distance"], s["cote"])
        lines = [f"<b>{len(rows)} impacts</b> sur {c['attendus']}"]
        if len(rows) != c["attendus"]:
            lines.append("<span style='color:#d97706'>Compte différent : à corriger.</span>")
        if st:
            lines += [f"Carton : <b>{st['carton']['total']}</b> ({st['carton']['dec']:.1f})",
                      f"Éq. ISSF : <b>{st['issf']['total']}</b> ({st['issf']['dec']:.1f})",
                      f"Dérive : {st['derive']:.1f} mm à {st['cadran']}", f"R50 : {st['r50']:.1f} mm", ""]
            for i, r in enumerate(rows, 1):
                a = scoring.score(r["x"], r["y"], "carton", s["calibre"], s["distance"], s["cote"])
                b = scoring.score(r["x"], r["y"], "issf", s["calibre"], s["distance"], s["cote"])
                conf = "sans note" if r["confiance"] is None else f"confiance {r['confiance']:.0%}"
                line = f"{i}. {a[1]:.1f} · ISSF {b[1]:.1f} · {conf}"
                lines.append(f"<span style='color:#d97706'>{line}</span>" if r["douteux"] else line)
        geom = json.loads(c["geom"])
        lines.append(f"<br>Calibrage degré 2 : {geom['rms'][0]:.2f} → {geom['rms'][1]:.2f} mm"
                     f"<br>Centre sur la photo : {geom['center'][0]:.0f} × {geom['center'][1]:.0f} px")
        if c["source_date"] != "photo":
            lines.append("<i>Heure reprise du fichier : vérifie-la.</i>")
        hits = self.twins.get(self.cid, [])
        lines[1:1] = [f"<span style='color:#dc2626'><b>{doublons.describe(self.store, h)}</b></span>" for h in hits]
        self.distinct.setVisible(bool(hits))
        self.summary.setText("<br>".join(lines))

    def card_changed(self):
        self.twins = doublons.find(self.store)
        self.update_summary()
        for row in range(self.cards.count()):
            card = self.store.card(self.cards.item(row).data(Qt.UserRole))
            self.cards.item(row).setText(self.card_label(row + 1, card))

    def save_card(self, field, value):
        if self.cid:
            self.store.set("carton", self.cid, field, value)
            self.card_changed()

    def save_when(self):
        if self.cid:
            value = self.when.dateTime().toPython().isoformat(timespec="seconds")
            if value[:16] == self.store.card(self.cid)["prise"][:16]:
                return
            self.store.set("carton", self.cid, "prise", value)
            self.store.set("carton", self.cid, "source_date", "photo")
            self.store.run("UPDATE session SET debut=(SELECT min(prise) FROM carton WHERE session_id=?) WHERE id=?",
                           self.sid, self.sid)
            cid = self.cid
            self.reload_sessions(self.sid)
            self.reload_cards(cid)

    def save_session(self, field, value):
        if self.sid and self.store.session(self.sid)[field] != value:
            self.store.set("session", self.sid, field, value)
            self.open_card(self.cid)
            self.refresh_views()

    def toggle_marks(self, on):
        self.canvas.marks = on
        self.canvas.update()

    def validate(self):
        if not self.cid:
            return
        self.store.set("carton", self.cid, "valide", 1)
        for r in self.store.shots(self.cid):
            self.store.run("UPDATE impact SET douteux=0 WHERE id=?", r["id"])
        self.store.archive(self.cid)
        ids = [c["id"] for c in self.store.cards(self.sid)]
        i = ids.index(self.cid)
        self.reload_sessions(self.sid)
        self.reload_cards(ids[min(i + 1, len(ids) - 1)])

    def mark_distinct(self):
        for hit in self.twins.get(self.cid, []):
            self.store.mark_distinct(self.cid, hit["autre"])
        cid = self.cid
        self.reload_cards(cid)

    def rotate(self):
        if self.cid:
            self.store.rotate_card(self.cid)
            self.open_card(self.cid)

    def confirm(self, text):
        return QMessageBox.question(self, "Confirmer", text) == QMessageBox.Yes

    def redetect(self):
        if self.cid and self.confirm("Remplacer les impacts actuels par une nouvelle détection ?"):
            self.store.redetect(self.cid)
            self.open_card(self.cid)
            self.card_changed()

    def original(self):
        if self.cid:
            label = QLabel()
            pix = QPixmap(str(self.store.root / self.store.card(self.cid)["photo"]))
            label.setPixmap(pix.scaled(900, 800, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            label.setWindowTitle("Photo d'origine")
            label.show()
            self._photo = label

    def delete_card(self):
        if self.cid and self.confirm("Supprimer définitivement ce carton ?"):
            self.store.delete_card(self.cid)
            self.reload_sessions(self.sid)

    def delete_session(self):
        if self.sid and self.confirm("Supprimer définitivement cette séance et ses photos ?"):
            self.store.delete_session(self.sid)
            self.reload_sessions()

    def import_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Photos des cartons", "",
                                                "Images (*.jpg *.jpeg *.png *.heic *.HEIC *.JPG *.JPEG *.PNG)")
        if paths:
            self.do_import(paths)

    def do_import(self, paths):
        bar = QProgressDialog("Analyse des cartons…", None, 0, len(paths), self)
        bar.setWindowModality(Qt.WindowModal)
        bar.setMinimumDuration(0)

        def progress(i, n):
            bar.setMaximum(n)
            bar.setValue(i)
            QApplication.processEvents()

        before = {c["id"] for s in self.store.sessions() for c in self.store.cards(s["id"])}
        sid, messages = self.store.import_photos(paths, progress, self.side.value())
        bar.close()
        flagged = set()
        for cid, hits in doublons.find(self.store).items():
            for hit in hits:
                pair = frozenset((cid, hit["autre"]))
                if cid not in before and pair not in flagged:
                    flagged.add(pair)
                    card = self.store.card(cid)
                    messages.append(f"Photo de {report.when(card['prise'], '%H:%M')} : "
                                    f"{doublons.describe(self.store, hit)}.")
        self.reload_sessions(sid)
        self.tabs.setCurrentIndex(0)
        if messages:
            QMessageBox.information(self, "Import", "\n".join(messages))

    def refresh_views(self):
        tab = self.tabs.currentIndex()
        if tab == 1:
            if self.sid:
                self.report.setDocument(report.build(self.store, self.sid))
                self._doc = self.report.document()
            else:
                self.report.clear()
        elif tab == 2:
            self.show_cumulated()
        elif tab == 3:
            self.progress.setPixmap(self.progress_image())

    def progress_image(self):
        rows = [(s, self.store.analyse(s["id"])[0]) for s in reversed(self.store.sessions())]
        rows = [(s, st) for s, st in rows if st]
        labels = [report.when(s["debut"], "%d/%m") for s, _ in rows]
        charts = [("Moyenne par plomb (carton)", [st["carton"]["moy"] for _, st in rows]),
                  ("Moyenne par plomb (équivalent ISSF)", [st["issf"]["moy"] for _, st in rows]),
                  ("Dérive du point moyen (mm)", [st["derive"] for _, st in rows]),
                  ("Groupement R50 (mm) : plus bas = mieux", [st["r50"] for _, st in rows])]
        images = [draw.line_chart(t, labels, v) for t, v in charts]
        out = QImage(900, 240 * len(images), QImage.Format_ARGB32)
        out.fill(QColor("white"))
        p = QPainter(out)
        for i, im in enumerate(images):
            p.drawImage(0, 240 * i, im)
        p.end()
        return QPixmap.fromImage(out)

    def export_pdf(self):
        if not self.sid:
            return
        name = f"Compte rendu {report.when(self.store.session(self.sid)['debut'], '%Y-%m-%d')}.pdf"
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", name, "PDF (*.pdf)")
        if path:
            report.export_pdf(self.store, self.sid, path)

    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", "tirs.csv", "CSV (*.csv)")
        if path:
            self.store.export_csv(path)

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, "Sauvegarder", "stand_sauvegarde.zip", "Zip (*.zip)")
        if path:
            self.store.backup(path)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Multipass Target Analyzer")
    w = Window(Store())
    w.show()
    sys.exit(app.exec())
