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
# 10. audit fonctionnel : métriques, corrections de tourelle, fiche, événements, champs, références, recadrage, annotations, options
from multipass import scoring
sx = scoring.stats([(2, 1), (3, 2), (1, 0), (2, 3), (4, 1)], 4.5, 10, 140)
assert sx["r95"] >= sx["r50"] > 0 and sx["sd_radial"] >= 0 and sx["cep50"] == sx["r50"]
c = scoring.correction(5.0, -3.0, 10, click=0.25, unit="MOA")        # impacts à droite et en bas : corriger à gauche et vers le haut
assert c["vent"]["mm"] == -5.0 and c["hauteur"]["mm"] == 3.0
assert abs(c["vent"]["mil"] + 0.5) < 1e-9 and abs(c["vent"]["moa"] + 0.5 * 3.4377) < 1e-6 and abs(c["vent"]["clics"] + 0.5 * 3.4377 / 0.25) < 1e-6

s5, sid5, cid5 = fresh("fiche")
for k, v in (("optique", "6x"), ("vitesse", 150.0), ("bc", 0.02), ("bc_modele", "G7"), ("munition", "X"), ("lot", "L1")):
    s5.set("session", sid5, k, v)
champ = s5.champ_add("Humidité")
s5.champ_set(sid5, champ, "60 %")
s5.champ_set(sid5, champ, "62 %")
assert s5.champ_values(sid5) == [("Humidité", "62 %")]
ctx = s5.context(sid5, cid5)
assert ctx["optique"] == "6x" and ctx["Humidité"] == "62 %" and ctx["carton"] == f"C{cid5}"
assert report.label_text("{lot} {inconnu} {vent}", ctx) == "L1 n.d. n.d."           # absent = n.d., jamais 0

ev = s5.event_create("Match du dimanche", "2026-12-13", "Notes de match")
s5.event_assign(sid5, ev)
assert [e["nom"] for e in s5.events(text="dimanche")] == ["Match du dimanche"]
assert s5.events(text="introuvable") == [] and s5.events(date_from="2099-01-01") == [] and s5.events(arme="crosman")
n = report.export_event(s5, ev, tmp / "evenement.zip")
with zipfile.ZipFile(tmp / "evenement.zip") as z:
    names = z.namelist()
assert any(x.endswith(".pdf") for x in names) and any(x.endswith("_annote.png") for x in names) and "notes.txt" in names
s5.event_delete(ev)
assert s5.q("SELECT evenement_id FROM session")[0][0] is None and s5.q("SELECT count(*) FROM session")[0][0] == 1

s5.set_crop(cid5, (0.1, 0.1, 0.9, 0.9))
assert s5.crop(cid5) == [0.1, 0.1, 0.9, 0.9]
full = report.annotated_image(s5, cid5, crop=False)
cropped = report.annotated_image(s5, cid5, crop=True)
assert cropped.width() < full.width()
try:
    s5.set_crop(cid5, (0.4, 0.4, 0.5, 0.5))
    raise SystemExit("recadrage minuscule accepté")
except ValueError:
    pass
s5.set_crop(cid5, None)
assert s5.crop(cid5) is None

ref = tmp / "modele.txt"
ref.write_text("fiche")
rid = s5.reference_add(ref, "Carton modèle")
assert s5.references()[0]["nom"] == "Carton modèle" and (s5.root / s5.references()[0]["fichier"]).exists()
assert s5.diagnostic()["ok"]
s5.reference_delete(rid)
assert not s5.references()

full_doc, light = report.build(s5, sid5), report.build(s5, sid5, options={"fiche": False, "balistique": False, "detail": False, "historique": False})
assert len(light) < len(full_doc)
for code in ("en", "hi"):
    i18n.current = code
    assert report.build(s5, sid5)
i18n.current = "fr"
s5.export_json(tmp / "fiche.json")
data = __import__("json").loads((tmp / "fiche.json").read_text())
assert data["seances"][0]["champs_personnalises"] == {"Humidité": "62 %"} and data["seances"][0]["optique"] == "6x"
print("OK")
