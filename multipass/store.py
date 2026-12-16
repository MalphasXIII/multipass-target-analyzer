"""Base SQLite et fichiers des séances."""
import csv
import hashlib
import json
import math
import os
import shutil
import sqlite3
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from . import ENGINE, __version__, detection, scoring, vision
from . import i18n
from .i18n import tr

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

SCHEMA = """
CREATE TABLE IF NOT EXISTS session(
  id INTEGER PRIMARY KEY, debut TEXT NOT NULL, titre TEXT DEFAULT '', arme TEXT DEFAULT 'Crosman 1377',
  plomb TEXT DEFAULT '', cote REAL DEFAULT 140, distance REAL DEFAULT 10, calibre REAL DEFAULT 4.5, notes TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS carton(
  id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES session(id) ON DELETE CASCADE,
  sha TEXT UNIQUE, photo TEXT, image TEXT, geom TEXT, prise TEXT, source_date TEXT,
  attendus INTEGER DEFAULT 10, essai INTEGER DEFAULT 0, valide INTEGER DEFAULT 0, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS impact(
  id INTEGER PRIMARY KEY, carton_id INTEGER NOT NULL REFERENCES carton(id) ON DELETE CASCADE,
  x REAL, y REAL, douteux INTEGER DEFAULT 0, confiance REAL);
CREATE TABLE IF NOT EXISTS journal(
  id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES session(id) ON DELETE CASCADE, carton_id INTEGER,
  cree TEXT NOT NULL, nature TEXT NOT NULL, avant TEXT, apres TEXT, motif TEXT DEFAULT '', moteur TEXT);
CREATE TABLE IF NOT EXISTS rapport(
  id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES session(id) ON DELETE CASCADE,
  version INTEGER NOT NULL, cree TEXT NOT NULL, moteur TEXT, format TEXT, empreinte TEXT);
CREATE TABLE IF NOT EXISTS distinct_pair(a INTEGER NOT NULL, b INTEGER NOT NULL, PRIMARY KEY(a, b));
"""


TRIGGERS = """
CREATE TRIGGER IF NOT EXISTS session_init AFTER INSERT ON session WHEN NEW.uid IS NULL BEGIN
  UPDATE session SET uid=lower(hex(randomblob(6))), cree=datetime('now','localtime'),
    modifie=datetime('now','localtime') WHERE id=NEW.id; END;
CREATE TRIGGER IF NOT EXISTS impact_i AFTER INSERT ON impact BEGIN
  UPDATE session SET modifie=datetime('now','localtime') WHERE id=(SELECT session_id FROM carton WHERE id=NEW.carton_id); END;
CREATE TRIGGER IF NOT EXISTS impact_u AFTER UPDATE ON impact BEGIN
  UPDATE session SET modifie=datetime('now','localtime') WHERE id=(SELECT session_id FROM carton WHERE id=NEW.carton_id); END;
CREATE TRIGGER IF NOT EXISTS impact_d AFTER DELETE ON impact BEGIN
  UPDATE session SET modifie=datetime('now','localtime') WHERE id=(SELECT session_id FROM carton WHERE id=OLD.carton_id); END;
CREATE TRIGGER IF NOT EXISTS carton_u AFTER UPDATE ON carton BEGIN
  UPDATE session SET modifie=datetime('now','localtime') WHERE id=NEW.session_id; END;
"""


class MigrationError(RuntimeError):
    pass


def _cols(db, table):
    return [r[1] for r in db.execute(f"PRAGMA table_info({table})")]


def _m_confiance(db):
    if "confiance" not in _cols(db, "impact"):
        db.execute("ALTER TABLE impact ADD COLUMN confiance REAL")


def _m_session(db):
    have = _cols(db, "session")
    for col in ("uid TEXT", "cree TEXT", "modifie TEXT", "lieu TEXT DEFAULT ''"):
        if col.split()[0] not in have:
            db.execute(f"ALTER TABLE session ADD COLUMN {col}")
    for r in db.execute("SELECT id, debut FROM session WHERE uid IS NULL").fetchall():
        db.execute("UPDATE session SET uid=?, cree=?, modifie=? WHERE id=?", (uuid.uuid4().hex[:12], r[1], r[1], r[0]))
    for statement in TRIGGER_STATEMENTS:
        db.execute(statement)


def _m_manuel(db):
    if "conf_algo" not in _cols(db, "impact"):
        db.execute("ALTER TABLE impact ADD COLUMN conf_algo REAL")      # confiance du moteur, conservée si l'impact est corrigé
    if "manuel" not in _cols(db, "impact"):
        db.execute("ALTER TABLE impact ADD COLUMN manuel INTEGER DEFAULT 0")
        db.execute("UPDATE impact SET manuel=1, confiance=1.0 WHERE confiance IS NULL")    # avant : sans note = saisi à la main


def _m_original(db):
    if "original" not in _cols(db, "carton"):
        db.execute("ALTER TABLE carton ADD COLUMN original TEXT")      # photo d'origine conservée hors des copies de consultation


