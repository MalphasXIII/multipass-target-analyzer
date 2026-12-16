"""Fenêtres et onglets complémentaires : fiche de séance, contenu du rapport, recadrage, événements, comparaison, étiquettes, références."""
from PySide6.QtCore import QDate, QUrl, Qt
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
                               QScrollArea, QVBoxLayout, QWidget)

from . import i18n, report, scoring
from .i18n import tr

OPTION_LABELS = [("fiche", "Matériel et conditions"), ("balistique", "Réglage et balistique"), ("mesures", "Mesures de groupement"),
                 ("observations", "Observations"), ("detail", "Détail des cartons"), ("qualite", "Qualité des photos et de la reconnaissance"),
                 ("controles", "Contrôles de cohérence et conformité"), ("modifications", "Journal des modifications"),
                 ("historique", "Historique et versions"), ("notes", "Notes")]


def settings_path(store):
    return store.root / "reglages.json"


def report_options(store):
    return {**report.DEFAULT_OPTIONS, **i18n.read_settings(settings_path(store)).get("rapport", {})}


def labels(store):
    return {**report.DEFAULT_LABELS, **i18n.read_settings(settings_path(store)).get("etiquettes", {})}


def current_label(store):
    all_ = labels(store)
    name = i18n.read_settings(settings_path(store)).get("etiquette", "Standard")
    return name if name in all_ else "Standard"


class FicheDialog(QDialog):
    """Fiche de séance : matériel, munition, balistique, conditions, ressenti et champs personnalisés (F06)."""
    TEXT = [("arme", "Arme"), ("optique", "Optique"), ("zerotage", "Zérotage"), ("plomb", "Plomb"), ("munition", "Munition"), ("lot", "Lot"),
            ("vent", "Vent"), ("lumiere", "Luminosité"), ("ressenti", "Ressenti")]
    NUM = [("vitesse", "Vitesse initiale (m/s)", 0, 2000, 0), ("bc", "Coefficient balistique", 0, 2, 3), ("temperature", "Température (°C)", -40, 60, 0),
           ("clic", "Valeur d'un clic", 0.01, 10, 3)]

    def __init__(self, store, sid, parent=None):
        super().__init__(parent)
        self.store, self.sid = store, sid
        self.setWindowTitle(tr("Fiche de séance"))
        s = store.session(sid)
        self.form = QFormLayout(self)
        self.edits, self.nums, self.custom = {}, {}, {}
        for key, label in self.TEXT:
            e = QLineEdit(s[key] or "")
            self.edits[key] = e
            self.form.addRow(tr(label), e)
        for key, label, lo, hi, dec in self.NUM:
            box = QDoubleSpinBox()
            box.setRange(lo - (hi - lo) * 0.0, hi)
            box.setDecimals(dec)
            none = QCheckBox(tr("non renseigné"))
            val = s[key]
            none.setChecked(val is None and key != "clic")
            box.setValue(val if val is not None else lo)
            box.setEnabled(not none.isChecked())
            none.toggled.connect(lambda on, b=box: b.setEnabled(not on))
            row = QHBoxLayout()
            row.addWidget(box)
            if key != "clic":
                row.addWidget(none)
            self.nums[key] = (box, none)
            self.form.addRow(tr(label), row)
        self.model = QComboBox()
        self.model.addItems(["G1", "G7"])
        self.model.setCurrentText(s["bc_modele"] or "G1")
        self.unit = QComboBox()
        self.unit.addItems(["MOA", "MIL"])
        self.unit.setCurrentText(s["clic_unite"] or "MOA")
        self.form.addRow(tr("Modèle du coefficient"), self.model)
        self.form.addRow(tr("Unité du clic"), self.unit)
        self.fields_at = self.form.rowCount()
        for nom, val in store.champ_values(sid):
            self.add_custom(nom, val)
        add = QPushButton(tr("Ajouter un champ personnalisé…"))
        add.clicked.connect(self.new_field)
        self.form.addRow(add)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        self.form.addRow(bb)

    def add_custom(self, nom, val=""):
        e = QLineEdit(val)
        self.custom[nom] = e
        self.form.insertRow(self.fields_at + len(self.custom) - 1, nom, e)

    def new_field(self):
        nom, ok = QInputDialog.getText(self, tr("Champ personnalisé"), tr("Nom du champ"))
        if ok and nom.strip() and nom.strip() not in self.custom:
            self.store.champ_add(nom)
            self.add_custom(nom.strip())

    def save(self):
        st = self.store
        for key, e in self.edits.items():
            st.set("session", self.sid, key, e.text())
        for key, (box, none) in self.nums.items():
            st.set("session", self.sid, key, None if none.isChecked() and key != "clic" else box.value())
        st.set("session", self.sid, "bc_modele", self.model.currentText())
        st.set("session", self.sid, "clic_unite", self.unit.currentText())
        ids = {c["nom"]: c["id"] for c in st.champs()}
        for nom, e in self.custom.items():
            st.champ_set(self.sid, ids[nom], e.text())
        self.accept()


