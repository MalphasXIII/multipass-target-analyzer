"""Chaque texte passé à tr() a sa traduction en anglais et en hindi, avec les mêmes champs {x}."""
import ast
import string
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from multipass import i18n

fields = lambda s: {f for _, f, _, _ in string.Formatter().parse(s) if f}
used, problems = set(), []
for py in sorted((root / "multipass").glob("*.py")):
    for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and node.args \
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            used.add((py.name, node.args[0].value))
for name, key in sorted(used):
    if key not in i18n.TEXTS:
        problems.append(f"{name}: non traduit : {key[:70]!r}")
        continue
    for lang, text in zip(("en", "hi"), i18n.TEXTS[key]):
        if not text.strip() or fields(text) != fields(key):
            problems.append(f"{name}: champs/texte invalides en {lang} : {key[:60]!r}")

# libellés passés à tr() par variable (listes de champs, options)
os_env = __import__("os").environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from multipass import extras
indirect = [l for _, l in extras.OPTION_LABELS] + [l for _, l in extras.FicheDialog.TEXT] + [l for _, l, *_ in extras.FicheDialog.NUM]
for key in indirect:
    if key not in i18n.TEXTS:
        problems.append(f"extras.py: libellé non traduit : {key!r}")

# repli : une clé inconnue ne doit jamais lever d'exception
for code in i18n.LANGUAGES:
    i18n.current = code
    assert i18n.tr("Texte jamais traduit {x}", x=1) == "Texte jamais traduit 1"
i18n.current = "fr"
assert not problems, "\n".join(problems[:30])
print("OK", len(used), "textes")
