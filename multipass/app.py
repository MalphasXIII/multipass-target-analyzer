"""Interface graphique."""
import json
import math
import sys
from datetime import datetime

import cv2
import numpy as np
from PySide6.QtCore import QByteArray, QEvent, QLocale, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDateTimeEdit, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QMenu, QProgressDialog, QPushButton, QScrollArea, QSpinBox, QSplitter, QTabWidget, QToolButton,
                               QVBoxLayout, QWidget)

from . import __version__, adjust, doublons, draw, extras, i18n, icons, logo, report, scoring, theme, tokens, vision
from .i18n import tr
from .store import Store, restore_backup, verify_backup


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
            p.drawText(self.rect(), Qt.AlignCenter, tr("Importe des photos, ou choisis une séance à gauche."))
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

        self.language = QComboBox()
        for code, name in i18n.LANGUAGES.items():
            self.language.addItem(name, code)
        self.language.setCurrentIndex(self.language.findData(i18n.current))
        self.language.currentIndexChanged.connect(lambda _: self.set_language(self.language.currentData()))
        self.side = QDoubleSpinBox()
        self.side.setRange(50, 600)
        self.settings = self.store.root / "reglages.json"
        self.side.setValue(i18n.read_settings(self.settings).get("cote", 140))
        self.side.valueChanged.connect(lambda v: i18n.save_setting(self.settings, "cote", v))

        left = QWidget()
        left.setObjectName("sidebar")
        left.setMinimumWidth(240)
        left.setMaximumWidth(340)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(16, 16, 16, 16)
        lv.setSpacing(8)
        brand = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(logo.pixmap(64).scaled(28, 28, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        mark.setAccessibleName("MULTIPASS")
        name = QLabel("MULTIPASS")
        name.setObjectName("brand")
        brand.addWidget(mark)
        brand.addWidget(name, 1)
        lv.addLayout(brand)
        lv.addSpacing(8)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFocusPolicy(Qt.StrongFocus)
        self.nav_rows = {}
        lv.addWidget(self.nav)
        lv.addSpacing(8)
        self.heading(lv, tr("Séances"))
        self.button(lv, tr("Importer des photos…"), self.import_dialog, variant="primary", icon="importer")
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Rechercher…"))
        self.search.setToolTip(tr("Rechercher (date, lieu, titre, notes)…"))
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(tr("Rechercher"))
        self.search.textChanged.connect(lambda _: self.reload_sessions(self.sid))
        lv.addWidget(self.search)
        self.sessions = QListWidget()
        self.sessions.setObjectName("sessions")
        self.sessions.currentItemChanged.connect(lambda it, _: it and self.open_session(it.data(Qt.UserRole)))
        lv.addWidget(self.sessions, 1)
        self.empty = QLabel()
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setProperty("role", "muted")
        lv.addWidget(self.empty)
        more = QToolButton()
        more.setText(tr("Actions sur la séance"))
        more.setIcon(icons.icon("plus_actions", theme.P["text2"]))
        more.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        more.setPopupMode(QToolButton.InstantPopup)
        more.setProperty("variant", "tertiary")
        menu = QMenu(more)
        menu.addAction(tr("Scinder au carton choisi"), self.split_session).setToolTip(tr("Le carton sélectionné et les suivants forment une nouvelle séance"))
        menu.addAction(tr("Fusionner avec la précédente"), self.merge_session)
        menu.addSeparator()
        menu.addAction(tr("Supprimer la séance"), self.delete_session)
        more.setMenu(menu)
        lv.addWidget(more)

        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()                          # la navigation est la barre latérale
        self.events_tab = extras.EventsTab(self)
        self.compare_tab = extras.CompareTab(self)
        for page, label, key in ((self.cards_tab(), tr("Cartons"), "cartons"), (self.report_tab(), tr("Compte rendu"), "rapport"),
                                 (self.synth_tab(), tr("Impacts cumulés"), "cumul"), (self.progress_tab(), tr("Progression"), "progression"),
                                 (self.events_tab, tr("Événements"), "evenements"), (self.compare_tab, tr("Comparer"), "comparer"),
                                 (self.settings_tab(), tr("Réglages"), "reglages")):
            self.tabs.addTab(page, label)
            self.add_nav(label, key, self.tabs.count() - 1)
        self.tabs.currentChanged.connect(self.sync_nav)
        self.tabs.currentChanged.connect(lambda _: self.refresh_views())
        self.nav.currentRowChanged.connect(self.nav_changed)
        self.nav.setCurrentRow(0)
        self.nav.setFixedHeight(self.nav.count() * (tokens.DENSITY[theme.density]["row"] + 2) + 8)
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(self.tabs)
        split.setCollapsible(0, True)
        split.setSizes([270, 1130])
        self.setCentralWidget(split)
        self.build_menus()
        self.reload_sessions()

    def add_nav(self, label, key, index):
        it = QListWidgetItem(icons.icon(key, theme.P["text2"], 18), label)
        it.setData(Qt.UserRole, index)
        it.setToolTip(label)
        self.nav.addItem(it)

    def nav_changed(self, row):
        it = self.nav.item(row)
        if it and self.tabs.currentIndex() != it.data(Qt.UserRole):
            self.tabs.setCurrentIndex(it.data(Qt.UserRole))

    def sync_nav(self, index):
        for r in range(self.nav.count()):
            if self.nav.item(r).data(Qt.UserRole) == index and self.nav.currentRow() != r:
                self.nav.blockSignals(True)
                self.nav.setCurrentRow(r)
                self.nav.blockSignals(False)

    def heading(self, layout, text, role="caption"):
        lab = QLabel(text.upper() if role == "caption" else text)
        lab.setProperty("role", role)
        layout.addWidget(lab)
        return lab

    # ----- menus macOS, apparence, À propos -----
    def build_menus(self):
        bar = self.menuBar()
        bar.setNativeMenuBar(True)
        m = bar.addMenu(tr("Fichier"))
        m.addAction(tr("Importer des photos…"), self.import_dialog, QKeySequence("Ctrl+I"))
        m.addAction(tr("Exporter en PDF…"), self.export_pdf, QKeySequence("Ctrl+E"))
        m.addAction(tr("Sauvegarder la base…"), self.backup)
        m.addSeparator()
        m.addAction(tr("Quitter"), self.close, QKeySequence.Quit)
        m = bar.addMenu(tr("Édition"))
        m.addAction(tr("Annuler"), self.canvas.undo, QKeySequence.Undo)
        m = bar.addMenu(tr("Présentation"))
        for title, items, current, setter in ((tr("Apparence"), (("auto", tr("Système")), ("dark", tr("Sombre")), ("light", tr("Clair"))), theme.mode, self.set_appearance),
                                              (tr("Densité"), (("compact", tr("Compact")), ("standard", tr("Standard")), ("comfort", tr("Confort"))), theme.density, self.set_density)):
            sub = m.addMenu(title)
            group = QActionGroup(self)
            for code, label in items:
                act = QAction(label, self, checkable=True)
                act.setChecked(code == current)
                act.triggered.connect(lambda _=False, c=code, f=setter: f(c))
                group.addAction(act)
                sub.addAction(act)
        m.addSeparator()
        m.addAction(tr("Plein écran"), lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen(), QKeySequence("Ctrl+Meta+F"))
        m = bar.addMenu(tr("Aide"))
        m.addAction(tr("À propos de Multipass"), self.about)

    def set_appearance(self, code):
        i18n.save_setting(self.settings, "apparence", code)
        theme.apply(QApplication.instance(), code, theme.density)
        start(self.store, self)

    def set_density(self, code):
        i18n.save_setting(self.settings, "densite", code)
        theme.apply(QApplication.instance(), theme.mode, code)
        start(self.store, self)

    def about(self):
        box = QMessageBox(self)
        box.setWindowTitle(tr("À propos de Multipass"))
        box.setIconPixmap(logo.pixmap(96))
        box.setText(f"<b>MULTIPASS TARGET ANALYZER</b><br>{tr('Version')} {__version__}")
        box.setInformativeText(tr("Analyse locale de cartons de tir : détection multipasse, statistiques, comptes rendus. Aucune donnée ne quitte ton ordinateur.")
                               + f"\n\nOpenCV {cv2.__version__} · Python {sys.version.split()[0]}")
        box.exec()

    def closeEvent(self, event):
        i18n.save_setting(self.settings, "fenetre", bytes(self.saveGeometry().toHex()).decode())
        super().closeEvent(event)

    TERTIARY = ("Annuler (⌘Z)", "Voir la photo d'origine", "Niveaux auto", "Réinitialiser", "Fusionner avec la précédente")
    PRIMARY = ("Valider ce carton ✓", "Exporter en PDF…")

    def button(self, layout, text, slot, variant=None, icon=None):
        """Bouton à variante : principal (une action clé par écran), secondaire, tertiaire, destructif."""
        b = QPushButton(text)
        variant = variant or ("destructive" if text.startswith(tr("Supprimer")) else "primary" if text in [tr(x) for x in self.PRIMARY]
                              else "tertiary" if text in [tr(x) for x in self.TERTIARY] else None)
        if variant:
            b.setProperty("variant", variant)
        if icon:
            b.setIcon(icons.icon(icon, theme.P["on_accent"] if variant == "primary" else theme.P["text2"]))
        b.clicked.connect(lambda _=False: slot())
        layout.addWidget(b)
        return b

    def set_language(self, code):
        """Enregistre la langue et reconstruit la fenêtre sur la même vue."""
        i18n.save_setting(self.settings, "langue", code)
        start(self.store, self)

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
        for text, mode, key in ((tr("Déplacer (D)"), "move", "D"), (tr("Ajouter (A)"), "add", "A"), (tr("Retirer (R)"), "del", "R")):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setChecked(mode == "move")
            b.setShortcut(QKeySequence(key))
            b.clicked.connect(lambda _=False, m=mode: setattr(self.canvas, "mode", m))
            self.modes.addButton(b)
            tools.addWidget(b)
        v.addLayout(tools)
        self.button(v, tr("Annuler (⌘Z)"), self.canvas.undo)
        QShortcut(QKeySequence.Undo, self, self.canvas.undo)
        form = QFormLayout()
        self.when = QDateTimeEdit()
        self.when.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.when.editingFinished.connect(self.save_when)
        self.expected = QSpinBox()
        self.expected.setRange(1, 60)
        self.expected.valueChanged.connect(lambda n: self.save_card("attendus", n))
        self.sighter = QCheckBox(tr("Carton d'essai (hors score)"))
        self.sighter.toggled.connect(lambda b: self.save_card("essai", int(b)))
        form.addRow(tr("Heure"), self.when)
        form.addRow(tr("Plombs tirés"), self.expected)
        form.addRow(self.sighter)
        v.addLayout(form)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.summary.setAlignment(Qt.AlignTop)
        scroll.setWidget(self.summary)
        v.addWidget(scroll, 1)
        self.marks = QCheckBox(tr("Afficher les impacts"))
        self.marks.setChecked(True)
        self.marks.toggled.connect(self.toggle_marks)
        v.addWidget(self.marks)
        rings = QCheckBox(tr("Contrôler le calibrage"))
        rings.toggled.connect(lambda on: (setattr(self.canvas, "rings", on), self.canvas.update()))
        v.addWidget(rings)
        self.button(v, tr("Valider ce carton ✓"), self.validate)
        self.distinct = self.button(v, tr("Ce sont deux cartons différents"), self.mark_distinct)
        self.distinct.setVisible(False)
        self.button(v, tr("Pivoter de 90°"), self.rotate)
        self.button(v, tr("Relancer la détection"), self.redetect)
        self.button(v, tr("Voir la photo d'origine"), self.original)
        self.button(v, tr("Recadrer (non destructif)…"), self.crop_card)
        self.button(v, tr("Exporter la photo annotée…"), self.export_annotated)
        self.button(v, tr("Supprimer ce carton"), self.delete_card)
        help_ = QLabel(tr("Clic droit : retirer\nZoom : molette, pincement ou + / − · glisser le fond pour se déplacer\nImpact sélectionné : "
                          "flèches (0,1 mm), Maj+flèches (1 mm), Suppr\nOrange : à vérifier\nAprès avoir changé « Plombs tirés » : relancer la détection"))
        help_.setWordWrap(True)
        help_.setStyleSheet(f"color: {theme.MUTED}")
        v.addWidget(help_)
        side.setFixedWidth(340)
        h.addWidget(side)
        return w

    def view_column(self):
        """Barre d'image, carton et histogramme."""
        column = QVBoxLayout()
        bar = QHBoxLayout()
        for text, slot, keys, tip in ((tr("Zoom −"), lambda: self.canvas.zoom_by(1 / 1.5), "-", tr("Touche -")),
                                      (tr("Zoom +"), lambda: self.canvas.zoom_by(1.5), "+", tr("Touche +")),
                                      (tr("Ajuster"), self.canvas.fit, "0", tr("Image entière (touche 0)"))):
            b = self.button(bar, text, slot)
            b.setToolTip(tip)
            QShortcut(QKeySequence(keys), self, slot)
        bar.addStretch(1)
        self.render = QComboBox()
        for name in adjust.RENDERS:
            self.render.addItem(tr(name), name)
        self.render.currentIndexChanged.connect(lambda _: self.canvas.set_display(render=self.render.currentData()))
        bar.addWidget(self.render)
        self.histogram = adjust.Histogram()
        self.button(bar, tr("Niveaux auto"), self.auto_levels)
        self.button(bar, tr("Réinitialiser"), self.reset_display)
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
        form2 = QHBoxLayout()
        self.fields = {}
        for key, label in (("titre", tr("Titre")), ("lieu", tr("Lieu")), ("arme", tr("Arme")), ("plomb", tr("Plomb")), ("notes", tr("Notes"))):
            form.addWidget(QLabel(label))
            e = QLineEdit()
            e.editingFinished.connect(lambda k=key: self.save_session(k, self.fields[k].text()))
            self.fields[key] = e
            form.addWidget(e, 3 if key == "notes" else 2)
        for key, label, lo, hi in (("cote", tr("Carton (mm)"), 50, 600), ("distance", tr("Distance (m)"), 1, 100), ("calibre", tr("Calibre (mm)"), 2, 12)):
            form2.addWidget(QLabel(label))
            s = QDoubleSpinBox()
            s.setRange(lo, hi)
            s.setKeyboardTracking(False)
            s.valueChanged.connect(lambda val, k=key: self.save_session(k, val))
            self.fields[key] = s
            form2.addWidget(s)
        form2.addStretch(1)
        v.addLayout(form)
        v.addLayout(form2)
        body = QHBoxLayout()
        pick = QVBoxLayout()
        pick.addWidget(QLabel(tr("Cartons du groupement")))
        self.rlist = QListWidget()
        self.rlist.itemChanged.connect(lambda _: self.report_picked())
        pick.addWidget(self.rlist, 1)
        for text, on in ((tr("Toutes"), True), (tr("Aucune"), False)):
            self.button(pick, text, lambda o=on: self.report_all(o))
        pick.addWidget(QLabel(tr("Thème")))
        self.theme = QComboBox()
        self.theme.addItem(tr("Impression"), "print")
        self.theme.addItem(tr("Écran"), "screen")
        self.theme.setCurrentIndex(self.theme.findData(i18n.read_settings(self.store.root / "reglages.json").get("theme", "print")))
        self.theme.currentIndexChanged.connect(lambda _: (i18n.save_setting(self.store.root / "reglages.json", "theme", self.theme.currentData()),
                                                          self.show_report()))
        pick.addWidget(self.theme)
        pick.addWidget(QLabel(tr("Format")))
        self.format = QComboBox()
        self.format.addItem(tr("Complet"), "full")
        self.format.addItem(tr("Synthétique"), "short")
        self.format.currentIndexChanged.connect(lambda _: self.show_report())
        pick.addWidget(self.format)
        self.annex = QCheckBox(tr("Annexe méthodologique"))
        self.annex.setChecked(True)
        self.annex.toggled.connect(lambda _: self.show_report())
        pick.addWidget(self.annex)
        self.button(pick, tr("Fiche de séance…"), self.fiche)
        self.button(pick, tr("Contenu du rapport…"), self.report_content)
        self.button(pick, tr("Exporter en PDF…"), self.export_pdf, variant="primary", icon="export")
        box = QWidget()
        box.setLayout(pick)
        box.setFixedWidth(240)
        body.addWidget(box)
        self.report = QScrollArea()
        self.report.setWidgetResizable(True)
        self.report.setFrameShape(QScrollArea.NoFrame)
        self.report_box = QWidget()
        self.report_lay = QVBoxLayout(self.report_box)
        self.report_lay.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.report.setWidget(self.report_box)
        self.report_images, self.report_labels, self.report_doc = [], [], None
        body.addWidget(self.report, 1)
        v.addLayout(body, 1)
        self.report_off, self.report_sid = set(), None
        return w

    def synth_tab(self):
        w = QWidget()
        h = QHBoxLayout(w)
        side = QVBoxLayout()
        side.addWidget(QLabel(tr("Séances cumulées")))
        self.picker = QListWidget()
        self.picker.itemChanged.connect(lambda _: self.picked())
        side.addWidget(self.picker, 1)
        for text, choose in ((tr("Toutes"), lambda: {s["id"] for s in self.store.sessions()}),
                             (tr("Aucune"), set), (tr("Séance courante"), lambda: None)):
            self.button(side, text, lambda c=choose: self.pick(c()))
        box = QWidget()
        box.setLayout(side)
        box.setFixedWidth(230)
        h.addWidget(box)
        v = QVBoxLayout()
        options = QHBoxLayout()
        self.heat = QCheckBox(tr("Carte de chaleur"))
        self.issf = QCheckBox(tr("Sur cible ISSF"))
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
            it = QListWidgetItem(report.when(s["debut"]) + (tr(" · {n} pl.", n=st["n"]) if st else ""))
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
        img = draw.plot(shots, st, face="issf" if self.issf.isChecked() else "carton", heat=self.heat.isChecked(), side=cote, dark=theme.is_dark())
        size = max(300, min(self.tabs.width() - 260, self.tabs.height() - 130))
        self.synth.setPixmap(QPixmap.fromImage(img).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if not st:
            self.synth_text.setText(tr("Aucun impact : coche au moins une séance."))
            return
        # chaque séance est notée avec ses propres réglages, puis on moyenne par plomb
        mean = {face: sum(x[face]["moy"] * x["n"] for _, x, _ in picked) / st["n"] for face in scoring.FACES}
        text = tr("{s} séance(s) · {n} plombs · moyenne {card:.2f} (ISSF {issf:.2f}) · dérive {drift:.1f} mm à {clock} · R50 {r50:.1f} mm",
                  s=len(picked), n=st["n"], card=mean["carton"], issf=mean["issf"], drift=st["derive"], clock=st["cadran"], r50=st["r50"])
        if len({(s["distance"], s["cote"]) for s, _, _ in picked}) > 1:
            text += f"<br><span style='color:#D49B35'>{tr('Distances ou cartons différents : groupement peu comparable.')}</span>"
        self.synth_text.setText(text)

    def split_session(self):
        if not self.cid:
            return
        new = self.store.split_session(self.cid)
        if new is None:
            QMessageBox.information(self, tr("Scinder"),
                                    tr("Choisis le premier carton de la seconde séance (pas le premier de la liste)."))
            return
        self.reload_sessions(new)

    def merge_session(self):
        if not self.sid:
            return
        if self.store.previous_same_day(self.sid) is None:
            QMessageBox.information(self, tr("Fusionner"), tr("Pas de séance antérieure le même jour."))
            return
        if self.confirm(tr("Rattacher ces cartons à la séance précédente du même jour ?")):
            self.reload_sessions(self.store.merge_previous(self.sid))

    def progress_tab(self):
        area = QScrollArea()
        area.setWidgetResizable(True)
        self.progress = QLabel(alignment=Qt.AlignTop | Qt.AlignHCenter)
        area.setWidget(self.progress)
        return area

    def settings_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setAlignment(Qt.AlignTop)
        self.heading(v, tr("Apparence et langue"), "section")
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        appearance, dens = QComboBox(), QComboBox()
        for code, label in (("auto", tr("Système")), ("dark", tr("Sombre")), ("light", tr("Clair"))):
            appearance.addItem(label, code)
        for code, label in (("compact", tr("Compact")), ("standard", tr("Standard")), ("comfort", tr("Confort"))):
            dens.addItem(label, code)
        appearance.setCurrentIndex(appearance.findData(theme.mode))
        dens.setCurrentIndex(dens.findData(theme.density))
        appearance.activated.connect(lambda _: self.set_appearance(appearance.currentData()))
        dens.activated.connect(lambda _: self.set_density(dens.currentData()))
        form.addRow(tr("Langue"), self.language)
        form.addRow(tr("Apparence"), appearance)
        form.addRow(tr("Densité"), dens)
        form.addRow(tr("Côté du carton (mm)"), self.side)
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        v.addLayout(form)
        self.heading(v, tr("Données"), "section")
        v.addWidget(QLabel(tr("Dossier des données : {path}", path=self.store.root)))
        self.keep = QCheckBox(tr("Conserver la photo d'origine quand je valide un carton"))
        self.keep.setToolTip(tr("Sinon la validation réduit les images pour économiser de la place (irréversible)."))
        self.keep.setChecked(self.store.keep_originals)
        self.keep.toggled.connect(self.set_keep)
        v.addWidget(self.keep)
        self.storage = QLabel()
        v.addWidget(self.storage)
        for text, slot in ((tr("Sauvegarder la base…"), self.backup), (tr("Vérifier une sauvegarde…"), self.check_backup),
                           (tr("Restaurer une sauvegarde dans un nouveau dossier…"), self.restore),
                           (tr("Diagnostic de la base et des fichiers"), self.diagnose),
                           (tr("Vider la corbeille…"), self.empty_trash),
                           (tr("Exporter tout en CSV…"), self.export_csv), (tr("Exporter tout en JSON…"), self.export_json)):
            b = self.button(v, text, slot)
            b.setMaximumWidth(420)
        self.labels_box = extras.LabelsBox(self.store)
        self.refs_box = extras.ReferencesBox(self.store)
        v.addWidget(self.labels_box)
        v.addWidget(self.refs_box)
        self.weapons = QLabel()
        v.addWidget(self.weapons)
        self.refresh_storage()
        return w

    def refresh_storage(self):
        size = lambda p: sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1e6 if p.exists() else 0
        self.storage.setText(tr("Occupation : {total:.1f} Mo, dont corbeille {trash:.1f} Mo ({n} éléments)",
                                total=size(self.store.root), trash=size(self.store.root / "corbeille"), n=len(self.store.trash_list())))
        self.refresh_weapons()

    def refresh_weapons(self):
        self.weapons.setText(tr("Coups tirés par arme : ") + " · ".join(f"{a} {n}" for a, n in self.store.shots_by_weapon()))

    def set_keep(self, on):
        self.store.keep_originals = on
        i18n.save_setting(self.store.root / "reglages.json", "originaux", on)

    def fiche(self):
        if self.sid and extras.FicheDialog(self.store, self.sid, self).exec():
            self.refresh_views()

    def report_content(self):
        if extras.OptionsDialog(self.store, self).exec():
            self.show_report()

    def crop_card(self):
        if self.cid and extras.CropDialog(self.store, self.cid, self).exec():
            self.refresh_views()

    def export_annotated(self):
        if not self.cid:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("Exporter"), f"carton_{self.cid}_annote.png", "PNG (*.png)")
        if path:
            image = report.annotated_image(self.store, self.cid, extras.labels(self.store)[extras.current_label(self.store)])
            if not image.save(path):
                QMessageBox.warning(self, tr("Exporter"), tr("Écriture impossible ({error}).", error=path))

    def check_backup(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Vérifier une sauvegarde…"), "", "Zip (*.zip)")
        if path:
            problems = verify_backup(path)
            QMessageBox.information(self, tr("Sauvegarde"), tr("Sauvegarde intègre.") if not problems else "\n".join(problems))

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Restaurer une sauvegarde dans un nouveau dossier…"), "", "Zip (*.zip)")
        if not path:
            return
        dest = QFileDialog.getExistingDirectory(self, tr("Dossier de destination (vide)"))
        if dest:
            try:
                restore_backup(path, dest)
                QMessageBox.information(self, tr("Sauvegarde"), tr("Restaurée dans {path}. Pour l'utiliser, lancez le logiciel avec MULTIPASS_HOME=\"{path}\".", path=dest))
            except Exception as e:
                QMessageBox.warning(self, tr("Sauvegarde"), str(e))

    def diagnose(self):
        d = self.store.diagnostic()
        lines = [tr("Base : {state}", state=d["base"])]
        lines += [tr("Fichier manquant : {name}", name=n) for n in d["manquants"][:15]]
        lines += [tr("Fichier orphelin : {name}", name=n) for n in d["orphelins"][:15]]
        if d["ok"] and not d["orphelins"]:
            lines.append(tr("Aucune anomalie."))
        QMessageBox.information(self, tr("Diagnostic"), "\n".join(lines))

    def empty_trash(self):
        if self.store.trash_list() and self.confirm(tr("Vider définitivement la corbeille ? Les photos supprimées seront perdues.")):
            self.store.empty_trash()
            self.refresh_storage()

    # ----- données -----
    def reload_sessions(self, select=None):
        self.sessions.blockSignals(True)
        self.sessions.clear()
        needle = self.search.text().strip().lower()
        rows = [s for s in self.store.sessions()
                if not needle or needle in " ".join(str(s[k] or "") for k in ("debut", "titre", "lieu", "notes", "arme", "plomb")).lower()
                or needle in report.when(s["debut"]).lower()]
        for s in rows:
            st = self.store.analyse(s["id"])[0]
            text = report.when(s["debut"]) + ("\n" + tr("{n} plombs · moy. {mean:.2f}", n=st["n"], mean=st["carton"]["moy"]) if st else "")
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, s["id"])
            self.sessions.addItem(it)
        self.sessions.blockSignals(False)
        self.empty.setText("" if rows else (tr("Aucun résultat pour cette recherche.") if needle else
                                           tr("Aucune séance pour l'instant. Importe les photos de tes cartons pour commencer.")))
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
        twin = tr(" · ⧉ doublon ?") if c["id"] in self.twins else ""
        return tr("{flag}  Carton {n} · {time}\n     {count}/{expected} impacts{twin}", flag=flag, n=n,
                  time=report.when(c["prise"], "%H:%M"), count=count, expected=c["attendus"], twin=twin)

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
        lines = [tr("<b>{n} impacts</b> sur {expected}", n=len(rows), expected=c["attendus"])]
        if len(rows) != c["attendus"]:
            lines.append(f"<span style='color:#D49B35'>{tr('Compte différent : à corriger.')}</span>")
        if st:
            lines += [tr("Carton : <b>{total}</b> ({dec:.1f})", total=st["carton"]["total"], dec=st["carton"]["dec"]),
                      tr("Éq. ISSF : <b>{total}</b> ({dec:.1f})", total=st["issf"]["total"], dec=st["issf"]["dec"]),
                      tr("Dérive : {drift:.1f} mm à {clock}", drift=st["derive"], clock=st["cadran"]), f"R50 : {st['r50']:.1f} mm", ""]
            for i, r in enumerate(rows, 1):
                a = scoring.score(r["x"], r["y"], "carton", s["calibre"], s["distance"], s["cote"])
                b = scoring.score(r["x"], r["y"], "issf", s["calibre"], s["distance"], s["cote"])
                conf = tr("confiance {c:.0%}", c=r["confiance"] if r["confiance"] is not None else 1.0) + (" " + tr("(manuel)") if r["manuel"] else "")
                line = f"{i}. {a[1]:.1f} · ISSF {b[1]:.1f} · {conf}"
                lines.append(f"<span style='color:#D49B35'>{line}</span>" if r["douteux"] else line)
        geom = json.loads(c["geom"])
        lines.append("<br>" + tr("Calibrage degré 2 : {a:.2f} → {b:.2f} mm", a=geom["rms"][0], b=geom["rms"][1])
                     + "<br>" + tr("Centre sur la photo : {x:.0f} × {y:.0f} px", x=geom["center"][0], y=geom["center"][1]))
        if c["source_date"] != "photo":
            lines.append(f"<i>{tr('Heure reprise du fichier : vérifie-la.')}</i>")
        hits = self.twins.get(self.cid, [])
        lines[1:1] = [f"<span style='color:#E0786F'><b>{doublons.describe(self.store, h)}</b></span>" for h in hits]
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
        box = QMessageBox(QMessageBox.Question, tr("Confirmer"), text, parent=self)
        yes = box.addButton(tr("Oui"), QMessageBox.YesRole)
        box.addButton(tr("Non"), QMessageBox.NoRole)
        box.exec()
        return box.clickedButton() is yes

    def redetect(self):
        if self.cid and self.confirm(tr("Remplacer les impacts actuels par une nouvelle détection ?")):
            self.store.redetect(self.cid)
            self.open_card(self.cid)
            self.card_changed()

    def original(self):
        if self.cid:
            label = QLabel()
            pix = QPixmap(str(self.store.root / self.store.card(self.cid)["photo"]))
            label.setPixmap(pix.scaled(900, 800, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            label.setWindowTitle(tr("Photo d'origine"))
            label.show()
            self._photo = label

    def delete_card(self):
        if self.cid and self.confirm(tr("Supprimer ce carton ? Ses photos vont dans la corbeille.")):
            self.store.delete_card(self.cid)
            self.reload_sessions(self.sid)
            self.refresh_storage()

    def delete_session(self):
        if self.sid and self.confirm(tr("Supprimer cette séance ? Ses photos vont dans la corbeille.")):
            self.store.delete_session(self.sid)
            self.reload_sessions()
            self.refresh_storage()

    def import_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Photos des cartons"), "",
                                                "Images (*.jpg *.jpeg *.png *.heic *.HEIC *.JPG *.JPEG *.PNG)")
        if paths:
            self.do_import(paths)

    def do_import(self, paths):
        bar = QProgressDialog(tr("Analyse des cartons…"), None, 0, len(paths), self)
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
                    messages.append(tr("Photo de {time} : {what}.", time=report.when(card["prise"], "%H:%M"),
                                       what=doublons.describe(self.store, hit)))
        self.reload_sessions(sid)
        self.tabs.setCurrentIndex(0)
        if messages:
            QMessageBox.information(self, tr("Import"), "\n".join(messages))

    def refresh_views(self):
        tab = self.tabs.currentIndex()
        if tab == 1:
            self.fill_report_cards()
            self.show_report()
        elif tab == 2:
            self.show_cumulated()
        elif tab == 3:
            self.progress.setPixmap(self.progress_image())
        elif tab == 4:
            self.events_tab.refresh()
        elif tab == 5:
            self.compare_tab.fill()

    def fill_report_cards(self):
        if self.sid != self.report_sid:
            self.report_off, self.report_sid = set(), self.sid
        self.rlist.blockSignals(True)
        self.rlist.clear()
        for n, c in enumerate(self.store.cards(self.sid) if self.sid else [], 1):
            it = QListWidgetItem(f"{tr('Carton')} {n} · {report.when(c['prise'], '%H:%M')}")
            it.setData(Qt.UserRole, c["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if c["id"] in self.report_off else Qt.Checked)
            self.rlist.addItem(it)
        self.rlist.blockSignals(False)

    def report_only(self):
        return None if not self.report_off else {c["id"] for c in self.store.cards(self.sid)} - self.report_off

    def show_report(self):
        for lab in self.report_labels:
            lab.deleteLater()
        self.report_labels, self.report_images, self.report_doc = [], [], None
        if not self.sid:
            return
        bar = self.report.verticalScrollBar()
        keep = bar.value()
        theme = self.theme.currentData()
        self.report_doc = report.build(self.store, self.sid, only=self.report_only(), theme=theme, mode=self.format.currentData(), annex=self.annex.isChecked(),
                                       options=extras.report_options(self.store))
        self.report_images = self.report_doc.images()
        self.report_box.setStyleSheet("background: %s;" % ("#2A2F36" if theme == "print" else "#0A121F"))
        for _ in self.report_images:
            lab = QLabel()
            lab.setAlignment(Qt.AlignCenter)
            self.report_lay.addWidget(lab)
            self.report_labels.append(lab)
        self.fit_report()
        self.report.verticalScrollBar().setValue(keep)

    def fit_report(self):
        width = max(400, min(1240, self.report.viewport().width() - 40))
        for lab, img in zip(self.report_labels, self.report_images):
            lab.setPixmap(QPixmap.fromImage(img.scaledToWidth(width, Qt.SmoothTransformation)))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "report_images", None):
            self.fit_report()

    def report_picked(self):
        self.report_off = {self.rlist.item(i).data(Qt.UserRole) for i in range(self.rlist.count())
                           if self.rlist.item(i).checkState() != Qt.Checked}
        self.show_report()

    def report_all(self, on):
        for i in range(self.rlist.count()):
            self.rlist.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def progress_image(self):
        rows = [(s, self.store.analyse(s["id"])[0]) for s in reversed(self.store.sessions())]
        rows = [(s, st) for s, st in rows if st]
        labels = [report.when(s["debut"], "%d/%m") for s, _ in rows]
        charts = [(tr("Moyenne par plomb (carton)"), [st["carton"]["moy"] for _, st in rows]),
                  (tr("Moyenne par plomb (équivalent ISSF)"), [st["issf"]["moy"] for _, st in rows]),
                  (tr("Dérive du point moyen (mm)"), [st["derive"] for _, st in rows]),
                  (tr("Groupement R50 (mm) : plus bas = mieux"), [st["r50"] for _, st in rows])]
        images = [draw.line_chart(t, labels, v) for t, v in charts]
        out = QImage(900, 240 * len(images), QImage.Format_ARGB32)
        out.fill(QColor("#17263B"))
        p = QPainter(out)
        for i, im in enumerate(images):
            p.drawImage(0, 240 * i, im)
        p.end()
        return QPixmap.fromImage(out)

    def export_pdf(self):
        if not self.sid:
            return
        name = tr("Compte rendu {date}.pdf", date=report.when(self.store.session(self.sid)["debut"], "%Y-%m-%d"))
        path, _ = QFileDialog.getSaveFileName(self, tr("Exporter"), name, "PDF (*.pdf)")
        if path:
            report.export_pdf(self.store, self.sid, path, self.report_only(), self.format.currentData(), self.annex.isChecked(),
                              extras.report_options(self.store))
            self.show_report()

    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Exporter"), "tirs.csv", "CSV (*.csv)")
        if path:
            self.store.export_csv(path)

    def export_json(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Exporter"), "tirs.json", "JSON (*.json)")
        if path:
            self.store.export_json(path)

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Sauvegarder"), "stand_sauvegarde.zip", "Zip (*.zip)")
        if path:
            try:
                self.store.backup(path)
                QMessageBox.information(self, tr("Sauvegarde"), tr("Sauvegarde vérifiée : {n} anomalie(s).", n=len(verify_backup(path))))
            except OSError as e:
                QMessageBox.warning(self, tr("Sauvegarde"), tr("Écriture impossible ({error}).", error=e))


def start(store, previous=None):
    """Ouvre la fenêtre dans la langue choisie ; remplace la précédente le cas échéant."""
    code = i18n.choose(store.root / "reglages.json", QLocale.system().name())
    QLocale.setDefault(QLocale(i18n.LOCALES[code]))
    w = Window(store)
    saved = i18n.read_settings(store.root / "reglages.json").get("fenetre")
    if saved and not previous:
        w.restoreGeometry(QByteArray.fromHex(saved.encode()))
    if previous:
        w.setGeometry(previous.geometry())
        w.chosen = previous.chosen
        if previous.sid:
            w.reload_sessions(previous.sid)
            w.reload_cards(previous.cid)
        w.tabs.setCurrentIndex(previous.tabs.currentIndex())
    w.show()
    if previous:
        previous.hide()
        previous.deleteLater()
    QApplication.instance().window = w
    return w


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Multipass Target Analyzer")
    store = Store()
    cfg = i18n.read_settings(store.root / "reglages.json")
    theme.apply(app, cfg.get("apparence", "dark"), cfg.get("densite", "standard"))
    app.setWindowIcon(QIcon(logo.pixmap(256)))
    start(store)
    sys.exit(app.exec())