FICHE = [("optique", "TEXT DEFAULT ''"), ("zerotage", "TEXT DEFAULT ''"), ("munition", "TEXT DEFAULT ''"), ("lot", "TEXT DEFAULT ''"),
         ("vitesse", "REAL"), ("bc", "REAL"), ("bc_modele", "TEXT DEFAULT 'G1'"), ("vent", "TEXT DEFAULT ''"), ("temperature", "REAL"),
         ("lumiere", "TEXT DEFAULT ''"), ("ressenti", "TEXT DEFAULT ''"), ("clic", "REAL DEFAULT 0.25"), ("clic_unite", "TEXT DEFAULT 'MOA'"),
         ("evenement_id", "INTEGER")]


def _m_fiche(db):
    """Fiche de séance (matériel, balistique, conditions), événements, champs personnalisés, références, recadrage."""
    have = _cols(db, "session")
    for name, kind in FICHE:
        if name not in have:
            db.execute(f"ALTER TABLE session ADD COLUMN {name} {kind}")
    if "recadrage" not in _cols(db, "carton"):
        db.execute("ALTER TABLE carton ADD COLUMN recadrage TEXT")        # [x0, y0, x1, y1] en fractions du carton redressé
    db.execute("CREATE TABLE IF NOT EXISTS evenement(id INTEGER PRIMARY KEY, nom TEXT NOT NULL, debut TEXT DEFAULT '', notes TEXT DEFAULT '')")
    db.execute("CREATE TABLE IF NOT EXISTS champ(id INTEGER PRIMARY KEY, nom TEXT NOT NULL UNIQUE)")
    db.execute("CREATE TABLE IF NOT EXISTS champ_valeur(session_id INTEGER NOT NULL, champ_id INTEGER NOT NULL, valeur TEXT DEFAULT '', "
               "PRIMARY KEY(session_id, champ_id))")
    db.execute("CREATE TABLE IF NOT EXISTS reference(id INTEGER PRIMARY KEY, nom TEXT NOT NULL, fichier TEXT NOT NULL, note TEXT DEFAULT '', cree TEXT)")


MIGRATIONS = [(1, _m_confiance), (2, _m_session), (3, _m_manuel), (4, _m_original), (5, _m_fiche)]
SCHEMA_VERSION = MIGRATIONS[-1][0]
TRIGGER_STATEMENTS = [s.strip() + " END;" for s in TRIGGERS.split("END;") if s.strip()]


def dump_geom(g):
    return json.dumps({k: np.asarray(v).tolist() for k, v in g.items()})


def load_geom(text):
    g = json.loads(text)
    g["H"], g["poly"] = np.array(g["H"]), np.array(g["poly"])
    return g


# formats d'archivage d'un carton validé : (plus grand côté en px, qualité JPEG)
ARCHIVE_PHOTO, ARCHIVE_RECT = (900, 55), (720, 60)


def shrink(path, target, side, quality):
    """Réécrit une image en plus petit, sans jamais la faire grossir."""
    img = cv2.imread(str(path))
    if img is None:                                     # HEIC : passer par Pillow
        img = load_photo(path)[0]
    k = side / max(img.shape[:2])
    if k < 1:
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    ok, data = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality, cv2.IMWRITE_JPEG_OPTIMIZE, 1])
    if ok and (k < 1 or path != target or data.nbytes < path.stat().st_size):
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(data.tobytes())
        tmp.replace(target)
        if path != target:
            path.unlink(missing_ok=True)


def load_rect(path):
    """Carton redressé à la taille de travail, qu'il ait été archivé ou non."""
    img = cv2.imread(str(path))
    if img is None:
        raise FileNotFoundError(tr("Image introuvable ou illisible : {name}", name=Path(path).name))
    if img.shape[0] != vision.N:
        img = cv2.resize(img, (vision.N, vision.N), interpolation=cv2.INTER_CUBIC)
    return img


def load_photo(path):
    im = Image.open(path)
    exif = im.getexif()
    raw = exif.get_ifd(0x8769).get(36867) or exif.get(306)
    taken = None
    if raw:
        try:
            taken = datetime.strptime(str(raw)[:19], "%Y:%m:%d %H:%M:%S")
        except ValueError:
            pass
    source = "photo" if taken else "fichier"
    if not taken:
        taken = datetime.fromtimestamp(os.path.getmtime(path))
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((3000, 3000))
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR), taken, source


