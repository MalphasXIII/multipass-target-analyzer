"""Design : contrastes WCAG 2.2 AA des jetons, thèmes et densités applicables, icônes et logo."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from multipass import icons, logo, theme, tokens


def lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


problems = []
for name, p in tokens.THEMES.items():
    for fg in ("text", "text2", "text3"):
        for bg in ("bg", "side", "surface", "surface2", "hover", "selected"):
            if ratio(p[fg], p[bg]) < 4.5:
                problems.append(f"{name}: texte {fg} sur {bg} = {ratio(p[fg], p[bg]):.2f} (< 4,5)")
    for fg in ("accent", "ok", "info", "warn", "err"):
        if ratio(p[fg], p["surface"]) < 4.5:
            problems.append(f"{name}: {fg} sur surface = {ratio(p[fg], p['surface']):.2f} (< 4,5)")
    if ratio(p["on_accent"], p["accent"]) < 4.5:
        problems.append(f"{name}: texte sur bouton principal = {ratio(p['on_accent'], p['accent']):.2f}")
    if ratio(p["line_strong"], p["surface"]) < 1.4:
        problems.append(f"{name}: bordure renforcée invisible")
for key, (fg, bg) in {"print": ("ink", "bg"), "screen": ("ink", "bg")}.items():
    pal = tokens.PALETTE[key]
    for f in ("ink", "text", "muted", "accent"):
        if ratio(pal[f], pal["bg"]) < 4.5:
            problems.append(f"rapport {key}: {f} sur fond = {ratio(pal[f], pal['bg']):.2f}")
assert not problems, "\n".join(problems)

app = QApplication.instance() or QApplication([])
for mode in ("dark", "light", "auto"):
    for dens in tokens.DENSITY:
        assert theme.apply(app, mode, dens) in ("dark", "light")
        assert app.styleSheet() and theme.density == dens
assert theme.apply(app, "inconnu", "inconnue") == "dark" and theme.density == "standard"
for name in icons.PATHS:
    assert not icons.pixmap(name, "#FFFFFF", 16).isNull()
assert not logo.pixmap(128).isNull()
print("OK")
