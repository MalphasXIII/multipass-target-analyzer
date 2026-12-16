"""Habillage de l'application, construit à partir des jetons (tokens.py) : thèmes sombre / clair / système, trois densités.

Les constantes BG, PANEL, … sont mises à jour par apply() ; le code qui construit une couleur au vol doit les lire à ce moment-là."""
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

from . import tokens

MODES = ("auto", "dark", "light")
mode, density, resolved = "dark", "standard", "dark"
P = dict(tokens.DARK)
BG = PANEL = FIELD = INK = TEXT = MUTED = LINE = GOLD = OK = ""


def is_dark():
    return resolved == "dark"


def resolve(app, wanted):
    if wanted == "auto":
        try:
            from PySide6.QtCore import Qt
            return "light" if app.styleHints().colorScheme() == Qt.ColorScheme.Light else "dark"
        except (AttributeError, ImportError):
            return "dark"
    return wanted if wanted in tokens.THEMES else "dark"


def qss(p, d, check=""):
    R = tokens.RADIUS
    fs, bh = d["text"], d["button"]
    return f"""
* {{ outline: 0; }}
QMainWindow, QDialog, QMessageBox, QProgressDialog {{ background: {p['bg']}; }}
QWidget {{ background: {p['bg']}; color: {p['text2']}; font-size: {fs}px; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ color: {p['text']}; font-size: 25px; font-weight: 600; }}
QLabel[role="section"] {{ color: {p['text']}; font-size: 18px; font-weight: 600; }}
QLabel[role="panel"] {{ color: {p['text']}; font-size: 15px; font-weight: 600; }}
QLabel[role="caption"] {{ color: {p['text3']}; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
QLabel[role="muted"] {{ color: {p['text3']}; font-size: 12px; }}
QToolTip {{ background: {p['surface2']}; color: {p['text']}; border: 1px solid {p['line_strong']}; border-radius: 6px; padding: 5px 8px; }}

QWidget#sidebar {{ background: {p['side']}; border-right: 1px solid {p['line']}; }}
QWidget#sidebar QLabel, QWidget#sidebar QToolButton {{ background: transparent; }}
QLabel#brand {{ color: {p['text']}; font-size: 14px; font-weight: 650; letter-spacing: 2px; }}
QListWidget#nav {{ background: transparent; border: none; padding: 0; }}
QListWidget#nav::item {{ color: {p['text2']}; padding: 0 12px; height: {d['row']}px; border-radius: {R['field']}px; margin: 1px 0; font-size: 13px; font-weight: 500; }}
QListWidget#nav::item:hover {{ background: {p['hover']}; color: {p['text']}; }}
QListWidget#nav::item:selected {{ background: {p['selected']}; color: {p['text']}; border-left: 2px solid {p['accent']}; }}
QListWidget#sessions {{ background: transparent; border: none; padding: 0; }}
QListWidget#sessions::item {{ padding: 8px 10px; border-radius: {R['field']}px; margin: 1px 0; }}
QListWidget#sessions::item:hover {{ background: {p['hover']}; }}
QListWidget#sessions::item:selected {{ background: {p['selected']}; color: {p['text']}; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {p['text3']}; padding: 9px 18px; border: none; border-bottom: 2px solid transparent; font-weight: 500; }}
QTabBar::tab:hover {{ color: {p['text']}; }}
QTabBar::tab:selected {{ color: {p['text']}; border-bottom: 2px solid {p['accent']}; }}

QPushButton, QToolButton {{ background: {p['surface2']}; color: {p['text']}; border: 1px solid {p['line']}; border-radius: {R['button']}px;
    padding: 0 14px; min-height: {bh - 2}px; font-size: 13px; font-weight: 500; }}
QPushButton:hover, QToolButton:hover {{ background: {p['hover']}; border-color: {p['line_strong']}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {p['selected']}; }}
QPushButton:focus, QToolButton:focus {{ border: 1px solid {p['accent']}; }}
QPushButton:checked {{ background: {p['selected']}; border-color: {p['accent']}; color: {p['text']}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {p['disabled']}; background: transparent; border-color: {p['line']}; }}
QPushButton[variant="primary"] {{ background: {p['accent']}; color: {p['on_accent']}; border: 1px solid {p['accent']}; font-weight: 600; }}
QPushButton[variant="primary"]:hover {{ background: {p['accent_hover']}; border-color: {p['accent_hover']}; }}
QPushButton[variant="primary"]:focus {{ border: 2px solid {p['text']}; }}
QPushButton[variant="primary"]:disabled {{ background: {p['line']}; color: {p['disabled']}; border-color: {p['line']}; }}
QPushButton[variant="tertiary"], QToolButton[variant="tertiary"] {{ background: transparent; border: 1px solid transparent; color: {p['text2']}; }}
QPushButton[variant="tertiary"]:hover, QToolButton[variant="tertiary"]:hover {{ background: {p['hover']}; color: {p['text']}; }}
QPushButton[variant="destructive"] {{ background: transparent; border: 1px solid transparent; color: {p['err']}; }}
QPushButton[variant="destructive"]:hover {{ background: {p['hover']}; border-color: {p['err']}; }}
QPushButton[variant="link"] {{ background: transparent; border: none; color: {p['info']}; padding: 0 4px; }}
QPushButton[variant="link"]:hover {{ color: {p['text']}; text-decoration: underline; }}
QToolButton::menu-indicator {{ image: none; }}

QLineEdit, QDoubleSpinBox, QSpinBox, QDateTimeEdit, QComboBox, QPlainTextEdit {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['line']};
    border-radius: {R['field']}px; padding: 0 10px; min-height: {bh - 2}px; selection-background-color: {p['accent']}; selection-color: {p['on_accent']}; }}
QPlainTextEdit {{ padding: 8px 10px; }}
QLineEdit {{ min-width: 60px; }}
QLineEdit:hover, QDoubleSpinBox:hover, QSpinBox:hover, QDateTimeEdit:hover, QComboBox:hover {{ border-color: {p['line_strong']}; }}
QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QDateTimeEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 1px solid {p['accent']}; }}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {p['disabled']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ border-left: 4px solid transparent; border-right: 4px solid transparent; border-top: 5px solid {p['text3']}; width: 0; height: 0; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QDateTimeEdit::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button, QDateTimeEdit::down-button
    {{ width: 18px; border: none; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateTimeEdit::up-arrow {{ border-left: 4px solid transparent; border-right: 4px solid transparent; border-bottom: 5px solid {p['text3']}; width: 0; height: 0; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateTimeEdit::down-arrow {{ border-left: 4px solid transparent; border-right: 4px solid transparent; border-top: 5px solid {p['text3']}; width: 0; height: 0; }}
QComboBox QAbstractItemView, QMenu {{ background: {p['surface2']}; color: {p['text']}; border: 1px solid {p['line_strong']}; border-radius: {R['menu']}px; padding: 4px;
    selection-background-color: {p['selected']}; selection-color: {p['text']}; }}
QMenu::item {{ padding: 7px 24px 7px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p['selected']}; }}
QMenu::separator {{ height: 1px; background: {p['line']}; margin: 4px 8px; }}
QMenuBar {{ background: {p['side']}; color: {p['text2']}; }}
QMenuBar::item:selected {{ background: {p['hover']}; border-radius: 5px; }}

QListWidget {{ background: {p['surface']}; border: 1px solid {p['line']}; border-radius: {R['panel']}px; padding: 4px; }}
QListWidget::item {{ padding: 7px 8px; border-radius: 6px; }}
QListWidget::item:hover {{ background: {p['hover']}; }}
QListWidget::item:selected {{ background: {p['selected']}; color: {p['text']}; }}
QTableView, QTableWidget {{ background: {p['surface']}; alternate-background-color: {p['surface2']}; border: 1px solid {p['line']}; gridline-color: {p['line']}; }}
QHeaderView::section {{ background: {p['surface2']}; color: {p['text3']}; border: none; border-bottom: 1px solid {p['line']}; padding: 8px; font-weight: 600; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}
QCheckBox::indicator, QListWidget::indicator {{ width: 16px; height: 16px; border: 1px solid {p['line_strong']}; border-radius: 5px; background: {p['surface']}; }}
QCheckBox::indicator:hover {{ border-color: {p['accent']}; }}
QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; image: url({check}); }}
QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p['line_strong']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {p['text3']}; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p['line_strong']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QSplitter::handle {{ background: {p['line']}; width: 1px; }}
QProgressBar {{ background: {p['surface2']}; border: 1px solid {p['line']}; border-radius: 6px; text-align: center; color: {p['text']}; }}
QProgressBar::chunk {{ background: {p['accent']}; border-radius: 5px; }}
"""