class Store:
    def __init__(self, root=None):
        self.root = Path(root or os.environ.get("MULTIPASS_HOME") or Path.home() / "Documents" / "MultipassTargetAnalyzer")
        (self.root / "images").mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.root / "multipass.db")
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.keep_originals = bool(i18n.read_settings(self.root / "reglages.json").get("originaux", False))
        self._migrate()

    def _migrate(self):
        """Migrations numérotées (PRAGMA user_version). Une copie de la base précède toute migration ;
        en cas d'échec, la base d'avant est remise en place."""
        path = self.root / "multipass.db"
        fresh = not self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='session'").fetchall()
        self.db.executescript(SCHEMA)
        current = self.db.execute("PRAGMA user_version").fetchone()[0]
        pending = [(v, f) for v, f in MIGRATIONS if v > current]
        if not pending:
            return
        saved = None
        if not fresh:
            saved = path.with_name(f"multipass.db.avant-v{current}")
            self.db.commit()
            dst = sqlite3.connect(saved)
            self.db.backup(dst)
            dst.close()
        try:
            for v, f in pending:
                self.db.execute("BEGIN")
                try:
                    f(self.db)
                    self.db.execute(f"PRAGMA user_version={v}")
                    self.db.execute("COMMIT")
                except Exception:
                    self.db.execute("ROLLBACK")
                    raise
        except Exception as e:
            self.db.close()
            if saved:
                shutil.copyfile(saved, path)
            raise MigrationError(tr("Migration {v} impossible ({error}). La base d'avant est conservée.", v=v, error=e)) from e

    def q(self, sql, *args):
        return self.db.execute(sql, args).fetchall()

    def run(self, sql, *args):
        with self.db:
            return self.db.execute(sql, args).lastrowid

    def import_photos(self, paths, progress=lambda i, n: None, side=140.0):
        """Renvoie (id de la dernière séance touchée, messages)."""
        loaded, messages = [], []
        for p in paths:
            try:
                sha = hashlib.sha1(Path(p).read_bytes()).hexdigest()
                if self.q("SELECT 1 FROM carton WHERE sha=?", sha):
                    messages.append(tr("{name} : déjà importée.", name=Path(p).name))
                    continue
                bgr, taken, source = load_photo(p)
                loaded.append((taken, str(p), sha, bgr, source))
            except Exception as e:
                messages.append(tr("{name} : illisible ({error}).", name=Path(p).name, error=e))
        last = None
        for i, (taken, p, sha, bgr, source) in enumerate(sorted(loaded, key=lambda t: (t[0], t[1]))):
            progress(i, len(loaded))
            try:
                geom, rect = vision.register(bgr)
                geom["shape"] = list(bgr.shape[:2])
                found = self.sessions_near(taken)
                cote, calibre = (found[0]["cote"], found[0]["calibre"]) if found else (side, 4.5)
                shots = detection.detect(rect, calibre * vision.CARD / cote, vision.valid_area(bgr.shape, geom))
            except Exception as e:
                messages.append(f"{Path(p).name} : {e}")
                continue
            last = found[0]["id"] if found else self.run(
                "INSERT INTO session(debut,cote) VALUES(?,?)", taken.isoformat(timespec="seconds"), side)
            photo, image = f"images/{sha[:16]}{Path(p).suffix.lower()}", f"images/{sha[:16]}_redresse.jpg"
            shutil.copyfile(p, self.root / photo)
            cv2.imwrite(str(self.root / image), rect, [cv2.IMWRITE_JPEG_QUALITY, 92])
            with self.db:
                cid = self.db.execute(
                    "INSERT INTO carton(session_id,sha,photo,image,geom,prise,source_date) VALUES(?,?,?,?,?,?,?)",
                    (last, sha, photo, image, dump_geom(geom), taken.isoformat(timespec="seconds"), source)).lastrowid
                self._insert(cid, shots)
            self.run("UPDATE session SET debut=(SELECT min(prise) FROM carton WHERE session_id=?) WHERE id=?", last, last)
        return last, messages

    def _insert(self, cid, shots):
        self.db.executemany("INSERT INTO impact(carton_id,x,y,douteux,confiance) VALUES(?,?,?,?,?)",
                            [(cid, x, y, int(p < detection.SURE), p) for x, y, p in shots])

    def sessions_near(self, taken):
        """Séances du même jour, la plus proche en heure d'abord (une journée peut en compter plusieurs)."""
        stamp = taken.isoformat(timespec="seconds")
        return self.q("""SELECT s.id, s.cote, s.calibre FROM session s LEFT JOIN carton c ON c.session_id=s.id
                         WHERE substr(s.debut,1,10)=? GROUP BY s.id
                         ORDER BY min(abs(julianday(c.prise) - julianday(?)))""", stamp[:10], stamp)

    def _redate(self, sid):
        self.db.execute("UPDATE session SET debut=coalesce((SELECT min(prise) FROM carton WHERE session_id=?), debut) "
                        "WHERE id=?", (sid, sid))

    def split_session(self, cid):
        """Ce carton et les suivants partent dans une nouvelle séance. Renvoie son id, ou None."""
        sid = self.card(cid)["session_id"]
        ids = [c["id"] for c in self.cards(sid)]
        moved = ids[ids.index(cid):]
        if len(moved) == len(ids):                      # rien ne resterait derrière
            return None
        with self.db:
            new = self.db.execute(
                "INSERT INTO session(debut,titre,arme,plomb,cote,distance,calibre,notes) "
                "SELECT debut,titre,arme,plomb,cote,distance,calibre,notes FROM session WHERE id=?", (sid,)).lastrowid
            self.db.executemany("UPDATE carton SET session_id=? WHERE id=?", [(new, i) for i in moved])
            self._redate(sid)
            self._redate(new)
        return new

    def previous_same_day(self, sid):
        s = self.session(sid)
        rows = self.q("SELECT id FROM session WHERE substr(debut,1,10)=? AND (debut<? OR (debut=? AND id<?)) "
                      "ORDER BY debut DESC, id DESC", s["debut"][:10], s["debut"], s["debut"], sid)
        return rows[0]["id"] if rows else None

    def merge_previous(self, sid):
        """Rattache la séance à la précédente du même jour. Renvoie l'id conservé, ou None."""
        target = self.previous_same_day(sid)
        if target is None:
            return None
        with self.db:
            self.db.execute("UPDATE carton SET session_id=? WHERE session_id=?", (target, sid))
            self.db.execute("DELETE FROM session WHERE id=?", (sid,))
            self._redate(target)
        return target

    def sessions(self):
        return self.q("SELECT * FROM session ORDER BY debut DESC")

    def session(self, sid):
        return self.q("SELECT * FROM session WHERE id=?", sid)[0]

    def cards(self, sid):
        return self.q("SELECT * FROM carton WHERE session_id=? ORDER BY prise, id", sid)

    def card(self, cid):
        return self.q("SELECT * FROM carton WHERE id=?", cid)[0]

    def scale(self, cid):
        """mm réels par unité du carton redressé."""
        return self.q("SELECT s.cote FROM session s JOIN carton c ON c.session_id=s.id WHERE c.id=?",
                      cid)[0][0] / vision.CARD

    def shots(self, cid):
        k = self.scale(cid)
        return [{"id": r["id"], "x": r["x"] * k, "y": r["y"] * k, "douteux": r["douteux"],
                 "confiance": r["confiance"], "manuel": bool(r["manuel"]), "conf_algo": r["conf_algo"]}
                for r in self.q("SELECT * FROM impact WHERE carton_id=? ORDER BY id", cid)]

    def log(self, cid, nature, avant="", apres="", motif=""):
        """Journal des modifications : qui a changé quoi, quand, avec quelle version du moteur."""
        sid = self.q("SELECT session_id FROM carton WHERE id=?", cid)[0][0]
        self.run("INSERT INTO journal(session_id,carton_id,cree,nature,avant,apres,motif,moteur) VALUES(?,?,?,?,?,?,?,?)",
                 sid, cid, datetime.now().isoformat(timespec="seconds"), nature, avant, apres, motif, __version__)

    def _xy(self, cid, x, y):
        k = self.scale(cid)
        return f"({x * k:+.2f} ; {y * k:+.2f}) mm"

    def add_shot(self, cid, x, y):
        k = self.scale(cid)
        new = self.run("INSERT INTO impact(carton_id,x,y,confiance,manuel) VALUES(?,?,?,1.0,1)", cid, x / k, y / k)
        self.log(cid, "ajout", "", self._xy(cid, x / k, y / k))
        return new

    def move_shot(self, cid, shot_id, x, y):
        k = self.scale(cid)
        old = self.q("SELECT x,y,confiance,manuel,conf_algo FROM impact WHERE id=?", shot_id)[0]
        algo = old["conf_algo"] if old["manuel"] else old["confiance"]     # la confiance du moteur est conservée
        self.run("UPDATE impact SET x=?, y=?, douteux=0, confiance=1.0, manuel=1, conf_algo=? WHERE id=?", x / k, y / k, algo, shot_id)
        self.log(cid, "déplacement", self._xy(cid, old["x"], old["y"]), self._xy(cid, x / k, y / k))

    def delete_shot(self, shot_id):
        old = self.q("SELECT carton_id,x,y FROM impact WHERE id=?", shot_id)
        self.run("DELETE FROM impact WHERE id=?", shot_id)
        if old:
            self.log(old[0]["carton_id"], "suppression", self._xy(old[0]["carton_id"], old[0]["x"], old[0]["y"]), "")

    def snapshot(self, cid):
        return [tuple(r) for r in self.q("SELECT id,carton_id,x,y,douteux,confiance,manuel,conf_algo FROM impact WHERE carton_id=?", cid)]

    def restore(self, cid, rows):
        with self.db:
            self.db.execute("DELETE FROM impact WHERE carton_id=?", (cid,))
            self.db.executemany("INSERT INTO impact(id,carton_id,x,y,douteux,confiance,manuel,conf_algo) VALUES(?,?,?,?,?,?,?,?)", rows)
        self.log(cid, "annulation", "", "état antérieur restauré")

    def set(self, table, rowid, field, value):
        assert table in ("session", "carton") and field.isidentifier()
        before = self.q("SELECT valide FROM carton WHERE id=?", rowid)[0][0] if table == "carton" and field == "valide" else None
        self.run(f"UPDATE {table} SET {field}=? WHERE id=?", value, rowid)
        if before is not None and bool(before) != bool(value):
            self.log(rowid, "validation" if value else "retrait de la validation", "validé" if before else "à vérifier", "validé" if value else "à vérifier")
        if table == "session":
            self.run("UPDATE session SET modifie=datetime('now','localtime') WHERE id=?", rowid)

    def photo_shape(self, card, geom):
        """Dimensions de la photo telle qu'importée (l'archive est plus petite)."""
        return geom.get("shape") or load_photo(self.root / card["photo"])[0].shape[:2]

    def archive(self, cid):
        """Réduit les deux images d'un carton validé. Irréversible dans la base.

        Renvoie le nombre d'octets libérés."""
        c = self.card(cid)
        photo, image = self.root / c["photo"], self.root / c["image"]
        if not photo.exists() or not image.exists():
            return 0
        before = photo.stat().st_size + image.stat().st_size
        geom = load_geom(c["geom"])
        geom["shape"] = list(self.photo_shape(c, geom))          # à noter avant de réduire
        self.set("carton", cid, "geom", dump_geom(geom))
        if self.keep_originals and not c["original"]:
            (self.root / "originaux").mkdir(exist_ok=True)
            kept = self.root / "originaux" / photo.name
            shutil.copyfile(photo, kept)
            self.set("carton", cid, "original", str(kept.relative_to(self.root)))
        small = photo.with_suffix(".jpg")
        shrink(photo, small, *ARCHIVE_PHOTO)
        if small.exists():
            self.set("carton", cid, "photo", str(small.relative_to(self.root)))
            photo = small
        shrink(image, image, *ARCHIVE_RECT)
        return before - photo.stat().st_size - image.stat().st_size

    def distinct_pairs(self):
        return {(r["a"], r["b"]) for r in self.q("SELECT a, b FROM distinct_pair")}

    def mark_distinct(self, a, b):
        self.run("INSERT OR IGNORE INTO distinct_pair(a,b) VALUES(?,?)", min(a, b), max(a, b))

    def rotate_card(self, cid):
        """Quart de tour horaire : image, géométrie et impacts."""
        c = self.card(cid)
        geom = load_geom(c["geom"])
        geom["turns"] = (geom["turns"] + 1) % 4
        img = cv2.imread(str(self.root / c["image"]))
        cv2.imwrite(str(self.root / c["image"]), cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE))
        with self.db:
            self.db.execute("UPDATE carton SET geom=? WHERE id=?", (dump_geom(geom), cid))
            self.db.execute("UPDATE impact SET x=y, y=-x WHERE carton_id=?", (cid,))
        self.log(cid, "rotation", "", "90° horaire")

    def redetect(self, cid):
        c = self.card(cid)
        s = self.session(c["session_id"])
        rect = load_rect(self.root / c["image"])
        shots = detection.detect(rect, s["calibre"] * vision.CARD / s["cote"],
                                 vision.valid_area(self.photo_shape(c, load_geom(c["geom"])), load_geom(c["geom"])), c["attendus"])
        with self.db:
            self.db.execute("DELETE FROM impact WHERE carton_id=?", (cid,))
            self._insert(cid, shots)
            self.db.execute("UPDATE carton SET valide=0 WHERE id=?", (cid,))
        self.log(cid, "nouvelle détection", "", f"{len(shots)} impacts")

    # ----- corbeille : rien n'est effacé sans pouvoir être retrouvé -----
    def _to_trash(self, kind, label, files):
        """Déplace les fichiers dans corbeille/<date>_<type>/ avec un descriptif ; renvoie le dossier."""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder = self.root / "corbeille" / f"{stamp}_{kind}"
        folder.mkdir(parents=True, exist_ok=True)
        moved = []
        for f in files:
            src = self.root / f if f else None
            if src and src.is_file():
                dst = folder / f.replace("/", "__")
                shutil.move(str(src), dst)
                moved.append({"fichier": f, "dans": dst.name})
        (folder / "meta.json").write_text(json.dumps({"type": kind, "libelle": label, "date": stamp, "fichiers": moved},
                                                     ensure_ascii=False, indent=1), encoding="utf-8")
        return folder

    def trash_list(self):
        out = []
        for m in sorted((self.root / "corbeille").glob("*/meta.json")) if (self.root / "corbeille").exists() else []:
            try:
                d = json.loads(m.read_text(encoding="utf-8"))
                d["taille"] = sum(p.stat().st_size for p in m.parent.iterdir())
                d["dossier"] = m.parent.name
                out.append(d)
            except (OSError, ValueError):
                continue
        return out

    def empty_trash(self):
        """Vide définitivement la corbeille (action explicite) ; renvoie les octets libérés."""
        folder = self.root / "corbeille"
        size = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()) if folder.exists() else 0
        shutil.rmtree(folder, ignore_errors=True)
        return size

    def delete_session(self, sid):
        s = self.session(sid)
        files = [f for c in self.cards(sid) for f in (c["photo"], c["image"], c["original"]) if f]
        for c in self.cards(sid):
            self.run("DELETE FROM distinct_pair WHERE a=? OR b=?", c["id"], c["id"])
        self.run("DELETE FROM champ_valeur WHERE session_id=?", sid)
        self.run("DELETE FROM session WHERE id=?", sid)
        self._to_trash("seance", f"séance du {s['debut']}", files)

    def delete_card(self, cid):
        c = self.card(cid)
        self.run("DELETE FROM carton WHERE id=?", cid)
        self.run("DELETE FROM distinct_pair WHERE a=? OR b=?", cid, cid)
        self._to_trash("carton", f"carton du {c['prise']}", [c["photo"], c["image"], c["original"]])

    def analyse(self, sid):
        """Statistiques de la séance (hors cartons d'essai)."""
        s = self.session(sid)
        series, shots = [], []
        for c in self.cards(sid):
            pts = [(r["x"], r["y"]) for r in self.shots(c["id"])]
            if c["essai"] or not pts:
                continue
            st = scoring.stats(pts, s["calibre"], s["distance"], s["cote"])
            st["carton_id"], st["prise"], st["points"] = c["id"], c["prise"], pts
            series.append(st)
            shots += pts
        return scoring.stats(shots, s["calibre"], s["distance"], s["cote"]), series, shots

    def export_csv(self, path):
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["seance", "carton", "prise", "essai", "x_mm", "y_mm", "points", "decimal", "points_issf", "decimal_issf",
                        "confiance", "manuel"])
            for s in self.sessions():
                for c in self.cards(s["id"]):
                    for r in self.shots(c["id"]):
                        a = scoring.score(r["x"], r["y"], "carton", s["calibre"], s["distance"], s["cote"])
                        b = scoring.score(r["x"], r["y"], "issf", s["calibre"], s["distance"], s["cote"])
                        w.writerow([s["id"], c["id"], c["prise"], c["essai"], f"{r['x']:.2f}", f"{r['y']:.2f}", a[0], a[1], b[0], b[1],
                                    "" if r["confiance"] is None else f"{r['confiance']:.2f}", int(r["manuel"])])

    def next_report_version(self, sid):
        return (self.q("SELECT max(version) FROM rapport WHERE session_id=?", sid)[0][0] or 0) + 1

    def log_report(self, sid, fmt, path):
        """Enregistre une version du rapport : numéro, date, moteur, empreinte du fichier produit."""
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
        return self.run("INSERT INTO rapport(session_id,version,cree,moteur,format,empreinte) VALUES(?,?,?,?,?,?)",
                        sid, self.next_report_version(sid), datetime.now().isoformat(timespec="seconds"),
                        __version__, fmt, digest)

    def export_json(self, path):
        data = {"logiciel": "Multipass Target Analyzer", "version": __version__, "moteur": ENGINE,
                "export": datetime.now().isoformat(timespec="seconds"), "seances": [],
                "evenements": [dict(e) for e in self.q("SELECT * FROM evenement ORDER BY id")]}
        for s in self.sessions():
            st, series, _ = self.analyse(s["id"])
            ses = {k: s[k] for k in s.keys()}
            ses["statistiques"] = None if not st else {
                k: st[k] for k in ("n", "mx", "my", "derive", "cadran", "conf", "mrad", "r50", "extreme", "sx", "sy", "groupe",
                                   "carton", "issf")}
            ses["champs_personnalises"] = dict(self.champ_values(s["id"]))
            ses["coups_cumules_arme"] = self.weapon_total_until(s["id"])
            ses["journal"] = [dict(r) for r in self.q("SELECT cree, carton_id, nature, avant, apres, motif, moteur FROM journal "
                                                       "WHERE session_id=? ORDER BY id", s["id"])]
            ses["rapports"] = [dict(r) for r in self.q("SELECT version, cree, moteur, format, empreinte FROM rapport "
                                                        "WHERE session_id=? ORDER BY version", s["id"])]
            ses["cartons"] = []
            for c in self.cards(s["id"]):
                card = {k: c[k] for k in ("id", "sha", "prise", "source_date", "attendus", "essai", "valide", "note")}
                card["impacts"] = []
                for r in self.shots(c["id"]):
                    a = scoring.score(r["x"], r["y"], "carton", s["calibre"], s["distance"], s["cote"])
                    b = scoring.score(r["x"], r["y"], "issf", s["calibre"], s["distance"], s["cote"])
                    card["impacts"].append({"x_mm": round(r["x"], 3), "y_mm": round(r["y"], 3), "origine": "manuel" if r["manuel"] else "automatique",
                                            "confiance_algorithmique": r["conf_algo"] if r["manuel"] else r["confiance"], "manuel": r["manuel"],
                                            "carton": a[1], "issf": b[1], "distance_centre_mm": round(math.hypot(r["x"], r["y"]), 2)})
                ses["cartons"].append(card)
            data["seances"].append(ses)
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1, default=float), encoding="utf-8")

    # ----- événements (regroupement de séances), champs personnalisés, références, recadrage -----
    def event_create(self, nom, debut="", notes=""):
        return self.run("INSERT INTO evenement(nom,debut,notes) VALUES(?,?,?)", nom.strip() or tr("Sans titre"), debut, notes)

    def event_set(self, eid, field, value):
        assert field in ("nom", "debut", "notes")
        self.run(f"UPDATE evenement SET {field}=? WHERE id=?", value, eid)

    def event_delete(self, eid):
        """Supprime l'événement ; les séances restent, simplement détachées."""
        self.run("UPDATE session SET evenement_id=NULL WHERE evenement_id=?", eid)
        self.run("DELETE FROM evenement WHERE id=?", eid)

    def event_assign(self, sid, eid):
        self.run("UPDATE session SET evenement_id=? WHERE id=?", eid, sid)

    def event_sessions(self, eid):
        return self.q("SELECT * FROM session WHERE evenement_id=? ORDER BY debut", eid)

    def events(self, text="", date_from="", date_to="", arme=""):
        """Historique des événements avec filtres (texte dans nom/notes, période, arme utilisée)."""
        out = []
        for e in self.q("SELECT * FROM evenement ORDER BY debut DESC, id DESC"):
            ses = self.event_sessions(e["id"])
            first = min((s["debut"] for s in ses), default=e["debut"] or "")
            if text and text.lower() not in f"{e['nom']} {e['notes']}".lower():
                continue
            if date_from and first[:10] < date_from:
                continue
            if date_to and first[:10] > date_to:
                continue
            if arme and arme.lower() not in " ".join(s["arme"] or "" for s in ses).lower():
                continue
            n = sum(self.q("SELECT count(*) FROM impact i JOIN carton c ON c.id=i.carton_id JOIN session s ON s.id=c.session_id "
                           "WHERE s.evenement_id=?", e["id"])[0][0] for _ in (0,))
            out.append({"id": e["id"], "nom": e["nom"], "notes": e["notes"], "debut": first, "seances": len(ses), "impacts": n})
        return out

    def champs(self):
        return self.q("SELECT * FROM champ ORDER BY id")

    def champ_add(self, nom):
        nom = nom.strip()
        if not nom:
            raise ValueError(tr("Nom de champ vide"))
        self.run("INSERT OR IGNORE INTO champ(nom) VALUES(?)", nom)
        return self.q("SELECT id FROM champ WHERE nom=?", nom)[0][0]

    def champ_delete(self, champ_id):
        self.run("DELETE FROM champ_valeur WHERE champ_id=?", champ_id)
        self.run("DELETE FROM champ WHERE id=?", champ_id)

    def champ_set(self, sid, champ_id, valeur):
        self.run("INSERT INTO champ_valeur(session_id,champ_id,valeur) VALUES(?,?,?) "
                 "ON CONFLICT(session_id,champ_id) DO UPDATE SET valeur=excluded.valeur", sid, champ_id, valeur)
        self.run("UPDATE session SET modifie=datetime('now','localtime') WHERE id=?", sid)

    def champ_values(self, sid):
        """[(nom, valeur)] : toutes les colonnes personnalisées, vides comprises, dans l'ordre de création."""
        got = {r["champ_id"]: r["valeur"] for r in self.q("SELECT champ_id, valeur FROM champ_valeur WHERE session_id=?", sid)}
        return [(c["nom"], got.get(c["id"], "")) for c in self.champs()]

    def reference_add(self, path, nom="", note=""):
        src = Path(path)
        folder = self.root / "references"
        folder.mkdir(exist_ok=True)
        dst = folder / f"{uuid.uuid4().hex[:8]}_{src.name}"
        shutil.copyfile(src, dst)
        return self.run("INSERT INTO reference(nom,fichier,note,cree) VALUES(?,?,?,?)", nom or src.stem, str(dst.relative_to(self.root)),
                        note, datetime.now().isoformat(timespec="seconds"))

    def references(self):
        return self.q("SELECT * FROM reference ORDER BY nom")

    def reference_delete(self, rid):
        r = self.q("SELECT fichier FROM reference WHERE id=?", rid)
        self.run("DELETE FROM reference WHERE id=?", rid)
        if r:
            self._to_trash("reference", r[0][0], [r[0][0]])

    def set_crop(self, cid, rect):
        """Recadrage non destructif : rect = (x0, y0, x1, y1) en fractions de l'image redressée, ou None. Les fichiers ne changent pas."""
        if rect is not None:
            x0, y0, x1, y1 = (min(max(float(v), 0.0), 1.0) for v in rect)
            if x1 - x0 < 0.2 or y1 - y0 < 0.2:
                raise ValueError(tr("Recadrage trop petit"))
            rect = [x0, y0, x1, y1]
        self.run("UPDATE carton SET recadrage=? WHERE id=?", None if rect is None else json.dumps(rect), cid)
        self.log(cid, "recadrage", "", "aucun" if rect is None else "{:.0f}%–{:.0f}% × {:.0f}%–{:.0f}%".format(*(100 * v for v in rect)))

    def crop(self, cid):
        raw = self.card(cid)["recadrage"]
        return json.loads(raw) if raw else None

    def shots_by_weapon(self):
        """Compteur de coups par arme (tous cartons, essais compris)."""
        return [(r[0] or tr("Arme non renseignée"), r[1]) for r in self.q(
            "SELECT s.arme, count(i.id) FROM session s LEFT JOIN carton c ON c.session_id=s.id LEFT JOIN impact i ON i.carton_id=c.id "
            "GROUP BY s.arme ORDER BY 2 DESC")]

    def weapon_total_until(self, sid):
        """Coups cumulés avec l'arme de la séance, de la première séance jusqu'à celle-ci incluse."""
        s = self.session(sid)
        return self.q("SELECT count(i.id) FROM session s2 JOIN carton c ON c.session_id=s2.id JOIN impact i ON i.carton_id=c.id "
                      "WHERE s2.arme=? AND s2.debut<=?", s["arme"], s["debut"])[0][0]

    def trend(self, sid, recent=3, before=5):
        """Repère d'évolution du R50 pour l'arme de la séance : dernières séances contre les précédentes. None si trop peu de données."""
        s = self.session(sid)
        vals = []
        for o in self.q("SELECT id FROM session WHERE arme=? AND debut<=? ORDER BY debut", s["arme"], s["debut"]):
            st = self.analyse(o["id"])[0]
            if st and st["n"] >= 5:
                vals.append(st["r50"])
        if len(vals) < recent + 2:
            return None
        new, old = vals[-recent:], vals[-recent - before:-recent]
        a, b = sum(new) / len(new), sum(old) / len(old)
        return {"recent": a, "avant": b, "variation": (a - b) / b if b else None, "n": len(vals)}

    def context(self, sid, cid=None):
        """Champs utilisables dans les étiquettes et le rapport (valeur absente = chaîne vide)."""
        s = self.session(sid)
        st = self.analyse(sid)[0]
        ctx = {k: ("" if s[k] is None else s[k]) for k in s.keys()}
        d = datetime.fromisoformat(s["debut"])
        ctx.update(date=d.strftime("%d/%m/%Y"), heure=d.strftime("%H:%M"), session=s["uid"] or "", n=0, total="", moyenne="", derive="",
                   cadran="", r50="", r95="", extreme="")
        if st:
            ctx.update(n=st["n"], total=st["carton"]["total"], moyenne=f"{st['carton']['moy']:.2f}", derive=f"{st['derive']:.1f}",
                       cadran=st["cadran"], r50=f"{st['r50']:.1f}", r95=f"{st['r95']:.1f}", extreme=f"{st['extreme']:.1f}")
        if cid:
            c = self.card(cid)
            ctx.update(carton=f"C{cid}", heure=datetime.fromisoformat(c["prise"]).strftime("%H:%M"))
        for nom, val in self.champ_values(sid):
            ctx[nom] = val
        return ctx

    # ----- sauvegarde, restauration, diagnostic -----
    def backup(self, path):
        """ZIP cohérent : instantané SQLite (API de sauvegarde) + fichiers + manifest.json (tailles, SHA-256, versions)."""
        import tempfile
        path = Path(path)
        self.db.commit()
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "multipass.db"
            dst = sqlite3.connect(snap)
            self.db.backup(dst)
            dst.close()
            entries = [("multipass.db", snap)]
            for f in sorted(self.root.rglob("*")):
                rel = f.relative_to(self.root)
                if not f.is_file() or rel.parts[0] in ("corbeille", "sauvegardes") or f.name.startswith("multipass.db") \
                        or f.resolve() == path.resolve():
                    continue
                entries.append((rel.as_posix(), f))
            manifest = {"logiciel": "Multipass Target Analyzer", "version": __version__, "schema": SCHEMA_VERSION,
                        "date": datetime.now().isoformat(timespec="seconds"), "fichiers": []}
            for name, f in entries:
                manifest["fichiers"].append({"nom": name, "taille": f.stat().st_size,
                                             "sha256": hashlib.sha256(f.read_bytes()).hexdigest()})
            tmp_zip = path.with_name(path.name + ".part")
            with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as z:
                for name, f in entries:
                    z.write(f, name)
                z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
            os.replace(tmp_zip, path)                       # le fichier final n'existe que s'il est complet
        return manifest

    def diagnostic(self):
        """Contrôle d'intégrité : base, fichiers manquants, fichiers orphelins."""
        out = {"base": self.db.execute("PRAGMA integrity_check").fetchone()[0], "manquants": [], "orphelins": []}
        known = set()
        for c in self.q("SELECT photo, image, original FROM carton"):
            for f in c:
                if f:
                    known.add(f)
                    if not (self.root / f).is_file():
                        out["manquants"].append(f)
        for r in self.q("SELECT fichier FROM reference"):
            known.add(r[0])
            if not (self.root / r[0]).is_file():
                out["manquants"].append(r[0])
        for d in ("images", "originaux", "references"):
            for f in sorted((self.root / d).glob("*")) if (self.root / d).exists() else []:
                if f.is_file() and f.relative_to(self.root).as_posix() not in known:
                    out["orphelins"].append(f.relative_to(self.root).as_posix())
        out["ok"] = out["base"] == "ok" and not out["manquants"]
        return out


