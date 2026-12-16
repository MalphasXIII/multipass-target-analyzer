"""Jetons de design : source unique des couleurs, dimensions et typographies (interface et rapport).

Identité « Midnight Gold » : bleu nuit profond, surfaces étagées, or champagne réservé à ce qui compte.
Thème sombre et thème clair « Porcelain » ; trois densités. Les contrastes sont vérifiés par tests/test_design.py."""

DARK = dict(
    bg="#0B1018", side="#0F1621", surface="#151E2B", surface2="#1B2635", hover="#243245", selected="#29384C",
    line="#263344", line_strong="#3B4B60", accent="#E5B85C", accent_hover="#F2CB80", on_accent="#0B1018",
    text="#F3F6FA", text2="#B8C3D2", text3="#94A3B8", ok="#48C9A0", info="#69A7FF", warn="#F2B84B", err="#F47782", violet="#AC96F8",
    disabled="#6B7A8E",
)
LIGHT = dict(
    bg="#F4F6F9", side="#EBEFF4", surface="#FFFFFF", surface2="#F8FAFC", hover="#E6EBF2", selected="#DCE5F0",
    line="#DFE5EC", line_strong="#B7C2D0", accent="#92630C", accent_hover="#7A5209", on_accent="#FFFFFF",
    text="#172235", text2="#526174", text3="#4F5E72", ok="#1D7A5F", info="#2B62C0", warn="#8A5A00", err="#B3363F", violet="#5B45B0",
    disabled="#8996A6",
)
THEMES = {"dark": DARK, "light": LIGHT}

# Rapport : « print » = papier (Porcelain), « screen » = lecture à l'écran (Midnight Gold) ; mêmes jetons, clés historiques.
PALETTE = {
    "print": dict(bg="#FFFFFF", panel="#F8FAFC", ink=LIGHT["text"], text="#334155", muted=LIGHT["text2"], line=LIGHT["line"],
                  accent=LIGHT["accent"], ok=LIGHT["ok"], bad=LIGHT["err"], field="#F4F6F9"),
    "screen": dict(bg=DARK["bg"], panel=DARK["surface"], ink=DARK["text"], text=DARK["text2"], muted=DARK["text3"], line=DARK["line"],
                   accent=DARK["accent"], ok=DARK["ok"], bad=DARK["err"], field=DARK["surface2"]),
}

# Grille de 4 pt
SPACE = {"xs": 4, "s": 8, "m": 12, "l": 16, "xl": 24, "xxl": 32}
RADIUS = {"badge": 5, "field": 7, "button": 8, "menu": 10, "panel": 12, "card": 14, "modal": 16}

# Densités : texte, hauteur des boutons et champs, hauteur des lignes, marge interne
DENSITY = {
    "compact": dict(text=13, button=28, row=30, pad=12),
    "standard": dict(text=14, button=34, row=36, pad=16),
    "comfort": dict(text=16, button=40, row=44, pad=24),
}
# Échelle typographique (px, graisse) ; les chiffres sont tabulaires là où le moteur le permet
TYPE = {"display": (32, 650), "title": (25, 600), "section": (18, 600), "panel": (15, 600), "body": (14, 400), "nav": (13, 500),
        "button": (13, 500), "secondary": (12, 400), "caption": (11, 400)}

FONT_UI = ["SF Pro Text", "Inter", "Helvetica Neue", "Arial", "Noto Sans Devanagari"]
FONT_MONO = ["SF Mono", "JetBrains Mono", "IBM Plex Mono", "Menlo", "DejaVu Sans Mono"]
