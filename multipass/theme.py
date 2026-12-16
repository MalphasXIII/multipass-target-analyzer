"""Habillage de l'application : palette bleu nuit, filets fins, accent doré (même identité que le rapport)."""
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

from . import tokens

_P = tokens.PALETTE["screen"]
BG, PANEL, FIELD = _P["bg"], _P["panel"], _P["field"]
INK, TEXT, MUTED, LINE, GOLD, OK = _P["ink"], _P["text"], _P["muted"], _P["line"], _P["accent"], _P["ok"]

QSS = f"""
* {{ outline: 0; }}
QMainWindow, QWidget {{ background: {BG}; color: {TEXT}; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {PANEL}; color: {INK}; border: 1px solid {LINE}; padding: 4px 6px; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {LINE}; top: -1px; }}
QTabBar {{ background: {BG}; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 9px 20px; border: none; border-bottom: 2px solid transparent; font-weight: 500; }}
QTabBar::tab:hover {{ color: {INK}; }}
QTabBar::tab:selected {{ color: {INK}; border-bottom: 2px solid {GOLD}; }}
QPushButton {{ background: transparent; color: {INK}; border: 1px solid {LINE}; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: {GOLD}; color: {GOLD}; }}
QPushButton:pressed {{ background: {PANEL}; }}
QPushButton:checked {{ background: {GOLD}; color: {BG}; border-color: {GOLD}; font-weight: 600; }}
QPushButton:disabled {{ color: #5B6B82; border-color: {PANEL}; }}
QLineEdit, QDoubleSpinBox, QSpinBox, QDateTimeEdit, QComboBox {{ background: {FIELD}; color: {INK}; border: 1px solid {LINE}; border-radius: 6px;
    padding: 5px 8px; selection-background-color: {GOLD}; selection-color: {BG}; }}
QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QDateTimeEdit:focus, QComboBox:focus {{ border-color: {GOLD}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ border-left: 4px solid transparent; border-right: 4px solid transparent; border-top: 5px solid {MUTED}; width: 0; height: 0; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QDateTimeEdit::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button, QDateTimeEdit::down-button
    {{ width: 18px; border: none; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateTimeEdit::up-arrow {{ border-left: 4px solid transparent; border-right: 4px solid transparent; border-bottom: 5px solid {MUTED}; width: 0; height: 0; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateTimeEdit::down-arrow {{ border-left: 4px solid transparent; border-right: 4px solid transparent; border-top: 5px solid {MUTED}; width: 0; height: 0; }}
QComboBox QAbstractItemView {{ background: {PANEL}; color: {INK}; border: 1px solid {LINE}; selection-background-color: {GOLD}; selection-color: {BG}; }}
QListWidget {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 8px; padding: 4px; }}
QListWidget::item {{ padding: 7px 8px; border-radius: 5px; }}
QListWidget::item:hover {{ background: {FIELD}; }}
QListWidget::item:selected {{ background: {FIELD}; color: {INK}; border-left: 3px solid {GOLD}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator, QListWidget::indicator {{ width: 15px; height: 15px; border: 1px solid {MUTED}; border-radius: 4px; background: {FIELD}; }}
QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background: {GOLD}; border-color: {GOLD}; }}
QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {MUTED}; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {LINE}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QSplitter::handle {{ background: {LINE}; }}
QProgressBar {{ background: {FIELD}; border: 1px solid {LINE}; border-radius: 5px; text-align: center; color: {INK}; }}
QProgressBar::chunk {{ background: {GOLD}; border-radius: 4px; }}
QMessageBox, QDialog, QProgressDialog {{ background: {BG}; }}
"""


def apply(app):
    app.setStyle("Fusion")
    fams = QFontDatabase.families()
    for name in ("Inter", "Helvetica Neue", "Segoe UI"):
        if name in fams:
            f = QFont(name)
            f.setPointSizeF(app.font().pointSizeF() if app.font().pointSizeF() > 0 else 10)
            app.setFont(f)
            break
    pal = QPalette()
    for role, col in (("Window", BG), ("WindowText", TEXT), ("Base", FIELD), ("AlternateBase", PANEL), ("Text", INK), ("Button", PANEL),
                      ("ButtonText", INK), ("Highlight", GOLD), ("HighlightedText", BG), ("ToolTipBase", PANEL), ("ToolTipText", INK),
                      ("PlaceholderText", MUTED)):
        pal.setColor(getattr(QPalette, role), QColor(col))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