def apply(app, wanted="dark", dens="standard"):
    """Applique thème et densité à toute l'application ; renvoie le thème effectif (« dark » ou « light »)."""
    global mode, density, resolved, P, BG, PANEL, FIELD, INK, TEXT, MUTED, LINE, GOLD, OK
    mode, density = (wanted if wanted in MODES else "dark"), (dens if dens in tokens.DENSITY else "standard")
    resolved = resolve(app, mode)
    P = dict(tokens.THEMES[resolved])
    BG, PANEL, FIELD, INK, TEXT, MUTED, LINE, GOLD, OK = (P["bg"], P["surface"], P["surface2"], P["text"], P["text2"], P["text3"], P["line"],
                                                           P["accent"], P["ok"])
    d = tokens.DENSITY[density]
    app.setStyle("Fusion")
    fams = set(QFontDatabase.families())
    f = QFont(app.font())
    chosen = next((n for n in tokens.FONT_UI if n in fams), None)
    if chosen:
        f.setFamilies([chosen] + [n for n in tokens.FONT_UI if n in fams and n != chosen])
    f.setPixelSize(d["text"])
    if hasattr(f, "setFeature"):
        try:
            f.setFeature("tnum", 1)                     # chiffres tabulaires : les nombres gardent leur largeur
        except (TypeError, ValueError):
            pass
    app.setFont(f)
    pal = QPalette()
    for role, col in (("Window", P["bg"]), ("WindowText", P["text2"]), ("Base", P["surface"]), ("AlternateBase", P["surface2"]), ("Text", P["text"]),
                      ("Button", P["surface2"]), ("ButtonText", P["text"]), ("Highlight", P["accent"]), ("HighlightedText", P["on_accent"]),
                      ("ToolTipBase", P["surface2"]), ("ToolTipText", P["text"]), ("PlaceholderText", P["text3"])):
        pal.setColor(getattr(QPalette, role), QColor(col))
    app.setPalette(pal)
    import tempfile
    from pathlib import Path
    from . import icons
    mark = Path(tempfile.gettempdir()) / f"multipass_check_{resolved}.png"
    icons.pixmap("valider", P["on_accent"], 14, 2).save(str(mark))
    app.setStyleSheet(qss(P, d, mark.as_posix()))
    return resolved
