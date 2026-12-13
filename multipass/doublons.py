"""Deux photos d'un même carton ?

Le critère principal est la superposition des impacts : après recalage, un même carton
photographié deux fois donne les mêmes positions au millimètre près, alors que deux cartons
différents n'alignent presque jamais plus de quelques trous. Le score et l'écart de temps
viennent en appui ; seuls, ils ne prouvent rien (deux séries peuvent faire 87 à deux minutes)."""
import math
from datetime import datetime
from itertools import combinations

from . import scoring
from .i18n import tr

TOL = 1.8          # mm : deux impacts « au même endroit »
MIN_SHOTS = 4
WINDOW = 7 * 86400


def overlap(a, b, tol=TOL):
    """Nombre d'impacts communs (appariement un à un, au plus proche)."""
    pairs = sorted((math.dist(p, q), i, j) for i, p in enumerate(a) for j, q in enumerate(b))
    used_a, used_b = set(), set()
    for d, i, j in pairs:
        if d > tol:
            break
        if i not in used_a and j not in used_b:
            used_a.add(i)
            used_b.add(j)
    return len(used_a)


def compare(a, b, score_a, score_b, seconds):
    """Renvoie None, ou (niveau, impacts communs) avec niveau « probable » ou « possible »."""
    small, big = sorted((len(a), len(b)))
    if small < MIN_SHOTS:
        return None
    n = overlap(a, b)
    share, gap = n / small, abs(score_a - score_b)
    if share >= .8 and big - small <= 2:
        return "probable", n
    if share >= .8:                                  # tous les trous du premier dans le second
        return "possible", n
    if share >= .6:
        return ("probable" if gap <= 3 and seconds <= 300 else "possible"), n
    if share >= .5 and gap <= 2 and seconds <= 300 and big - small <= 2:
        return "possible", n
    return None


def find(store):
    """{id du carton: [constats]} sur toute la base, hors cartons d'essai."""
    cards = []
    for s in store.sessions():
        for c in store.cards(s["id"]):
            pts = [(r["x"], r["y"]) for r in store.shots(c["id"])]
            if c["essai"] or not pts:
                continue
            total = scoring.stats(pts, s["calibre"], s["distance"], s["cote"])["carton"]["total"]
            cards.append((datetime.fromisoformat(c["prise"]), c["id"], pts, total))
    cards.sort(key=lambda t: (t[0], t[1]))
    distinct = store.distinct_pairs()
    found = {}
    for (ta, ia, a, sa), (tb, ib, b, sb) in combinations(cards, 2):
        seconds = (tb - ta).total_seconds()
        if seconds > WINDOW or (min(ia, ib), max(ia, ib)) in distinct:
            continue
        hit = compare(a, b, sa, sb, seconds)
        if hit:
            level, n = hit
            for me, other, mine, theirs, count in ((ia, ib, sa, sb, len(a)), (ib, ia, sb, sa, len(b))):
                found.setdefault(me, []).append(
                    {"autre": other, "niveau": level, "communs": n, "sur": min(len(a), len(b)),
                     "secondes": int(seconds), "scores": (mine, theirs)})
    return found


def delay(seconds):
    if seconds < 90:
        return f"{seconds} s"
    if seconds < 5400:
        return f"{round(seconds / 60)} min"
    return f"{round(seconds / 3600)} h" if seconds < 2 * 86400 else f"{round(seconds / 86400)} " + tr("j")


def describe(store, hit):
    other = store.card(hit["autre"])
    rank = [c["id"] for c in store.cards(other["session_id"])].index(other["id"]) + 1
    when = datetime.fromisoformat(other["prise"]).strftime("%d/%m %H:%M")
    return tr("Doublon {level} du carton {rank} ({when}) : {common}/{of} impacts superposés, écart {gap}, scores {a} / {b}",
              level=tr(hit["niveau"]), rank=rank, when=when, common=hit["communs"], of=hit["sur"],
              gap=delay(hit["secondes"]), a=hit["scores"][0], b=hit["scores"][1])
