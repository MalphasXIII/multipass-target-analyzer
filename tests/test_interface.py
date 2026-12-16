"""Fumée de l'interface : tous les onglets s'ouvrent, les fenêtres de saisie enregistrent."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from multipass import app as A, extras, i18n, store as st, theme
from test_bout_en_bout import synthetic_photo

qt = QApplication.instance() or QApplication([])
theme.apply(qt)
tmp = Path(tempfile.mkdtemp())
s = st.Store(tmp / "base")
synthetic_photo(tmp / "a.jpg")
sid, _ = s.import_photos([tmp / "a.jpg"])
cid = s.cards(sid)[0]["id"]
for code in ("fr", "en", "hi"):
    i18n.current = code
    w = A.Window(s)
    w.reload_sessions(sid)
    for i in range(w.tabs.count()):
        w.tabs.setCurrentIndex(i)
        qt.processEvents()
    w.search.setText("zzz")
    assert w.sessions.count() == 0
    w.search.setText("")
    assert w.sessions.count() == 1
    w.close()
i18n.current = "fr"

d = extras.FicheDialog(s, sid)
d.edits["optique"].setText("Lunette 6x")
d.nums["vitesse"][1].setChecked(False)
d.nums["vitesse"][0].setValue(155)
d.add_custom("Vent latéral", "faible")
s.champ_add("Vent latéral")
d.save()
row = s.session(sid)
assert row["optique"] == "Lunette 6x" and row["vitesse"] == 155 and dict(s.champ_values(sid))["Vent latéral"] == "faible"

o = extras.OptionsDialog(s)
o.boxes["detail"].setChecked(False)
o.save()
assert extras.report_options(s)["detail"] is False and extras.report_options(s)["fiche"] is True

c = extras.CropDialog(s, cid)
c.m["g"].setValue(10)
c.save()
assert s.crop(cid)[0] == 0.1
extras.CropDialog(s, cid).reset()
assert s.crop(cid) is None

# navigation latérale synchronisée, apparence et densité
w = A.Window(s)
w.nav.setCurrentRow(6)
assert w.tabs.currentIndex() == 6 and not w.tabs.tabBar().isVisible()
w.tabs.setCurrentIndex(2)
assert w.nav.item(w.nav.currentRow()).data(Qt.UserRole) == 2
w.set_appearance("light")
assert theme.mode == "light" and theme.is_dark() is False
QApplication.instance().window.set_density("compact")
assert theme.density == "compact"
w2 = QApplication.instance().window
w2.set_appearance("dark")
w2.close()
assert w2.empty is not None

# export PDF tel que le bouton l'appelle (régression : options transmises)
s.set("carton", cid, "valide", 1)
w = A.Window(s)
w.reload_sessions(sid)
A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(tmp / "bouton.pdf"), ""))
w.export_pdf()
assert (tmp / "bouton.pdf").stat().st_size > 5000
w.close()

lab = extras.LabelsBox(s)
lab.edit.setPlainText("{date} {total}")
i18n.save_setting(s.root / "reglages.json", "etiquettes", {"Perso": "{date} {total}"})
assert "Perso" in extras.labels(s)
print("OK")
