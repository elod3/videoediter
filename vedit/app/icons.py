"""Iconițele aplicației, desenate de noi ca trasee SVG pe o grilă de 24. `{c}` e culoarea stării."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from . import theme as T


def _p(d, w=1.4, fill="none", extra=""):
    return f'<path d="{d}" fill="{fill}" stroke="{{c}}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" {extra}/>'


def _f(d, extra=""):
    return f'<path d="{d}" fill="{{c}}" {extra}/>'


def _c(x, y, r, w=1.4, fill="none", extra=""):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{{c}}" stroke-width="{w}" {extra}/>'


def _dot(x, y, r, col="{c}", o=1):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{col}" opacity="{o}"/>'


def _t(x, y, s, size=6):
    return f'<text x="{x}" y="{y}" font-family="Open Sans" font-size="{size}" font-weight="600" fill="{{c}}">{s}</text>'


_RESET = "M6.2 8.2A7.2 7.2 0 1 1 4.8 12.6 M6.4 3.9V8.4H10.9"
_CORNERS = "M4 8V4H8 M16 4H20V8 M20 16V20H16 M8 20H4V16"
SVG = {
    # paginile
    "media": _p("M5 9H19V20H5Z M7 6.5H17 M9 4H15") + _f("M7 18L10.5 13.5L13 16.3L14.8 14.5L17.2 18Z"),
    "photo": _p("M3.5 8H8L9.5 5.5H14.5L16 8H18.5V19H3.5Z") + _c(11, 13, 3.3) + _p("M20.5 3V7 M18.5 5H22.5", 1.1),
    "cut": _p("M9 6H20L17 18H6Z M13.5 4L10 20") + _p("M2.5 9H6 M2 12H5 M1.5 15H4"),
    "edit": _f("M3 5H10.4V8H3Z M13.6 5H21V8H13.6Z M3 10.5H10.4V13.5H3Z M13.6 10.5H18V13.5H13.6Z M5 16H10.4V19H5Z M13.6 16H21V19H13.6Z") + _p("M12 2.5V21.5", 1.2),
    "fusion": _p("M5 20L16.5 7.5L18.8 9.7L7.3 22Z M14 10.2L16.3 12.4") + _p("M8 3V7 M6 5H10 M19.5 2.5V5.5 M18 4H21 M4 10V12 M3 11H5", 1.1),
    "color": "".join(_dot(12 + 8 * x, 12 + 8 * y, 1.9, c) for x, y, c in (
        (0, -1, "{r}"), (.707, -.707, "{m}"), (1, 0, "{b}"), (.707, .707, "{cy}"), (0, 1, "{g}"), (-.707, .707, "{y}"), (-1, 0, "{o}"), (-.707, -.707, "{r}"))) + _dot(12, 12, 1.7),
    "fairlight": _p("M9 17.5V5.5L19 3.5V15.5 M9 9L19 7", 1.6) + _f("M9 17.5A2.7 2.3 0 1 1 3.6 17.5A2.7 2.3 0 1 1 9 17.5Z M19 15.5A2.7 2.3 0 1 1 13.6 15.5A2.7 2.3 0 1 1 19 15.5Z"),
    "deliver": _p("M20 4C14 4 10 7.5 8 12.5L11.5 16C16.5 14 20 10 20 4Z M9.5 9.5H5.5L3.5 13L8 12.6 M14.5 14.5V18.5L11 20.5L11.4 16 M6.5 15.5C4.8 16.2 4.2 18 4 20C6 19.8 7.8 19.2 8.5 17.5") + _c(15, 9, 1.6, 1.2),
    # paletele
    "raw": _p("M9 4H16L20 6.5V13L13 16 M9 4L13 6.5H20 M13 6.5V16") + _p("M3.5 16.5A4.4 4.4 0 0 1 11 13 M11.4 10.6V13.4H8.6 M11.6 17A4.4 4.4 0 0 1 4.4 20.4 M4 22.6V20H6.6"),
    "match": _p("M3 7V4H6 M18 4H21V7 M21 17V20H18 M6 20H3V17", 1.2) + "".join(_f(f"M{x} {y}h2.4v2.4h-2.4z") for x in (5.6, 9.1, 12.6, 16.1) for y in (6.4, 10.2, 14)),
    "wheels": _c(12, 12, 9, 1.8) + _dot(12, 12, 2.1),
    "hdr": _p("M12 21A9 9 0 1 1 20.2 8.3", 1.6) + _dot(12, 12, 1.8) + _p("M12 3V6 M3 12H6", 1.1) + _t(12.2, 20.8, "HDR", 6.4),
    "mixer": _c(6.5, 17, 3) + _dot(14.5, 6.5, 3.4) + _dot(16.5, 17, 3.2, "{c}", .5) + _p("M10 6.5H5.5V11 M3.6 9.2L5.5 11.2L7.4 9.2", 1.2),
    "motion": _p("M8.5 6H21V18H8.5") + _p("M2 9H10 M3.5 12H8 M2 15H9") + _f("M10.5 16L13.5 12.4L15.4 14.3L16.8 13L19.4 16Z"),
    "curves": _p("M3 3V21H21 M3 9H21 M3 15H21 M9 3V21 M15 3V21 M21 3H3 M21 3V21", .7, extra='opacity=".55"') + _p("M3 21C11 20 9 4 21 3.5", 1.7),
    "slice": _p("M8 5C5 9.5 3.5 11.8 3.5 14.2A4.5 4.5 0 0 0 12.5 14.2C12.5 11.8 11 9.5 8 5Z") + "".join(_dot(x, y, .8) for x in (15.5, 18.2, 21) for y in (7, 10.4, 13.8, 17.2)),
    "warper": _p("M12 3L19.8 7.5V16.5L12 21L4.2 16.5V7.5Z M12 7.5L15.9 9.8V14.2L12 16.5L8.1 14.2V9.8Z M12 3V21 M4.2 7.5L19.8 16.5 M19.8 7.5L4.2 16.5", 1) + _dot(12, 12, 1.5),
    "picker": _f("M14.6 6.2L17 3.8A2.4 2.4 0 0 1 20.4 7.2L18 9.6L19 10.6L17.6 12L12.2 6.6L13.6 5.2Z") + _p("M12.8 8.8L5.2 16.4L4 20.2L7.8 19L15.4 11.4", 1.5),
    "window": _p("M12 5.5C17 5.5 20.5 8.4 20.5 12S17 18.5 12 18.5S3.5 15.6 3.5 12S7 5.5 12 5.5Z", 1.6) + "".join(_c(x, y, 1.5, 1.2, "{bg}") for x, y in ((12, 5.5), (20.5, 12), (12, 18.5), (3.5, 12))),
    "tracker": _c(12, 12, 6) + _p("M12 2V9.5 M12 14.5V22 M2 12H9.5 M14.5 12H22", 1.3) + _p("M4 7V4H7 M17 4H20V7 M20 17V20H17 M7 20H4V17", 1),
    "blur": _f("M7.5 4C5 8 3.8 10 3.8 12.2A3.8 3.8 0 0 0 11.4 12.2C11.4 10 10 8 7.5 4Z") + _p("M16 7L21.5 20H10.5Z") + _f("M16 7L21.5 20H16Z"),
    "key": f'<path d="M6 5H21V17H6Z" fill="{{c}}" opacity=".5"/>' + _p("M3 8V20H18 M6 5H21V17H6Z", 1.2) + _dot(13.5, 11, 3.6, "{bg}"),
    "sizing": _p("M6 7H18V17H6Z", 1.4, extra='stroke-dasharray="2.2 2.2"') + _p("M15.5 3.5H21V9 M8.5 20.5H3V15", 1.4),
    "3d": _p("M5 5H19V19H5Z") + _t(6.7, 15, "3D", 8.5) + _p("M2.5 8V16 M21.5 8V16", 1),
    "keyframes": _p("M9 6L15 12L9 18L3 12Z M13 6.5L18.5 12L13 17.5 M16.5 7L21.5 12L16.5 17", 1.2),
    "scopes": _p("M3 3V21H21", 1.4) + _p("M5.5 17L8 10L10 14L12.5 6L15 16L17 9L19.5 15", 1.4),
    "info": _c(12, 12, 8.5) + _p("M12 11V16.5", 1.8) + _dot(12, 7.8, 1.2),
    # sus
    "gallery": _p("M3 10V20H15 M6 7H20V17H6Z") + _f("M8 15L11 11L13.2 13.4L15 11.6L18 15Z") + _p("M4 3V7 M2 5H6", 1.1),
    "luts": _p("M7 6H21V18H7Z M3 9V15 M5 7.5V16.5") + "".join(_dot(x, y, .9) for x in (10.5, 14, 17.5) for y in (9.4, 12, 14.6)),
    "pool": _p("M3 9V20H16 M6 6H21V17H6Z M6 9H21", 1.3) + _f("M8 15.4L11.5 11.4L14 14L16 12.2L19 15.4Z"),
    "clips": _p("M4 5H20V19H4Z M2 8V16 M22 8V16") + _f("M7 16L10.5 11.6L12.8 14L14.6 12.2L17 16Z") + _dot(15.5, 9, 1.2),
    "export": _p("M8 9H4.5V20.5H19.5V9H16 M12 15V3.5 M8.5 6.8L12 3.4L15.5 6.8"),
    "timeline": _p("M3 7H21 M3 12H21 M3 17H21", 1.2) + _f("M5 5.6H12V8.4H5Z M10 10.6H19V13.4H10Z M5 15.6H14V18.4H5Z") + _p("M9 2.5V21.5", 1.2),
    "nodes": _p("M8 12H11 M11 12C13 12 13 6.5 15 6.5 M11 12C13 12 13 17.5 15 17.5") + _c(5.5, 12, 2.4) + _p("M15 4H21V9H15Z M15 15H21V20H15Z"),
    "effects": _p("M3.5 4H20.5V20H3.5Z", 1.2) + _t(7, 16, '<tspan font-style="italic">fx</tspan>', 11),
    "lightbox": _p("M3 5H21V19H3Z M9 5V19 M15 5V19 M3 12H21", 1.3),
    "index": _p("M9 6H21 M9 12H21 M9 18H21", 1.5) + "".join(_dot(4.5, y, 1.4) for y in (6, 12, 18)),
    "inspector": _p("M4 4L13 13 M20 4L6 18 M4 20L7.5 16.5 M15 15L20 20", 1.7),
    "mixer2": _p("M6 4V20 M12 4V20 M18 4V20", 1.3) + _f("M4 13H8V16H4Z M10 7H14V10H10Z M16 11H20V14H16Z"),
    # viewer și transport
    "prev": _f("M4 5H6V19H4Z M13 5V19L6.5 12Z M20.5 5V19L14 12Z"), "next": _f("M18 5H20V19H18Z M11 5V19L17.5 12Z M3.5 5V19L10 12Z"),
    "rev": _f("M17 5V19L7 12Z"), "play": _f("M7 5V19L17 12Z"), "stop": _f("M6 6H18V18H6Z"), "pause": _f("M7 5H10V19H7Z M14 5H17V19H14Z"),
    "loop": _p("M8 7H16A4.8 4.8 0 0 1 16 17H8A4.8 4.8 0 0 1 5.6 8 M10.8 4L7.8 7L10.8 10", 1.6),
    "speaker": _f("M3 9H7L12 4.5V19.5L7 15H3Z") + _p("M15 9A4.2 4.2 0 0 1 15 15 M17.6 6.6A7.8 7.8 0 0 1 17.6 17.4", 1.5),
    "bypass": "".join(_p(d, 2.2).replace("{c}", c) for d, c in (("M4.6 15A8 8 0 0 1 8 5", "{r}"), ("M9 4.6A8 8 0 0 1 19 8", "{y}"), ("M19.8 9.6A8 8 0 0 1 16 19", "{b}"), ("M14.6 19.6A8 8 0 0 1 5.4 16.4", "{g}"))) + _p("M10 14L15 9", 1.5),
    "full": _p("M14 4H20V10 M20 4L13.5 10.5 M10 20H4V14 M4 20L10.5 13.5", 1.4),
    "mark_in": _f("M5 5H7.5V19H5Z M19 5V19L9.5 12Z"), "mark_out": _f("M16.5 5H19V19H16.5Z M5 5V19L14.5 12Z"),
    # editare
    "arrow": _f("M7 3L18.5 13.8L13 14.3L16 20.4L13.6 21.5L10.7 15.3L7 19Z"),
    "trim": _p("M8 5H4V19H8 M16 5H20V19H16 M12 5V19", 1.4) + _f("M7 12L10.3 9.3V14.7Z M17 12L13.7 9.3V14.7Z"),
    "blade": _p("M3 7H21V17H3Z", 1.5) + _p("M6 12H8.5 M10.8 12H13.2 M15.5 12H18", 1.8) + _p("M5.5 7V9 M8.7 7V9 M12 7V9 M15.3 7V9 M18.5 7V9 M5.5 15V17 M8.7 15V17 M12 15V17 M15.3 15V17 M18.5 15V17", 1.1),
    "insert": _p("M7 5H17V13H7Z M3 9V19H9 M21 9V19H15 M12 13V20 M9.6 17.7L12 20.2L14.4 17.7"),
    "overwrite": _p("M4 9H15V19H4Z M9 5H20V15H18") + _p("M12 14H17 M14.8 11.8L17 14L14.8 16.2", 1.2),
    "tov2": _p("M4 14H20V20H4Z M8 4H17V9H8Z M12.5 9V14", 1.4),
    "magnet": _p("M17.6 4.6L10.6 9.4A4.3 4.3 0 1 0 15.5 16.4L20.8 12.6", 2.2),
    "link": _p("M10 14L14 10 M11 7.5L13.6 4.9A4 4 0 0 1 19.2 10.5L16.6 13 M13 16.5L10.4 19.1A4 4 0 0 1 4.8 13.5L7.4 11", 1.9),
    "lock": _p("M5 11H19V20H5Z M8 11V7.5A4 4 0 0 1 16 7.5V11", 1.4) + _dot(12, 15.4, 1.5),
    "zoomfit": _p("M3 5H21V13 M3 5V13H9 M6 5V8 M10 5V8 M14 5V8 M18 5V8", 1.2) + _c(14.5, 14.5, 4, 1.4) + _p("M17.4 17.4L21 21", 1.8),
    "minus": _c(12, 12, 8.6, 1, "{c}", 'opacity=".35"') + _p("M7.5 12H16.5", 1.6), "plus": _c(12, 12, 8.6, 1, "{c}", 'opacity=".35"') + _p("M7.5 12H16.5 M12 7.5V16.5", 1.6),
    "auto": _p("M3 12H21 M12 3V21", 0) + _p("M9.5 5L5 12L9.5 19 M14.5 5L19 12L14.5 19 M12 4V20", 1.5), "film": _p("M3 5H21V19H3Z M7 5V19 M17 5V19 M3 9.7H7 M3 14.3H7 M17 9.7H21 M17 14.3H21", 1.4),
    # mărunte
    "reset": _p(_RESET, 1.5), "resetall": _p(_RESET, 1.4) + _p("M12.2 9.4V15.8 M9 12.6H15.4", 1.4),
    "bars": _p("M4 4V20 M9.3 4V20 M14.6 4V20 M20 4V20", 1.1) + _f("M2.6 14H5.4V20H2.6Z M7.9 9H10.7V20H7.9Z M13.2 11.5H16V20H13.2Z M18.6 7H21.4V20H18.6Z"),
    "logw": _p("M12 21A9 9 0 1 1 20.4 9", 1.6) + _dot(12, 12, 1.8) + _t(12.2, 20.8, "LOG", 6.2),
    "A": _c(12, 12, 9.4, 1.3) + _t(8.2, 16, "A", 11), "dots": "".join(_dot(x, 12, 1.8) for x in (5, 12, 19)), "chevron": _p("M6 9L12 15L18 9", 1.7), "right": _p("M9 6L15 12L9 18", 1.7),
    "black": _p("M9 2V16 M2 9H16", 1.4) + _dot(18.5, 18.5, 3.4, "#000"), "white": _p("M9 2V16 M2 9H16", 1.4) + _dot(18.5, 18.5, 3.4),
    "hand": _p("M7 12V6.5A1.4 1.4 0 0 1 9.8 6.5V11 M9.8 10V4.8A1.4 1.4 0 0 1 12.6 4.8V11 M12.6 10V5.8A1.4 1.4 0 0 1 15.4 5.8V11.5 M15.4 8.5A1.4 1.4 0 0 1 18.2 8.5V15C18.2 18.5 16 21 12.5 21C9 21 7.6 19 4.4 13.4A1.4 1.4 0 0 1 7 12", 1.4),
    "addnode": _p("M4 6H14V14H4Z M14 10H20 M17 15V21 M14 18H20", 1.5), "trash": _p("M5 7H19 M10 7V4H14V7 M7 7L8 20.5H16L17 7 M10.5 10V17.5 M13.5 10V17.5", 1.4),
    "search": _c(10.5, 10.5, 6, 1.7) + _p("M15 15L20.5 20.5", 2), "import": _p("M4 14V20H20V14 M12 3V15 M8 11L12 15.2L16 11", 1.6),
    "home": _f("M12 3.5L21 11.5H18.5V20H14V14H10V20H5.5V11.5H3Z"), "gear": _c(12, 12, 5, 3.2) + _p("M12 2.6V5 M12 19V21.4 M2.6 12H5 M19 12H21.4 M5.4 5.4L7 7 M17 17L18.6 18.6 M18.6 5.4L17 7 M7 17L5.4 18.6", 2.6),
    "linear": _p("M8 9H20V20H8Z M5 2V8 M2 5H8", 1.5), "circle": _c(14, 14, 6, 2) + _p("M5 2V8 M2 5H8", 1.5), "polygon": _p("M9 19L19 8", 2.4) + _p("M5 2V8 M2 5H8", 1.5),
    "pen": _f("M8 20L10 13L15 9L19 13L15 18Z") + _p("M5 2V8 M2 5H8", 1.5), "gradient": f'<path d="M8 9H20V20H8Z" fill="{{c}}" opacity=".7"/>' + _p("M5 2V8 M2 5H8", 1.5),
    "s_linear": _p("M5 5H19V19H5Z", 2.6), "s_circle": _c(12, 12, 7.5, 2.8), "s_polygon": _p("M5 19L19 5", 3), "s_pen": _f("M4 20L7 11L14 5L19 10L13 17Z"), "s_gradient": f'<path d="M4 4H20V20H4Z" fill="{{c}}"/><path d="M4 20L20 4V20Z" fill="{{bg}}" opacity=".35"/>',
    "mask": _p("M4 4H20V20H4Z", 1.4) + _dot(12, 12, 4.2), "invert": f'<path d="M3 3H21V21H3Z" fill="{{c}}"/>' + _dot(12, 12, 6, "{bg}") + _p("M7.5 9.5H16.5 M6.6 12H17.4 M7.5 14.5H16.5", 1.1),
    "eye": _p("M2.5 12C5 7.5 8.5 5.5 12 5.5S19 7.5 21.5 12C19 16.5 15.5 18.5 12 18.5S5 16.5 2.5 12Z", 1.5) + _dot(12, 12, 3),
}
_HUES = {"r": "#e8574a", "m": "#c454c8", "b": "#4f7fe8", "cy": "#3fb8c4", "g": "#4fae58", "y": "#d9c13f", "o": "#e08a3a"}


@lru_cache(2048)
def pixmap(name: str, color: str, size: int, dpr: float = 1.0, bg: str = T.PANEL, vivid: bool = False) -> QPixmap:
    s = SVG[name]
    for k, v in {"c": color, "bg": bg, **(_HUES if vivid or name == "bypass" else dict.fromkeys(_HUES, color))}.items():
        s = s.replace("{" + k + "}", v)
    pm = QPixmap(round(size * dpr), round(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{s}</svg>'.encode())).render(p, QRectF(pm.rect()))
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def icon(name: str, size: int = 18, off: str = "#8c8c91", on: str = "#ffffff", vivid: bool = True) -> QIcon:
    """Gri când e oprit, alb când e pornit sau sub mouse, stins când nu se poate folosi."""
    i = QIcon()
    for mode, state, c in ((QIcon.Mode.Normal, QIcon.State.Off, off), (QIcon.Mode.Active, QIcon.State.Off, "#d4d4d8"),
                           (QIcon.Mode.Normal, QIcon.State.On, on), (QIcon.Mode.Active, QIcon.State.On, on),
                           (QIcon.Mode.Disabled, QIcon.State.Off, "#4c4c52"), (QIcon.Mode.Disabled, QIcon.State.On, "#4c4c52")):
        for d in (1.0, 2.0):
            i.addPixmap(pixmap(name, c, size, d, vivid=vivid and state == QIcon.State.On), mode, state)
    return i


def tool(name: str, tip: str = "", size: int = 18, check=False, on=False, fn=None, off="#8c8c91", lit="#ffffff"):
    from PySide6.QtWidgets import QToolButton

    b = QToolButton(checkable=check, checked=on, objectName="icon")
    b.setIcon(icon(name, size, off, lit))
    b.setIconSize(QSize(size, size))
    b.setToolTip(tip)
    if fn:
        (b.toggled if check else b.clicked).connect(fn)
    return b
