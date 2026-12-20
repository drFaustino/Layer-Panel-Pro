# -*- coding: utf-8 -*-
"""Icone colorate generate al volo (SVG -> QIcon): nessun file binario."""
from qgis.PyQt.QtCore import QByteArray, Qt
from qgis.PyQt.QtGui import QIcon, QPixmap, QPainter
from qgis.PyQt.QtSvg import QSvgRenderer

BLUE = "#2D7FF9"
GREEN = "#2EAD5B"
ORANGE = "#F28C28"
RED = "#E5484D"
PURPLE = "#8E5BD9"
TEAL = "#14A3A3"
PINK = "#D6409F"
GRAY = "#6B7280"
AMBER = "#D99A00"
INDIGO = "#4F46E5"

_S = ('stroke="#fff" stroke-width="2" stroke-linecap="round" '
      'stroke-linejoin="round" fill="none"')

_FOLDER = ('M3.5 8a2 2 0 0 1 2-2H10l2 2h6.5a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-13'
           'a2 2 0 0 1-2-2z')

GLYPHS = {
    "plus": '<path d="M12 6v12M6 12h12" @S/>',
    "minus": '<path d="M6 12h12" @S/>',
    "check": '<path d="M5.5 12.5l4 4 9-9" @S/>',
    "folder": '<path d="%s" fill="#fff"/>' % _FOLDER,
    "folder_plus": ('<path d="%s" fill="#fff"/><path d="M12 10.5v5M9.5 13h5" '
                    'stroke="@BG" stroke-width="1.8" stroke-linecap="round"/>' % _FOLDER),
    "folder_down": ('<path d="%s" fill="#fff"/><path d="M12 10v5.5M9.5 13.2l2.5 2.5 '
                    '2.5-2.5" stroke="@BG" stroke-width="1.8" stroke-linecap="round" '
                    'stroke-linejoin="round" fill="none"/>' % _FOLDER),
    "trash": ('<path d="M6 7h12M9.5 7V5h5v2M7.5 7l.8 11.5h7.4L16.5 7M10.5 10.5v5'
              'M13.5 10.5v5" @S/>'),
    "copy": ('<rect x="8.5" y="8.5" width="10" height="10" rx="1.8" @S/>'
             '<path d="M15.5 8.5V6.5a1.8 1.8 0 0 0-1.8-1.8H6.5A1.8 1.8 0 0 0 4.7 '
             '6.5v7.2a1.8 1.8 0 0 0 1.8 1.8h2" @S/>'),
    "rename": '<path d="M9 5h6M9 19h6M12 5v14" @S/>',
    "pencil": ('<path d="M5 19l1-4L16.5 4.5a2 2 0 0 1 2.8 0l.2.2a2 2 0 0 1 0 2.8L9 18z" @S/>'
               '<path d="M14.5 6.5l3 3" @S/>'),
    "zoom": '<circle cx="10.5" cy="10.5" r="5.5" @S/><path d="M15 15l5 5" @S/>',
    "zoom_sel": ('<circle cx="10.5" cy="10.5" r="5.5" @S/><path d="M15 15l5 5" @S/>'
                 '<circle cx="10.5" cy="10.5" r="1.7" fill="#fff"/>'),
    "table": ('<rect x="4" y="5" width="16" height="14" rx="2" @S/>'
              '<path d="M4 10h16M4 14.5h16M10 10v9" @S/>'),
    "props": ('<path d="M5 8h14M5 16h14" @S/>'
              '<circle cx="9" cy="8" r="2.3" fill="@BG" stroke="#fff" stroke-width="2"/>'
              '<circle cx="15" cy="16" r="2.3" fill="@BG" stroke="#fff" stroke-width="2"/>'),
    "filter": '<path d="M4.5 5.5h15l-5.8 7v5.5l-3.4 1.8v-7.3z" fill="#fff"/>',
    "save": ('<path d="M5 5h11l3 3v11H5z" @S/><path d="M8 5v5h7V5M8 19v-5h8v5" @S/>'),
    "eye": ('<path d="M3 12c2.5-4 5.5-6 9-6s6.5 2 9 6c-2.5 4-5.5 6-9 6s-6.5-2-9-6z" @S/>'
            '<circle cx="12" cy="12" r="2.6" fill="#fff"/>'),
    "eye_off": ('<path d="M3 12c2.5-4 5.5-6 9-6s6.5 2 9 6c-2.5 4-5.5 6-9 6s-6.5-2-9-6z" @S/>'
                '<path d="M4 20L20 4" @S/>'),
    "eye_one": ('<path d="M3 12c2.5-4 5.5-6 9-6s6.5 2 9 6c-2.5 4-5.5 6-9 6s-6.5-2-9-6z" @S/>'
                '<circle cx="12" cy="12" r="2.6" fill="#fff"/><path d="M5 5l14 14" '
                'stroke="@BG" stroke-width="0"/>'),
    "expand": '<path d="M7 6l5 5 5-5M7 13l5 5 5-5" @S/>',
    "collapse": '<path d="M7 11l5-5 5 5M7 18l5-5 5 5" @S/>',
    "up": '<path d="M12 19V6M6.5 11.5L12 6l5.5 5.5" @S/>',
    "down": '<path d="M12 5v13M6.5 12.5L12 18l5.5-5.5" @S/>',
    "top": '<path d="M6 4.5h12M12 19V9M7 13l5-5 5 5" @S/>',
    "bottom": '<path d="M6 19.5h12M12 5v10M7 11l5 5 5-5" @S/>',
    "brush": ('<path d="M12 4.5a7.5 7.5 0 1 0 0 15c1.4 0 1.9-1 1.3-1.9-.7-1 0-2.1 1.2-2.1'
              'H17a2.8 2.8 0 0 0 2.8-2.8C19.8 8 16.4 4.5 12 4.5z" fill="#fff"/>'
              '<circle cx="8.3" cy="11" r="1.3" fill="@BG"/>'
              '<circle cx="11.5" cy="8" r="1.3" fill="@BG"/>'
              '<circle cx="15.3" cy="9.5" r="1.3" fill="@BG"/>'),
    "paste": ('<rect x="6" y="6" width="12" height="14" rx="2" @S/>'
              '<path d="M9.5 6V4.5h5V6M9 12h6M9 15.5h6" @S/>'),
    "layers": ('<path d="M12 4.5l8 4-8 4-8-4z" fill="#fff"/>'
               '<path d="M4.5 12.5l7.5 3.8 7.5-3.8M4.5 16l7.5 3.8 7.5-3.8" @S/>'),
    "star": ('<path d="M12 4.5l2.3 4.8 5.2.7-3.8 3.7.9 5.2L12 16.4l-4.6 2.5.9-5.2L4.5 10'
             'l5.2-.7z" fill="#fff"/>'),
    "import": '<path d="M12 4.5v10M7.5 10.5L12 15l4.5-4.5M5 19.5h14" @S/>',
    "export": '<path d="M12 15V5M7.5 9L12 4.5 16.5 9M5 19.5h14" @S/>',
    "refresh": ('<path d="M18.5 8A7 7 0 0 0 6 9M5.5 16A7 7 0 0 0 18 15" @S/>'
                '<path d="M18.5 4v4h-4M5.5 20v-4h4" @S/>'),
    "gear": ('<circle cx="12" cy="12" r="3" @S/>'
             '<path d="M12 3.5v3M12 17.5v3M3.5 12h3M17.5 12h3M6 6l2.1 2.1M15.9 15.9L18 18'
             'M18 6l-2.1 2.1M8.1 15.9L6 18" @S/>'),
    "file_plus": ('<path d="M7 3.5h7l4.5 4.5v12.5H7z" @S/>'
                  '<path d="M14 3.5V8h4.5M12.5 12v5M10 14.5h5" @S/>'),
    "file": '<path d="M7 3.5h7l4.5 4.5v12.5H7z" @S/><path d="M14 3.5V8h4.5M10 13h5M10 16.5h5" @S/>',
    "globe": ('<circle cx="12" cy="12" r="8" @S/>'
              '<path d="M4 12h16M12 4c3 3 3 13 0 16M12 4c-3 3-3 13 0 16" @S/>'),
    "count": '<path d="M9 5l-1.5 14M16.5 5L15 19M5.5 9.5h14M4.5 14.5h14" @S/>',
    "db": ('<ellipse cx="12" cy="6.5" rx="6.5" ry="2.5" @S/>'
           '<path d="M5.5 6.5v11c0 1.4 2.9 2.5 6.5 2.5s6.5-1.1 6.5-2.5v-11'
           'M5.5 12c0 1.4 2.9 2.5 6.5 2.5s6.5-1.1 6.5-2.5" @S/>'),
    "raster": ('<rect x="4.5" y="4.5" width="15" height="15" rx="1.5" @S/>'
               '<path d="M9.5 4.5v15M14.5 4.5v15M4.5 9.5h15M4.5 14.5h15" @S/>'),
    "vector": ('<path d="M6 17l2-9 8-3 3 8z" @S/><circle cx="6" cy="17" r="1.8" fill="#fff"/>'
               '<circle cx="8" cy="8" r="1.8" fill="#fff"/><circle cx="16" cy="5" r="1.8" fill="#fff"/>'
               '<circle cx="19" cy="13" r="1.8" fill="#fff"/>'),
    "cloud": ('<circle cx="8" cy="9" r="1.4" fill="#fff"/><circle cx="14" cy="7" r="1.4" fill="#fff"/>'
              '<circle cx="17" cy="12" r="1.4" fill="#fff"/><circle cx="10" cy="14" r="1.4" fill="#fff"/>'
              '<circle cx="14.5" cy="17" r="1.4" fill="#fff"/><circle cx="6.5" cy="17" r="1.4" fill="#fff"/>'),
    "project": ('<path d="M4.5 19.5V6.5a2 2 0 0 1 2-2h9l3 3v12z" @S/>'
                '<path d="M8 12.5l2.5 2.5 5-5" @S/>'),
    "script": '<path d="M9 7l-5 5 5 5M15 7l5 5-5 5" @S/>',
    "link": ('<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1" @S/>'
             '<path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" @S/>'),
    "bolt": '<path d="M13 3.5L6 13.5h5l-1 7 8-10h-5z" fill="#fff"/>',
    "x": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11" @S/>',
}

_cache = {}


def glyph_names():
    return sorted(GLYPHS.keys())


def make_icon(glyph, color=BLUE, size=48):
    key = (glyph, color, size)
    if key in _cache:
        return _cache[key]
    body = GLYPHS.get(glyph, GLYPHS["gear"]).replace("@S", _S).replace("@BG", color)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           '<rect x="0.8" y="0.8" width="22.4" height="22.4" rx="5.5" fill="%s"/>'
           '<rect x="0.8" y="0.8" width="22.4" height="22.4" rx="5.5" fill="none" '
           'stroke="#000" stroke-opacity="0.18"/>%s</svg>') % (color, body)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p)
    p.end()
    icon = QIcon(pm)
    _cache[key] = icon
    return icon