class OptionsDialog(QDialog):
    """Choix des blocs du rapport (F12)."""
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle(tr("Contenu du rapport"))
        v = QVBoxLayout(self)
        cur = report_options(store)
        self.boxes = {}
        for key, label in OPTION_LABELS:
            b = QCheckBox(tr(label))
            b.setChecked(cur[key])
            self.boxes[key] = b
            v.addWidget(b)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def save(self):
        i18n.save_setting(settings_path(self.store), "rapport", {k: b.isChecked() for k, b in self.boxes.items()})
        self.accept()


class CropDialog(QDialog):
    """Recadrage non destructif : marges en % ; les fichiers ne sont pas modifiés (F03)."""
    def __init__(self, store, cid, parent=None):
        super().__init__(parent)
        self.store, self.cid = store, cid
        self.setWindowTitle(tr("Recadrer (non destructif)"))
        form = QFormLayout(self)
        box = store.crop(cid) or [0, 0, 1, 1]
        self.m = {}
        for key, label, v in (("g", "Marge gauche (%)", box[0]), ("h", "Marge haut (%)", box[1]), ("d", "Marge droite (%)", 1 - box[2]),
                              ("b", "Marge bas (%)", 1 - box[3])):
            s = QSpinBox()
            s.setRange(0, 40)
            s.setValue(round(v * 100))
            self.m[key] = s
            form.addRow(tr(label), s)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        reset = bb.addButton(tr("Retirer le recadrage"), QDialogButtonBox.ResetRole)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        reset.clicked.connect(self.reset)
        form.addRow(bb)

    def save(self):
        m = {k: s.value() / 100 for k, s in self.m.items()}
        try:
            self.store.set_crop(self.cid, (m["g"], m["h"], 1 - m["d"], 1 - m["b"]))
        except ValueError as e:
            QMessageBox.warning(self, tr("Recadrer"), str(e))
            return
        self.accept()

    def reset(self):
        self.store.set_crop(self.cid, None)
        self.accept()