def verify_backup(path):
    """Liste les anomalies d'une sauvegarde (vide si elle est intègre)."""
    problems = []
    try:
        with zipfile.ZipFile(path) as z:
            if "manifest.json" not in z.namelist():
                return [tr("manifest.json absent")]
            manifest = json.loads(z.read("manifest.json"))
            for e in manifest["fichiers"]:
                try:
                    data = z.read(e["nom"])
                except KeyError:
                    problems.append(tr("{name} : absent de l'archive", name=e["nom"]))
                    continue
                if hashlib.sha256(data).hexdigest() != e["sha256"] or len(data) != e["taille"]:
                    problems.append(tr("{name} : contenu altéré", name=e["nom"]))
    except (zipfile.BadZipFile, OSError, ValueError, KeyError) as e:
        problems.append(tr("Archive illisible ({error})", error=e))
    return problems


def restore_backup(path, dest):
    """Restaure une sauvegarde vérifiée dans un dossier neuf (jamais par-dessus une base existante)."""
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(tr("Le dossier de destination n'est pas vide : {name}", name=dest))
    problems = verify_backup(path)
    if problems:
        raise ValueError("; ".join(problems))
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as z:
        for name in json.loads(z.read("manifest.json"))["fichiers"]:
            target = (dest / name["nom"]).resolve()
            if dest.resolve() not in target.parents:
                raise ValueError(tr("Chemin refusé dans l'archive : {name}", name=name["nom"]))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name["nom"]))
    check = Store(dest)                                      # ouverture = migrations éventuelles + contrôle
    report = check.diagnostic()
    check.db.close()
    if not report["ok"]:
        raise ValueError(tr("La base restaurée échoue au contrôle d'intégrité."))
    return dest
