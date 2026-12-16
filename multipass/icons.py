"""Icônes vectorielles au trait (grille 24, épaisseur 1,75), dessinées pour MULTIPASS ; la couleur est celle du composant."""
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "cartons": '<rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1" fill="currentColor"/>',
    "rapport": '<path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4"/><path d="M10 12h5M10 16h5"/>',
    "cumul": '<circle cx="9" cy="10" r="1.2" fill="currentColor"/><circle cx="14" cy="8" r="1.2" fill="currentColor"/><circle cx="12" cy="14" r="1.2" fill="currentColor"/>'
             '<circle cx="16" cy="15" r="1.2" fill="currentColor"/><rect x="4" y="4" width="16" height="16" rx="3"/>',
    "progression": '<path d="M4 18l5-6 4 3 7-9"/><path d="M15 6h5v5"/>',
    "evenements": '<rect x="4" y="5" width="16" height="15" rx="3"/><path d="M4 10h16M9 3v4M15 3v4"/>',
    "comparer": '<rect x="3.5" y="5" width="7.5" height="14" rx="2"/><rect x="13" y="5" width="7.5" height="14" rx="2"/>',
    "reglages": '<path d="M5 7h9M18 7h1M5 17h1M10 17h9"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
    "importer": '<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5"/><path d="M5 19h14"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "corbeille": '<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>',
    "plus_actions": '<circle cx="6" cy="12" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/><circle cx="18" cy="12" r="1.3" fill="currentColor"/>',
    "recherche": '<circle cx="11" cy="11" r="6"/><path d="M16 16l4 4"/>',
    "valider": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "export": '<path d="M12 15V4M7.5 8.5L12 4l4.5 4.5"/><path d="M5 19h14"/>',
}


def svg(name, color, size=16):
    body = PATHS[name]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" color="{color}">{body}</svg>').replace("currentColor", color)


def pixmap(name, color, size=16, ratio=2):
    img = QImage(size * ratio, size * ratio, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    QSvgRenderer(QByteArray(svg(name, color, size).encode())).render(p, QRectF(0, 0, size * ratio, size * ratio))
    p.end()
    pix = QPixmap.fromImage(img)
    pix.setDevicePixelRatio(ratio)
    return pix


def icon(name, color, size=16):
    return QIcon(pixmap(name, color, size))