class EventsTab(QWidget):
    """Événements : regroupement de séances, historique filtrable, notes, export groupé (F04, F05, F08, F09)."""
    def __init__(self, win):
        super().__init__()
        self.win, self.store = win, win.store
        h = QHBoxLayout(self)
        left = QVBoxLayout()
        self.text = QLineEdit()
        self.text.setPlaceholderText(tr("Rechercher (nom, notes)…"))
        self.since, self.until = QLineEdit(), QLineEdit()
        self.since.setPlaceholderText(tr("Depuis AAAA-MM-JJ"))
        self.until.setPlaceholderText(tr("Jusqu'au AAAA-MM-JJ"))
        self.arme = QLineEdit()
        self.arme.setPlaceholderText(tr("Arme"))
        for w in (self.text, self.since, self.until, self.arme):
            w.textChanged.connect(lambda _: self.refresh())
            left.addWidget(w)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(lambda *_: self.show_event())
        left.addWidget(self.list, 1)
        win.button(left, tr("Nouvel événement…"), self.create)
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(280)
        h.addWidget(lw)
        right = QVBoxLayout()
        form = QFormLayout()
        self.name, self.date = QLineEdit(), QLineEdit()
        self.name.editingFinished.connect(lambda: self.save("nom", self.name.text()))
        self.date.editingFinished.connect(lambda: self.save("debut", self.date.text()))
        form.addRow(tr("Nom"), self.name)
        form.addRow(tr("Date"), self.date)
        right.addLayout(form)
        right.addWidget(QLabel(tr("Notes de l'événement")))
        self.notes = QPlainTextEdit()
        self.notes.setMaximumHeight(110)
        self.notes.textChanged.connect(lambda: self.save("notes", self.notes.toPlainText()))
        right.addWidget(self.notes)
        right.addWidget(QLabel(tr("Séances de l'événement")))
        self.members = QListWidget()
        right.addWidget(self.members, 1)
        win.button(right, tr("Ajouter la séance ouverte à cet événement"), self.add_current)
        win.button(right, tr("Retirer la séance sélectionnée"), self.remove_selected)
        win.button(right, tr("Exporter l'événement (PDF + photos annotées)…"), self.export)
        win.button(right, tr("Supprimer l'événement (les séances restent)"), self.delete)
        self.summary = QLabel()
        right.addWidget(self.summary)
        h.addLayout(right, 1)
        self._loading = False
        self.refresh()

    def eid(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def refresh(self, select=None):
        keep = select or self.eid()
        self.list.blockSignals(True)
        self.list.clear()
        for e in self.store.events(self.text.text(), self.since.text().strip(), self.until.text().strip(), self.arme.text()):
            it = QListWidgetItem(f"{e['nom']}\n{e['debut'][:10]} · " + tr("{s} séance(s) · {n} impacts", s=e["seances"], n=e["impacts"]))
            it.setData(Qt.UserRole, e["id"])
            self.list.addItem(it)
            if e["id"] == keep:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        self.show_event()

    def show_event(self):
        self._loading = True
        eid = self.eid()
        for w in (self.name, self.date, self.notes, self.members):
            w.setEnabled(eid is not None)
        self.members.clear()
        if eid is None:
            self.name.clear(), self.date.clear(), self.notes.clear()
            self.summary.clear()
        else:
            e = self.store.q("SELECT * FROM evenement WHERE id=?", eid)[0]
            self.name.setText(e["nom"]), self.date.setText(e["debut"]), self.notes.setPlainText(e["notes"])
            tot = 0
            for s in self.store.event_sessions(eid):
                st = self.store.analyse(s["id"])[0]
                tot += st["n"] if st else 0
                it = QListWidgetItem(f"{report.when(s['debut'])} · {s['arme']} · " + (tr("{n} plombs · moy. {m:.2f}", n=st["n"], m=st["carton"]["moy"]) if st else tr("aucun impact")))
                it.setData(Qt.UserRole, s["id"])
                self.members.addItem(it)
            self.summary.setText(tr("{n} plombs au total", n=tot))
        self._loading = False

    def save(self, field, value):
        if self._loading or self.eid() is None:
            return
        self.store.event_set(self.eid(), field, value)

    def create(self):
        nom, ok = QInputDialog.getText(self, tr("Nouvel événement"), tr("Nom (match, entraînement…)"))
        if ok:
            self.refresh(self.store.event_create(nom, QDate.currentDate().toString("yyyy-MM-dd")))

    def add_current(self):
        if self.eid() and self.win.sid:
            self.store.event_assign(self.win.sid, self.eid())
            self.refresh()

    def remove_selected(self):
        it = self.members.currentItem()
        if it:
            self.store.event_assign(it.data(Qt.UserRole), None)
            self.refresh()

    def delete(self):
        if self.eid() and self.win.confirm(tr("Supprimer cet événement ? Les séances ne sont pas supprimées.")):
            self.store.event_delete(self.eid())
            self.refresh()

    def export(self):
        if not self.eid():
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("Exporter"), "evenement.zip", "Zip (*.zip)")
        if path:
            try:
                n = report.export_event(self.store, self.eid(), path, template=labels(self.store)[current_label(self.store)])
                QMessageBox.information(self, tr("Exporter"), tr("{n} fichiers exportés.", n=n))
            except OSError as e:
                QMessageBox.warning(self, tr("Exporter"), tr("Écriture impossible ({error}).", error=e))


