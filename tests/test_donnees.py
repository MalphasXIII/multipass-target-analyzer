"""Intégrité des données : migrations, sauvegarde/restauration, corbeille, diagnostic, rapport avec fichier absent."""
import os
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication

from multipass import i18n, report, store as st
from test_bout_en_bout import synthetic_photo

app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())


def fresh(name):
    s = st.Store(tmp / name)
    synthetic_photo(tmp / f"{name}.jpg")
    sid, msgs = s.import_photos([tmp / f"{name}.jpg"])
    assert sid, msgs
    return s, sid, s.cards(sid)[0]["id"]


# 1. base neuve : version de schéma à jour, pas de copie de migration
s, sid, cid = fresh("neuf")
assert s.db.execute("PRAGMA user_version").fetchone()[0] == st.SCHEMA_VERSION
assert not list((tmp / "neuf").glob("multipass.db.avant-*"))

# 2. ancienne base (avant confiance / manuel / uid) : migrée, données conservées, copie préalable faite
old = tmp / "ancien"
old.mkdir()
(old / "images").mkdir()
db = sqlite3.connect(old / "multipass.db")
db.executescript("""
CREATE TABLE session(id INTEGER PRIMARY KEY, debut TEXT, cote REAL DEFAULT 140, calibre REAL DEFAULT 4.5, distance REAL DEFAULT 10, note TEXT DEFAULT '');
CREATE TABLE carton(id INTEGER PRIMARY KEY, session_id INTEGER, sha TEXT, photo TEXT, image TEXT, geom TEXT, prise TEXT,
  source_date TEXT, attendus INTEGER, essai INTEGER DEFAULT 0, valide INTEGER DEFAULT 0, note TEXT DEFAULT '');
CREATE TABLE impact(id INTEGER PRIMARY KEY, carton_id INTEGER, x REAL, y REAL, douteux INTEGER DEFAULT 0);
INSERT INTO session(id,debut) VALUES(1,'2026-01-01T10:00:00');
INSERT INTO carton(id,session_id,sha,photo,image,geom,prise) VALUES(1,1,'a','images/a.jpg','images/a_r.jpg','{}','2026-01-01T10:00:00');
INSERT INTO impact(carton_id,x,y) VALUES(1,1.0,2.0);
""")
db.commit()
db.close()
o = st.Store(old)
assert o.db.execute("PRAGMA user_version").fetchone()[0] == st.SCHEMA_VERSION
assert o.q("SELECT manuel, confiance FROM impact")[0][0] == 1          # sans note = saisi à la main
assert o.q("SELECT uid FROM session")[0][0]
assert list(old.glob("multipass.db.avant-v0"))
o.db.close()

# 3. migration défaillante : la base d'avant est remise en place
bad = tmp / "echec"
shutil.copytree(old, bad, dirs_exist_ok=True)
for f in bad.glob("multipass.db.avant-*"):
    f.unlink()
before = (bad / "multipass.db").read_bytes()
original = st.MIGRATIONS[:]
st.MIGRATIONS.append((99, lambda db: db.execute("ALTER TABLE inexistante ADD COLUMN x")))
try:
    st.Store(bad)
    raise SystemExit("la migration défaillante aurait dû échouer")
except st.MigrationError:
    pass
finally:
    st.MIGRATIONS[:] = original
check = sqlite3.connect(bad / "multipass.db")
assert check.execute("SELECT count(*) FROM impact").fetchone()[0] == 1
check.close()

# 4. sauvegarde : manifeste, vérification, restauration dans un dossier neuf, altération détectée
manifest = s.backup(tmp / "sauvegarde.zip")
assert manifest["schema"] == st.SCHEMA_VERSION and any(e["nom"] == "multipass.db" for e in manifest["fichiers"])
assert st.verify_backup(tmp / "sauvegarde.zip") == []
dest = st.restore_backup(tmp / "sauvegarde.zip", tmp / "restauree")
r = st.Store(dest)
assert len(r.shots(cid)) == len(s.shots(cid)) and r.diagnostic()["ok"]
r.db.close()
try:
    st.restore_backup(tmp / "sauvegarde.zip", tmp / "restauree")          # destination non vide
    raise SystemExit("restauration par-dessus un dossier non vide")
except FileExistsError:
    pass
with zipfile.ZipFile(tmp / "sauvegarde.zip") as zin, zipfile.ZipFile(tmp / "alteree.zip", "w") as zout:
    for item in zin.infolist():
        data = zin.read(item.filename)
        zout.writestr(item, data[:-1] + b"X" if item.filename.endswith(".jpg") and not item.filename.endswith("_redresse.jpg") else data)
assert st.verify_backup(tmp / "alteree.zip"), "une sauvegarde altérée doit être détectée"
assert st.verify_backup(tmp / "n_existe_pas.zip")

# 5. corbeille : la suppression déplace les fichiers, ne les détruit pas ; vider est explicite
img = s.root / s.card(cid)["image"]
assert img.exists()
s.delete_card(cid)
assert not img.exists() and len(s.trash_list()) == 1
folder = s.root / "corbeille" / s.trash_list()[0]["dossier"]
assert any(p.name.endswith("_redresse.jpg") for p in folder.iterdir())
assert s.empty_trash() > 0 and not s.trash_list()

# 6. diagnostic : fichier manquant et fichier orphelin signalés
s2, sid2, cid2 = fresh("diag")
(s2.root / s2.card(cid2)["image"]).unlink()
(s2.root / "images" / "orphelin.jpg").write_bytes(b"x")
d = s2.diagnostic()
assert not d["ok"] and d["manquants"] and "images/orphelin.jpg" in d["orphelins"]

# 7. rapport et analyse avec image absente : pas d'exception
for code in ("fr", "en", "hi"):
    i18n.current = code
    doc = report.build(s2, sid2)
    assert doc.images()
i18n.current = "fr"

# 8. originaux : conservés à la validation quand le réglage est actif
s3, sid3, cid3 = fresh("orig")
s3.keep_originals = True
s3.archive(cid3)
c = s3.card(cid3)
assert c["original"] and (s3.root / c["original"]).exists()
# 9. rapport : séance vide, notes très longues, caractères multilingues
sid4 = s3.run("INSERT INTO session(debut) VALUES('2026-02-01T09:00:00')")
s3.set("session", sid4, "notes", "Très long texte « ñ é 日本語 हिन्दी » " * 120)
for code in ("fr", "en", "hi"):
    i18n.current = code
    assert report.build(s3, sid4).images()
    assert report.build(s3, sid3, mode="short").images()
i18n.current = "fr"
report.export_pdf(s3, sid4, tmp / "vide.pdf")
assert (tmp / "vide.pdf").stat().st_size > 1000
print("OK")
