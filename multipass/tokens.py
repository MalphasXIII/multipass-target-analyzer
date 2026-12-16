"""Jetons de design communs à l'interface (theme.py) et au rapport (pages.py) : une seule source pour les couleurs."""
PALETTE = {
    "print": dict(bg="#FFFFFF", panel="#F4F6F8", ink="#142338", text="#334155", muted="#6B7788", line="#D5DBE3",
                  accent="#D49B35", ok="#25856A", bad="#B4443C", field="#F4F6F8"),
    "screen": dict(bg="#0F1B2D", panel="#17263B", ink="#F1F5F9", text="#CBD5E1", muted="#94A3B8", line="#2C3C54",
                   accent="#D49B35", ok="#3DB08F", bad="#E0786F", field="#12203A"),
}
FONT_UI = ["Inter", "Helvetica Neue", "Arial"]
FONT_MONO = ["IBM Plex Mono", "Menlo", "DejaVu Sans Mono"]