class CompareTab(QWidget):
    """Deux cartons côte à côte, avec leurs mesures (F11)."""
    def __init__(self, win):
        super().__init__()
        self.win, self.store = win, win.store
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        self.sides = []
        for _ in range(2):
            col = QVBoxLayout()
            combo = QComboBox()
            combo.currentIndexChanged.connect(lambda _=0: self.show_pair())
            img = QLabel(alignment=Qt.AlignCenter)
            info = QLabel(alignment=Qt.AlignTop)
            info.setWordWrap(True)
            col.addWidget(combo)
            col.addWidget(img, 1)
            col.addWidget(info)
            row.addLayout(col, 1)
            self.sides.append((combo, img, info))
        v.addLayout(row)
        self.diff = QLabel(alignment=Qt.AlignCenter)
        v.addWidget(self.diff)
        self.fill()

    def fill(self):
        for combo, _, _ in self.sides:
            combo.blockSignals(True)
            combo.clear()
            for s in self.store.sessions():
                for c in self.store.cards(s["id"]):
                    combo.addItem(f"{report.when(c['prise'])} · C{c['id']}", c["id"])
            combo.blockSignals(False)
        if self.sides[1][0].count() > 1:
            self.sides[1][0].setCurrentIndex(1)
        self.show_pair()

    def show_pair(self):
        stats = []
        for combo, img, info in self.sides:
            cid = combo.currentData()
            if cid is None:
                img.clear(), info.clear()
                stats.append(None)
                continue
            c = self.store.card(cid)
            s = self.store.session(c["session_id"])
            pts = [(r["x"], r["y"]) for r in self.store.shots(cid)]
            st = scoring.stats(pts, s["calibre"], s["distance"], s["cote"]) if pts else None
            pix = QPixmap.fromImage(report.card_image(self.store, c, s["calibre"], st, crop=True))
            img.setPixmap(pix.scaled(520, 520, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            info.setText(tr("{arme} · {munition} · {dist:g} m", arme=s["arme"] or "n.d.", munition=s["munition"] or "n.d.", dist=s["distance"]) + "\n" + (
                tr("{n} plombs · moy. {m:.2f} · dérive {d:.1f} mm · R50 {r:.1f} · R95 {r95:.1f} mm", n=st["n"], m=st["carton"]["moy"], d=st["derive"],
                   r=st["r50"], r95=st["r95"]) if st else tr("aucun impact")))
            stats.append(st)
        a, b = stats
        self.diff.setText(tr("Écart (droite − gauche) : moyenne {m:+.2f} · R50 {r:+.1f} mm · dérive {d:+.1f} mm", m=b["carton"]["moy"] - a["carton"]["moy"],
                             r=b["r50"] - a["r50"], d=b["derive"] - a["derive"]) if a and b else "")


class LabelsBox(QWidget):
    """Modèles d'étiquettes pour les photos annotées (F01, F07)."""
    def __init__(self, store):
        super().__init__()
        self.store = store
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(QLabel(tr("Modèles d'étiquette des photos annotées")))
        self.combo = QComboBox()
        self.combo.currentIndexChanged.connect(self.load)
        v.addWidget(self.combo)
        self.edit = QPlainTextEdit()
        self.edit.setMaximumHeight(110)
        v.addWidget(self.edit)
        v.addWidget(QLabel(tr("Champs : {date} {heure} {titre} {lieu} {arme} {optique} {munition} {lot} {distance} {calibre} {total} {moyenne} {derive} {cadran} {r50} {r95} {vent} {temperature} + vos champs personnalisés")))
        row = QHBoxLayout()
        for text, slot in ((tr("Enregistrer sous…"), self.save_as), (tr("Supprimer ce modèle"), self.delete)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        v.addLayout(row)
        self.fill()

    def fill(self):
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItems(list(labels(self.store)))
        self.combo.setCurrentText(current_label(self.store))
        self.combo.blockSignals(False)
        self.edit.setPlainText(labels(self.store)[self.combo.currentText()])

    def load(self):
        name = self.combo.currentText()
        if name:
            i18n.save_setting(settings_path(self.store), "etiquette", name)
            self.edit.setPlainText(labels(self.store)[name])

    def save_as(self):
        name, ok = QInputDialog.getText(self, tr("Modèle"), tr("Nom du modèle"), text=self.combo.currentText())
        if ok and name.strip():
            custom = i18n.read_settings(settings_path(self.store)).get("etiquettes", {})
            custom[name.strip()] = self.edit.toPlainText()
            i18n.save_setting(settings_path(self.store), "etiquettes", custom)
            i18n.save_setting(settings_path(self.store), "etiquette", name.strip())
            self.fill()

    def delete(self):
        custom = i18n.read_settings(settings_path(self.store)).get("etiquettes", {})
        if custom.pop(self.combo.currentText(), None) is not None:
            i18n.save_setting(settings_path(self.store), "etiquettes", custom)
            i18n.save_setting(settings_path(self.store), "etiquette", "Standard")
            self.fill()


class ReferencesBox(QWidget):
    """Bibliothèque de documents de référence (cartons modèles, fiches, notices) (F10)."""
    def __init__(self, store):
        super().__init__()
        self.store = store
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(QLabel(tr("Documents de référence")))
        self.list = QListWidget()
        self.list.setMaximumHeight(120)
        self.list.itemDoubleClicked.connect(self.open)
        v.addWidget(self.list)
        row = QHBoxLayout()
        for text, slot in ((tr("Ajouter…"), self.add), (tr("Ouvrir"), self.open), (tr("Supprimer"), self.delete)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=slot: f())
            row.addWidget(b)
        v.addLayout(row)
        self.fill()

    def fill(self):
        self.list.clear()
        for r in self.store.references():
            it = QListWidgetItem(r["nom"])
            it.setData(Qt.UserRole, r["id"])
            self.list.addItem(it)

    def add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Documents de référence"))
        for p in paths:
            self.store.reference_add(p)
        self.fill()

    def current(self):
        it = self.list.currentItem()
        return self.store.q("SELECT * FROM reference WHERE id=?", it.data(Qt.UserRole))[0] if it else None

    def open(self, *_):
        r = self.current()
        if r:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.root / r["fichier"])))

    def delete(self):
        r = self.current()
        if r:
            self.store.reference_delete(r["id"])
            self.fill()
