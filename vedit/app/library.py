"""Effects Library: ce se poate trage pe timeline (tranziții, titluri, generatoare, efecte, sunete), în locurile din Resolve."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QMimeData, QPointF, QRectF, QSettings, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QFont, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QMenu, QScrollArea, QSplitter, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from . import theme as T
from .icons import icon, pixmap, tool
from .widgets import head

EFFECT = "application/x-vedit-effect"        # „fel|nume”

FX_NAMES = {"blur": "Gaussian Blur", "boxblur": "Box Blur", "dblur": "Directional Blur", "pixelate": "Mosaic Blur", "sharpen": "Sharpen",
            "denoise": "Noise Reduction", "glow": "Glow", "halation": "Halation", "vignette": "Vignette", "grain": "Film Grain",
            "chromatic": "Chromatic Aberration", "edges": "Edge Detect", "emboss": "Emboss", "invert": "Invert Color", "mirror": "Mirrors",
            "tint": "Color Tint", "posterize": "Posterize", "scanlines": "Scanlines", "glitch": "Digital Glitch", "shake": "Camera Shake",
            "lens": "Lens Distortion", "blanking": "Blanking Fill", "border": "Colored Border", "color": "Color Corrector", "grade": "Color Grade",
            "text": "Text+", "transform": "Transform", "window": "Window", "luma_mask": "Luma Keyer", "chroma_key": "Chroma Keyer",
            "particles": "Particles", "shape3d": "Shape 3D", "solid": "Background", "media": "MediaIn", "merge": "Merge", "in": "MediaIn1", "out": "MediaOut1", "wheels": "Color Wheels",
            "curves": "Color Curves", "hue": "Hue"}

# catalogul de noduri e în română (îl citește și agentul); aplicația arată numele din Resolve
LABELS = {"expunere (stopuri)": "Exposure", "contrast": "Contrast", "saturație": "Saturation", "temperatură (K)": "Temperature", "tentă (verde ↔ magenta)": "Tint",
          "canal": "Channel", "rotire nuanță (°)": "Hue", "luminozitate": "Lightness", "rază (% din cadru)": "Blur Size", "intensitate": "Strength", "prag de lumină": "Threshold",
          "roșu (0) → portocaliu-auriu (1)": "Warmth", "cantitate": "Amount", "decalaj (% din cadru)": "Offset", "pixel (% din cadru)": "Pixel Size", "unghi (°)": "Angle",
          "lungime (% din cadru)": "Length", "orizontal (% din cadru)": "Horizontal", "vertical (% din cadru)": "Vertical", "spațial": "Spatial", "în timp": "Temporal", "culoare": "Color",
          "cât": "Amount", "trepte": "Levels", "distanța (% din cadru)": "Line Spacing", "la câte secunde": "Interval (s)", "zgomot": "Noise", "amplitudine (% din cadru)": "Motion Amount",
          "viteză": "Speed", "distorsiune": "Distortion", "margini": "Edges", "raport": "Aspect Ratio", "grosime (% din cadru)": "Border Width", "axă": "Axis",
          "zoom (animat: de la 1 în sus)": "Zoom", "poziție X": "Center X", "poziție Y": "Center Y", "rotire (°)": "Angle", "centru X": "Center X", "centru Y": "Center Y", "lățime": "Width",
          "înălțime": "Height", "margine moale": "Soft Edge", "inversată": "Invert", "de la": "Low", "până la": "High", "culoarea scoasă": "Key Color", "toleranță": "Tolerance",
          "margine": "Soft Edge", "fișier": "Clip", "pornește de la secunda": "Start (s)", "în cadru": "Fit", "mod": "Apply Mode", "opacitate": "Blend", "punct 0%": "Point 0%",
          "punct 25%": "Point 25%", "punct 50%": "Point 50%", "punct 75%": "Point 75%", "punct 100%": "Point 100%"}
VALUES = {"umple": "Fill", "încadrează": "Fit"}


def label(s: str) -> str:
    return LABELS.get(s) or s[:1].upper() + s[1:]


_LOW = {"font": "Open Sans", "bold": "da", "align": "left", "anchor": "center", "size": 5.5}
TITLES = {
    "Left Lower Third": ("Nume Prenume\nFuncția", {**_LOW, "x": .08, "y": .84, "sh_on": "da"}, {}),
    "Middle Lower Third": ("Nume Prenume\nFuncția", {**_LOW, "align": "center", "x": .5, "y": .84, "sh_on": "da"}, {}),
    "Right Lower Third": ("Nume Prenume\nFuncția", {**_LOW, "align": "right", "x": .92, "y": .84, "sh_on": "da"}, {}),
    "Scroll": ("Rândul 1\nRândul 2\nRândul 3\nRândul 4\nRândul 5", {"size": 7}, {"y": [(0, 1.4, "linear"), (1, -.4, "linear")]}),
    "Text": ("Basic Title", {"size": 10}, {}),
    "Text+": ("Custom Title", {"size": 10, "bold": "da"}, {}),
}
_IN = "smooth"
FUSION_TITLES = {
    "Background Reveal": ("Background Reveal", {"size": 8, "bold": "da", "bg_on": "da", "bg_op": 1, "bg_color": "#E64B3D", "bg_h": .14},
                          {"bg_w": [(0, 0, _IN), (.12, .72, "hold"), (.88, .72, _IN), (1, 0, _IN)], "opacity": [(0, 0, "hold"), (.02, 1, "hold"), (1, 1, _IN)],
                           "write": [(.08, 0, "linear"), (.22, 1, "hold")]}),
    "Background Reveal Lower Third": ("Nume Prenume", {**_LOW, "align": "center", "x": .24, "y": .85, "bg_on": "da", "bg_op": 1, "bg_color": "#101010", "bg_h": .1},
                                      {"bg_w": [(0, 0, _IN), (.12, .4, "hold"), (.88, .4, _IN), (1, 0, _IN)], "write": [(.08, 0, "linear"), (.22, 1, "hold")]}),
    "Fade On": ("Fade On", {"size": 11}, {"opacity": [(0, 0, _IN), (.15, 1, "hold"), (.85, 1, _IN), (1, 0, _IN)]}),
    "Rise Fade": ("Rise Fade", {"size": 11, "bold": "da"}, {"y": [(0, .6, _IN), (.14, .5, "hold")], "opacity": [(0, 0, _IN), (.12, 1, "hold"), (.9, 1, _IN), (1, 0, _IN)]}),
    "Slide In": ("Slide In", {"size": 11, "bold": "da"}, {"x": [(0, -.4, _IN), (.14, .5, "hold"), (.88, .5, _IN), (1, 1.4, _IN)]}),
    "Typewriter": ("Typewriter", {"size": 8, "font": "Courier New", "align": "left", "x": .12}, {"write": [(0, 0, "linear"), (.45, 1, "hold")]}),
    "Zoom In": ("Zoom In", {"size": 12, "bold": "da"}, {"zoom_x": [(0, .2, _IN), (.12, 1, "linear"), (1, 1.12, "linear")], "zoom_y": [(0, .2, _IN), (.12, 1, "linear"), (1, 1.12, "linear")],
                                                        "opacity": [(0, 0, _IN), (.1, 1, "hold")]}),
    "Tracking In": ("TRACKING IN", {"size": 8}, {"tracking": [(0, 60, _IN), (.3, 4, "linear"), (1, 12, "linear")], "opacity": [(0, 0, _IN), (.2, 1, "hold")]}),
    "Soft Focus": ("Soft Focus", {"size": 11, "bold": "da"}, {"blur": [(0, 14, _IN), (.2, 0, "hold")], "opacity": [(0, 0, _IN), (.15, 1, "hold")]}),
}
TRANS = (
    ("Dissolve", (("Blur Dissolve", "blurdissolve"), ("Cross Dissolve", "fade"), ("Dip To Black", "fadeblack"), ("Dip To White", "fadewhite"),
                  ("Fade Through Gray", "fadegrays"), ("Non-Additive Dissolve", "distance"), ("Pixel Dissolve", "dissolve"))),
    ("Iris", (("Circle Open", "circleopen"), ("Circle Close", "circleclose"), ("Square Iris", "rectcrop"))),
    ("Motion", (("Push Left", "slideleft"), ("Push Right", "slideright"), ("Push Up", "slideup"), ("Push Down", "slidedown"), ("Cover Left", "coverleft"),
                ("Cover Right", "coverright"), ("Reveal Left", "revealleft"), ("Reveal Right", "revealright"), ("Barn Door Horizontal", "horzopen"),
                ("Barn Door Vertical", "vertopen"), ("Squeeze Horizontal", "squeezeh"), ("Squeeze Vertical", "squeezev"))),
    ("Wipe", (("Edge Wipe Left", "wipeleft"), ("Edge Wipe Right", "wiperight"), ("Edge Wipe Up", "wipeup"), ("Edge Wipe Down", "wipedown"),
              ("Soft Wipe Left", "smoothleft"), ("Soft Wipe Right", "smoothright"), ("Soft Wipe Up", "smoothup"), ("Soft Wipe Down", "smoothdown"),
              ("Diagonal Left", "diagtl"), ("Diagonal Right", "diagbr"), ("Clock Wipe", "radial"))),
    ("Fusion Transitions", (("Whip Left", "whipleft"), ("Whip Right", "whipright"), ("Whip Up", "whipup"), ("Whip Down", "whipdown"), ("Zoom In", "zoomin"),
                            ("Zoom Through", "zoomthrough"), ("Digital Glitch", "glitch"), ("Horizontal Blur", "hblur"), ("Mosaic", "pixelize"),
                            ("Light Leak", "lightleak"), ("Invert Whip", "invertwhip"), ("Chroma Whip", "chromawhip"))),
)
TRANS_NAME = {k: n for _, rows in TRANS for n, k in rows}
# generator -> sursa lavfi, fără mărime și durată
GENERATORS = {"10 Step": "nullsrc,geq=lum='floor(X/W*10)/9*235':cb=128:cr=128", "EBU Color Bar": "pal75bars", "Four Color Gradient": "gradients=c0=0x3B5BDB:c1=0xE64B3D:c2=0xE8A33D:c3=0x3D7A5C:n=4:speed=0.01",
              "Grey Scale": "nullsrc,geq=lum='16+X/W*219':cb=128:cr=128", "SMPTE Color Bar": "smptehdbars", "Solid Color": "color=c=0x000000", "White": "color=c=0xFFFFFF",
              "Noise": "color=c=gray,noise=alls=90:allf=t+u"}
FILTERS = (("Resolve FX Blur", ("boxblur", "dblur", "blur", "pixelate")), ("Resolve FX Color", ("tint", "invert", "posterize", "color", "hue")),
           ("Resolve FX Generate", ("particles", "shape3d", "border", "blanking")), ("Resolve FX Light", ("glow", "halation", "vignette")),
           ("Resolve FX Refine", ("denoise", "sharpen")), ("Resolve FX Stylize", ("edges", "emboss", "mirror", "scanlines")),
           ("Resolve FX Texture", ("grain",)), ("Resolve FX Transform", ("shake", "lens", "transform")), ("Resolve FX Warp și Glitch", ("glitch", "chromatic")))
AUDIO = (("Fairlight FX", (("Noise Reduction (light)", "clean:light"), ("Noise Reduction (medium)", "clean:medium"), ("Noise Reduction (strong)", "clean:strong"),
                           ("Vocal Channel", "clean:voice"), ("Dialogue Processor", "clean:studio"), ("Voice Isolation", "isolate"))),)


def title_of(key: str, width: int, height: int) -> tuple[str, dict, dict]:
    """Textul, stilul și animația unui titlu, potrivite cadrului: pe vertical literele se micșorează, ca rândul să încapă."""
    text, style, anim = {**TITLES, **FUSION_TITLES}[key]
    k = min(1.0, width / height * 9 / 16) ** .6
    return text, {**style, **{q: round(style[q] * k, 3) for q in ("size", "bg_h") if q in style}}, anim


def tree() -> list[tuple[str, list[tuple[str, list]]]]:
    """[(rădăcina, [(categoria, [(secțiunea, [(nume, „fel|cheie”)])])])]."""
    from ..timeline import SFX_KINDS

    fx = [(g, [(FX_NAMES[k], f"fx|{k}") for k in ks]) for g, ks in FILTERS]
    return [
        ("Toolbox", [("Video Transitions", [(g, [(n, f"trans|{k}") for n, k in rows]) for g, rows in TRANS]),
                     ("Audio Transitions", [("Cross Fade", [("Cross Fade 0 dB", "afade|.5"), ("Cross Fade lung", "afade|1.5")])]),
                     ("Titles", [("Titles", [(n, f"title|{n}") for n in TITLES]), ("Fusion Titles", [(n, f"title|{n}") for n in FUSION_TITLES])]),
                     ("Generators", [("Generators", [(n, f"gen|{n}") for n in GENERATORS])]),
                     ("Effects", [("Effects", [("Adjustment Clip", "adjust|"), ("Fusion Composition", "fusion|")])])]),
        ("Resolve FX", [("Filters", fx)]),
        ("Audio FX", [("Fairlight FX", [(g, [(n, f"afx|{k}") for n, k in rows]) for g, rows in AUDIO])]),
        ("Sound Library", [("Sound Effects", [("Efecte sonore vedit", [(k.replace("_", " ").title(), f"sfx|{k}") for k in SFX_KINDS])])]),
    ]


@lru_cache(512)
def art(what: str, w: int = 54, h: int = 29) -> QPixmap:
    """Miniatura unui rând: spune ce face efectul, desenată de noi."""
    kind, _, key = what.partition("|")
    pm = QPixmap(w * 2, h * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(QColor("#101012" if kind == "title" else "#2b2b30"))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    a, b = QColor("#55555c"), QColor("#8b8b92")
    r = QRectF(17, 7, 20, 15)
    if kind == "title":
        text, st, _ = {**TITLES, **FUSION_TITLES}[key]
        f = QFont("Open Sans")
        f.setPixelSize(6 if len(text) > 9 else 8)
        f.setBold(st.get("bold") == "da")
        p.setFont(f)
        if st.get("bg_on") == "da":
            p.fillRect(QRectF(4, h * st.get("y", .5) - 5, w - 8, 10), QColor(st["bg_color"]))
        p.setPen(QColor("#ffffff"))
        al = {"left": Qt.AlignmentFlag.AlignLeft, "right": Qt.AlignmentFlag.AlignRight}.get(st.get("align"), Qt.AlignmentFlag.AlignHCenter)
        low = "Lower" in key
        p.drawText(QRectF(4, 0, w - 8, h - (3 if low else 0)), al | (Qt.AlignmentFlag.AlignBottom if low else Qt.AlignmentFlag.AlignVCenter), text.split("\n")[0][:14])
    elif kind == "gen":
        cols = {"EBU Color Bar": "#c0c0c0 #c0c000 #00c0c0 #00c000 #c000c0 #c00000 #0000c0 #000000", "SMPTE Color Bar": "#c0c0c0 #c0c000 #00c0c0 #00c000 #c000c0 #c00000 #0000c0",
                "10 Step": " ".join(f"#{v:02x}{v:02x}{v:02x}" for v in range(0, 256, 28)), "Solid Color": "#000000", "White": "#ffffff", "Noise": "#777777 #999999 #666666 #aaaaaa #888888 #5f5f5f"}.get(key)
        if cols:
            cs = cols.split()
            for i, c in enumerate(cs):
                p.fillRect(QRectF(i * w / len(cs), 0, w / len(cs) + 1, h), QColor(c))
        else:
            g = QLinearGradient(0, 0, w, h if key.startswith("Four") else 0)
            for i, c in enumerate(("#3B5BDB", "#E64B3D", "#E8A33D", "#3D7A5C") if key.startswith("Four") else ("#000000", "#ffffff")):
                g.setColorAt(i / (3 if key.startswith("Four") else 1), QColor(c))
            p.fillRect(QRectF(0, 0, w, h), g)
    elif kind == "trans":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(a)
        p.drawRect(r)
        p.setBrush(b)
        c = r.center()
        if key in ("circleopen", "circleclose"):
            p.drawEllipse(c, 6, 6)
        elif key == "rectcrop":
            p.drawRect(QRectF(c.x() - 5, c.y() - 4, 10, 8))
        elif key == "radial":
            p.drawPie(r, 0, 270 * 16)
        elif key.startswith("diag"):
            p.drawPolygon(QPolygonF([r.topLeft(), r.topRight(), r.bottomLeft()] if key == "diagtl" else [r.topRight(), r.bottomRight(), r.bottomLeft()]))
        elif key in ("horzopen", "vertopen", "squeezeh", "squeezev"):
            v = key in ("horzopen", "squeezeh")
            p.drawRect(QRectF(r.left(), c.y() - 3, r.width(), 6) if v else QRectF(c.x() - 4, r.top(), 8, r.height()))
        elif any(d in key for d in ("left", "right", "up", "down")):
            dx = -1 if "left" in key else 1 if "right" in key else 0
            dy = -1 if "up" in key else 1 if "down" in key else 0
            p.drawRect(QRectF(c.x() if dx < 0 else r.left(), c.y() if dy < 0 else r.top(), r.width() / (2 if dx else 1), r.height() / (2 if dy else 1)))
            p.setPen(QPen(QColor("#e6e6ea"), 1.4))
            p.drawLine(QPointF(c.x() - 6 * dx, c.y() - 5 * dy), QPointF(c.x() + 6 * dx, c.y() + 5 * dy))
            tip = QPointF(c.x() + 6 * dx, c.y() + 5 * dy)
            for s in (-1, 1):
                p.drawLine(tip, QPointF(tip.x() - 3 * dx + 3 * s * dy, tip.y() - 3 * dy + 3 * s * dx))
        else:
            g = QLinearGradient(r.topLeft(), r.topRight())
            mid = {"fadeblack": "#000000", "fadewhite": "#ffffff", "glitch": "#c454c8", "lightleak": "#e8a33d"}.get(key)
            g.setColorAt(0, a)
            if mid:
                g.setColorAt(.5, QColor(mid))
            g.setColorAt(1, QColor("#c9c9cd"))
            p.setBrush(g)
            p.drawRect(r)
    else:
        n = {"afade": "curves", "afx": "fairlight", "sfx": "speaker", "fusion": "fusion"}.get(kind) or \
            {"blur": "blur", "boxblur": "blur", "dblur": "blur", "pixelate": "match", "glow": "hdr", "vignette": "window", "tint": "color", "transform": "sizing", "lens": "circle"}.get(key, "effects")
        p.drawPixmap(QPointF(w / 2 - 9, h / 2 - 9), pixmap(n, "#a9a9b0", 18, 2.0, "#2b2b30"))
    p.end()
    return pm


def mime(what: str) -> QMimeData:
    m = QMimeData()
    m.setData(EFFECT, what.encode())
    return m


class Row(QWidget):
    """Un efect din listă: se trage pe timeline sau se pune cu dublu-clic."""

    def __init__(self, name, what, lib):
        super().__init__()
        self.name, self.what, self.lib, self._at = name, what, lib, None
        self.setFixedHeight(31)
        self.scrub = None                                      # titlurile: cât de departe pe rând e cursorul, 0..1
        if what.startswith("title|"):
            self.setMouseTracking(True)
        else:
            self.setToolTip(f"{name}: trage-l pe timeline sau dublu-clic")

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        on = self.lib.sel is self
        p.setPen(QPen(QColor("#e6e6ea" if on else "#101012"), 1))
        p.setBrush(QColor("#26262b"))
        p.drawRoundedRect(r, 3, 3)
        p.drawPixmap(QPointF(1, 1), art(self.what))
        p.fillRect(QRectF(55, 1, 1, 29), QColor("#101012"))
        if self.what == "trans|fade":                          # cea pusă de Ctrl+T
            p.fillRect(QRectF(3, 4, 3, 10), QColor(T.RED))
        p.setPen(QColor("#dcdce0" if on or self.underMouse() else "#9c9ca2"))
        p.drawText(QRectF(68, 0, self.width() - 90, 31), Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(self.name, Qt.TextElideMode.ElideRight, self.width() - 92))
        if self.scrub is not None:
            x = 1 + self.scrub * (self.width() - 3)
            p.fillRect(QRectF(x, 1, 1.5, 29), QColor(T.RED))
        if self.what in self.lib.fav:
            p.setPen(QColor(T.AMBER))
            p.drawText(QRectF(self.width() - 20, 0, 14, 31), Qt.AlignmentFlag.AlignCenter, "★")

    def _hover(self, x):
        self.scrub = None if x is None else min(max(x / max(self.width() - 1, 1), 0), 1)
        self.lib.hover.emit(self.what if x is not None else "", self.scrub or 0.0)
        self.update()

    def enterEvent(self, e):  # noqa: N802
        if self.what.startswith("title|"):
            self._hover(e.position().x())
        self.update()

    def leaveEvent(self, _):  # noqa: N802
        if self.scrub is not None:
            self._hover(None)
        self.update()

    hideEvent = leaveEvent  # noqa: N815

    def mousePressEvent(self, e):  # noqa: N802
        old, self.lib.sel = self.lib.sel, self
        for w in (old, self):
            if w:
                w.update()
        self._at = e.position() if e.button() == Qt.MouseButton.LeftButton else None

    def mouseMoveEvent(self, e):  # noqa: N802
        if self._at is not None and (e.position() - self._at).manhattanLength() > 6:
            self._at = None
            self.leaveEvent(None)
            d = QDrag(self)
            d.setMimeData(mime(self.what))
            d.setPixmap(art(self.what))
            d.exec(Qt.DropAction.CopyAction)
        elif self.what.startswith("title|"):
            self._hover(e.position().x())

    def mouseDoubleClickEvent(self, _):  # noqa: N802
        self.lib.use.emit(self.what)

    def contextMenuEvent(self, e):  # noqa: N802
        m = QMenu(self)
        a, b = m.addAction("Add to Timeline"), m.addAction("Remove from Favorites" if self.what in self.lib.fav else "Add to Favorites")
        r = m.exec(e.globalPos())
        if r is a:
            self.lib.use.emit(self.what)
        elif r is b:
            self.lib.favorite(self.what)


class Effects(QWidget):
    """Panoul Effects de sub Media Pool: arborele de categorii și lista."""
    use = Signal(str)
    hover = Signal(str, float)      # titlul de sub cursor și locul pe rând, 0..1; "" când a plecat

    def __init__(self, only=None):
        super().__init__(objectName="panel")
        self.sel, self.where = None, None
        self.fav = [x for x in (QSettings("vedit", "app").value("effects_fav") or "").split("\n") if x]
        self.data = [(r, c) for r, c in tree() if not only or r in only]
        self.names = {w: n for _, cats in self.data for _, secs in cats for _, rows in secs for n, w in rows}
        self.search = QLineEdit(placeholderText="Search", clearButtonEnabled=True)
        self.search.setFixedSize(130, 20)
        self.search.textChanged.connect(self.fill)
        self.tree = QTreeWidget(headerHidden=True, indentation=14, objectName="fxtree")
        self.tree.setMinimumWidth(110)
        self.tree.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        first = None
        for root, cats in self.data:
            it = QTreeWidgetItem([root])
            self.tree.addTopLevelItem(it)
            for name, _ in cats:
                ch = QTreeWidgetItem([name])
                it.addChild(ch)
                first = first or ch
            it.setExpanded(True)
        self.tree.addTopLevelItem(QTreeWidgetItem(["Favorites"]))
        self.tree.currentItemChanged.connect(lambda *_: self.fill())
        self.area = QScrollArea(widgetResizable=True)
        split = QSplitter()
        split.setHandleWidth(1)
        split.addWidget(self.tree)
        split.addWidget(self.area)
        split.setSizes([150, 300])
        split.setStretchFactor(1, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(head("Effects", self.search))
        lay.addWidget(split, 1)
        self.tree.setCurrentItem(first)

    def favorite(self, what):
        self.fav = [x for x in self.fav if x != what] if what in self.fav else [*self.fav, what]
        QSettings("vedit", "app").setValue("effects_fav", "\n".join(self.fav))
        self.fill()

    def show_category(self, name: str):
        for it in self.tree.findItems(name, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive):
            self.tree.setCurrentItem(it)

    def _sections(self):
        q = self.search.text().strip().lower()
        if q:
            return [(cat, rows) for _, cats in self.data for cat, secs in cats if (rows := [(n, w) for _, rs in secs for n, w in rs if q in n.lower()])]
        it = self.tree.currentItem()
        name, par = (it.text(0), it.parent()) if it else ("", None)
        if name == "Favorites":
            return [("Favorites", [(self.names[w], w) for w in self.fav if w in self.names])]
        if par is None:
            return [s for r, cats in self.data if r == name for _, secs in cats for s in secs]
        return next((secs for r, cats in self.data if r == par.text(0) for c, secs in cats if c == name), [])

    def fill(self, *_):
        self.sel = None
        self.hover.emit("", 0.0)
        w = QWidget(objectName="panel")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 6, 10, 10)
        lay.setSpacing(6)
        for name, rows in self._sections():
            if not rows:
                lay.addWidget(QLabel("Clic dreapta pe un efect și alege Add to Favorites.", objectName="dim", wordWrap=True))
                continue
            box = QWidget()
            col = QVBoxLayout(box)
            col.setContentsMargins(0, 2, 0, 8)
            col.setSpacing(6)
            for n, what in rows:
                col.addWidget(Row(n, what, self))
            b = QToolButton(text=name, objectName="section", checkable=True, checked=True)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            arrow = tool("up", "", 12)
            line = QWidget(objectName="sectline")
            row = QHBoxLayout(line)
            row.setContentsMargins(0, 2, 0, 2)
            row.addWidget(b)
            row.addStretch()
            row.addWidget(arrow)

            def flip(_=False, box=box, arrow=arrow):
                box.setVisible(box.isHidden())
                arrow.setIcon(icon("chevron" if box.isHidden() else "up", 12))

            b.clicked.connect(flip)
            arrow.clicked.connect(flip)
            lay.addWidget(line)
            lay.addWidget(box)
        lay.addStretch()
        self.area.setWidget(w)
