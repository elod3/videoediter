"""Viewerul: imaginea trece pe placa video prin treptele de culoare ale clipului (LUT-uri din vedit/grade.py)."""
from __future__ import annotations

import ctypes
import time

import numpy as np
from OpenGL import GL
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF, QSurfaceFormat
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from .. import grade
from ..xform import corners

VERT = """#version 330 core
in vec2 pos; out vec2 uv;
uniform vec4 rect;   // x0 y0 x1 y1 în -1..1
void main(){ uv = pos; gl_Position = vec4(mix(rect.xy, rect.zw, pos), 0., 1.); }"""

# fereastra: aceeași formulă ca grade.window
STAGE = """#version 330 core
in vec2 uv; out vec4 o;
uniform sampler2D img; uniform sampler3D lut; uniform float n;
uniform vec2 size; uniform int shape; uniform vec4 w; uniform vec2 rs;
uniform int inv; uniform float gain; uniform int show;
float sm(float a, float b, float x){ if(b-a<1e-6) return x>=b?1.:0.; float t=clamp((x-a)/(b-a),0.,1.); return t*t*(3.-2.*t); }
float win(vec2 p){
  if(shape==0) return 1.;
  vec2 q=(p-w.xy)*size/min(size.x,size.y); float c=cos(rs.x), s=sin(rs.x);
  vec2 r=vec2(q.x*c+q.y*s, -q.x*s+q.y*c);
  if(shape==3) return 1.-sm(-w.w*(.5+rs.y), w.w*(.5+rs.y), r.y);
  r=abs(r)/w.zw; float d = shape==1 ? length(r) : max(r.x,r.y);
  return 1.-sm(1., 1.+rs.y, d);
}
void main(){
  vec3 c=texture(img,uv).rgb;
  vec4 g=texture(lut,(clamp(c,0.,1.)*(n-1.)+.5)/n);
  float k=g.a*win(uv); if(inv==1) k=1.-k; k*=gain;
  if(show==3) o=vec4(g.rgb,k);
  else if(show==1) o=vec4(mix(vec3(.42),c,k),1.);
  else if(show==2) o=vec4(vec3(k),1.);
  else o=vec4(mix(c,g.rgb,k),1.);
}"""

# paleta Blur: gaussian pe o direcție, cu raza fiecărui canal; apoi imaginea + k·(încețoșata - imaginea)
SOFT = """#version 330 core
in vec2 uv; out vec4 o;
uniform sampler2D img; uniform vec2 dir; uniform vec3 sig;
void main(){
  vec4 c=texture(img,uv); float m=max(sig.r,max(sig.g,sig.b));
  if(m<.02){ o=c; return; }
  float R=min(ceil(m*3.),40.), d=m*3./R; vec3 a=c.rgb, w=vec3(1.), s=max(sig,vec3(.02));
  for(float i=1.; i<=R; i+=1.){ vec3 k=exp(-.5*pow(vec3(i*d)/s,vec3(2.)));
    a+=k*(texture(img,uv+dir*i*d).rgb+texture(img,uv-dir*i*d).rgb); w+=2.*k; }
  o=vec4(a/w,c.a);
}"""
JOIN = """#version 330 core
in vec2 uv; out vec4 o;
uniform sampler2D img; uniform sampler2D soft; uniform vec3 amt; uniform int show; uniform int last;
void main(){ vec4 a=texture(img,uv), b=texture(soft,uv);
  if(last==0){ o=vec4(clamp(a.rgb+amt*(b.rgb-a.rgb),0.,1.),a.a); return; }
  if(show==1) o=vec4(mix(vec3(.42),a.rgb,b.a),1.); else if(show==2) o=vec4(vec3(b.a),1.); else o=vec4(mix(a.rgb,b.rgb,b.a),1.);
}"""

SHOW = """#version 330 core
in vec2 uv; out vec4 o;
uniform sampler2D img; uniform sampler2D over; uniform int hasOver; uniform int flip;
void main(){ vec2 p=flip==1?vec2(uv.x,1.-uv.y):uv; vec3 c=texture(img,p).rgb;
  if(hasOver==1){ vec4 v=texture(over,p); c=mix(c,v.rgb,v.a); } o=vec4(c,1.); }"""


def surface_format() -> QSurfaceFormat:
    f = QSurfaceFormat()
    f.setVersion(3, 3)
    f.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)   # macOS dă OpenGL modern doar pe Core
    f.setSwapInterval(1)
    return f


class Viewer(QOpenGLWidget):
    graded = Signal(object)                 # imaginea finală (H, W, 3) uint8, pentru scopes și gallery
    window_edited = Signal(dict, bool)      # parametrii ferestrei mutate cu mouse-ul; True la eliberare
    picked = Signal(float, float)           # pipeta: poziția în cadru, 0..1
    pressed = Signal()
    box_edited = Signal(dict, bool)         # transformarea sau titlul mutat cu mouse-ul: {cale: valoare}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(160, 90)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.fr = None
        self.stages: list[tuple[np.ndarray, dict]] = []
        self.exact: np.ndarray | None = None
        self.peek: np.ndarray | None = None      # titlul de sub cursor, din bibliotecă
        self.show_key = 0            # 0 imaginea, 1 zona aleasă, 2 cheia alb-negru
        self.key_stage = -1
        self.bypass = False
        self.wipe: np.ndarray | None = None
        self.box: dict | None = None        # ce are mânere în cadru: {"kind": "xf" / "txt", "v": valorile, "size": (W, H), "ext": (w, h)}
        self._grab = None
        self.badge = ""
        self.window_params: dict | None = None
        self.picking = False
        self.want_scopes = True
        self._dirty = self._lutdirty = True
        self._tex: dict[str, int] = {}
        self._luts: list[int] = []
        self._drag = None
        self.gl_error = ""
        self._read_at, self._later = 0.0, QTimer(self, singleShot=True, interval=50)
        self._later.timeout.connect(self.update)

    # ---------- date ----------
    def set_frame(self, f):
        self.fr, self.exact, self._dirty = f, None, True
        self.update()

    def set_exact(self, img):
        self.exact, self._dirty = img, True
        self.update()

    def set_peek(self, img):
        """O imagine peste tot, cât stă cursorul pe un titlu din bibliotecă; None = înapoi la montaj."""
        if img is None and self.peek is None:
            return
        self.peek, self._dirty = img, True
        self.update()

    def set_stages(self, stages):
        if [id(a) for a, _ in stages] != [id(a) for a, _ in self.stages]:       # o fereastră care se mișcă nu schimbă LUT-ul
            self._lutdirty = True
        self.stages = stages
        self.update()

    # ---------- OpenGL ----------
    def _program(self, frag):
        def sh(kind, src):
            s = GL.glCreateShader(kind)
            GL.glShaderSource(s, src)
            GL.glCompileShader(s)
            if not GL.glGetShaderiv(s, GL.GL_COMPILE_STATUS):
                raise RuntimeError(GL.glGetShaderInfoLog(s).decode(errors="replace"))
            return s

        p = GL.glCreateProgram()
        for s in (sh(GL.GL_VERTEX_SHADER, VERT), sh(GL.GL_FRAGMENT_SHADER, frag)):
            GL.glAttachShader(p, s)
        GL.glBindAttribLocation(p, 0, "pos")
        GL.glLinkProgram(p)
        if not GL.glGetProgramiv(p, GL.GL_LINK_STATUS):
            raise RuntimeError(GL.glGetProgramInfoLog(p).decode(errors="replace"))
        return p

    def initializeGL(self):  # noqa: N802
        try:
            self.p_stage, self.p_show, self.p_soft, self.p_join = (self._program(x) for x in (STAGE, SHOW, SOFT, JOIN))
        except Exception as e:  # noqa: BLE001 - fără OpenGL 3.3 aplicația trebuie să spună de ce, nu să cadă
            self.gl_error = f"Placa video nu are OpenGL 3.3: {e}"
            return
        self.vao = GL.glGenVertexArrays(1)
        GL.glBindVertexArray(self.vao)
        vbo = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, vbo)
        q = np.array([0, 0, 1, 0, 0, 1, 1, 1], np.float32)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, q.nbytes, q, GL.GL_STATIC_DRAW)
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, False, 0, ctypes.c_void_p(0))
        self.fbo = GL.glGenFramebuffers(1)
        self._tex, self._luts, self._dirty, self._lutdirty = {}, [], True, True
        self._size = None

    def _upload(self, name, img):
        if name not in self._tex:
            self._tex[name] = int(GL.glGenTextures(1))
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._tex[name])
        for k, v in ((GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR), (GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR),
                     (GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE), (GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)):
            GL.glTexParameteri(GL.GL_TEXTURE_2D, k, v)
        fmt = GL.GL_RGBA if img.shape[2] == 4 else GL.GL_RGB
        GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA8 if fmt == GL.GL_RGBA else GL.GL_RGB8, img.shape[1], img.shape[0],
                        0, fmt, GL.GL_UNSIGNED_BYTE, np.ascontiguousarray(img))

    def _upload_luts(self):
        while len(self._luts) < len(self.stages):
            self._luts.append(int(GL.glGenTextures(1)))
        GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
        for tex, (lut, _) in zip(self._luts, self.stages):
            GL.glBindTexture(GL.GL_TEXTURE_3D, tex)
            for k, v in ((GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR), (GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR),
                         (GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE), (GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE),
                         (GL.GL_TEXTURE_WRAP_R, GL.GL_CLAMP_TO_EDGE)):
                GL.glTexParameteri(GL.GL_TEXTURE_3D, k, v)
            n = lut.shape[0]
            GL.glTexImage3D(GL.GL_TEXTURE_3D, 0, GL.GL_RGBA16F, n, n, n, 0, GL.GL_RGBA, GL.GL_FLOAT, np.ascontiguousarray(lut))
        self._lutdirty = False

    def _target(self, name, W, H):
        if name not in self._tex:
            self._tex[name] = int(GL.glGenTextures(1))
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._tex[name])
        for k, v in ((GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR), (GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR),
                     (GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE), (GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)):
            GL.glTexParameteri(GL.GL_TEXTURE_2D, k, v)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA16F, W, H, 0, GL.GL_RGBA, GL.GL_FLOAT, None)

    def image_rect(self) -> QRectF:
        img = self.exact if self.exact is not None else self.fr.base if self.fr else None
        a = img.shape[1] / img.shape[0] if img is not None else 16 / 9
        w, h = self.width(), self.height()
        iw, ih = (w, w / a) if w / a <= h else (h * a, h)
        return QRectF((w - iw) / 2, (h - ih) / 2, iw, ih)

    def _u(self, prog, name):
        return GL.glGetUniformLocation(prog, name)

    def paintGL(self):  # noqa: N802
        if self.gl_error:
            p = QPainter(self)
            p.setPen(QColor("#d0d0d4"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.gl_error)
            p.end()
            return
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glDisable(GL.GL_SCISSOR_TEST)
        GL.glBindVertexArray(self.vao)
        still = self.peek if self.peek is not None else self.exact
        img = still if still is not None else self.fr.base if self.fr else None
        final = "img"
        if img is not None:
            if self._dirty:
                self._upload("img", img)
                if still is None and self.fr.over is not None:
                    self._upload("over", self.fr.over)
            if self._lutdirty:
                self._upload_luts()
            if still is None and not self.bypass and not self.fr.graded:
                final = self._run(img.shape[1], img.shape[0])
            if self.want_scopes and self.peek is None:                     # citirea înapoi de pe placă e scumpă: cel mult de ~20 de ori pe secundă
                now = time.monotonic()
                if now - self._read_at > 0.045:
                    self._read(final, img)
                    self._read_at = time.monotonic()
                elif not self._later.isActive():
                    self._later.start()
            self._dirty = False
        dpr = self.devicePixelRatioF()
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.defaultFramebufferObject())
        GL.glViewport(0, 0, int(self.width() * dpr), int(self.height() * dpr))
        GL.glClearColor(0.129, 0.129, 0.149, 1)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        if img is not None:
            r, w, h = self.image_rect(), self.width(), self.height()
            GL.glUseProgram(self.p_show)
            GL.glUniform4f(self._u(self.p_show, "rect"), 2 * r.left() / w - 1, 1 - 2 * r.bottom() / h,
                           2 * r.right() / w - 1, 1 - 2 * r.top() / h)
            over = still is None and self.fr.over is not None and not self.show_key
            GL.glUniform1i(self._u(self.p_show, "hasOver"), int(over))
            GL.glUniform1i(self._u(self.p_show, "flip"), 1)
            self._bind(self.p_show, "img", 0, GL.GL_TEXTURE_2D, self._tex[final])
            if over:
                self._bind(self.p_show, "over", 1, GL.GL_TEXTURE_2D, self._tex["over"])
            GL.glDrawArrays(GL.GL_TRIANGLE_STRIP, 0, 4)
        GL.glUseProgram(0)
        GL.glBindVertexArray(0)
        GL.glActiveTexture(GL.GL_TEXTURE0)
        if self.peek is None:
            self._hud()

    def _bind(self, prog, name, unit, kind, tex):
        GL.glActiveTexture(GL.GL_TEXTURE0 + unit)
        GL.glBindTexture(kind, tex)
        GL.glUniform1i(self._u(prog, name), unit)

    def _run(self, W, H):
        """Treptele de culoare, dintr-o textură în alta. Rândul 0 al texturii e sus, ca în numpy."""
        src, prog = "img", self.p_stage
        if self._size != (W, H):
            self._target("a", W, H)
            for k in "bcde":
                self._target(k, W, H)
            self._size = (W, H)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.fbo)
        GL.glViewport(0, 0, W, H)
        GL.glUseProgram(prog)
        GL.glUniform4f(self._u(prog, "rect"), -1, -1, 1, 1)
        for i, (lut, p) in enumerate(self.stages):
            show = self.show_key if i == self.key_stage else 0
            dst = "b" if src == "a" else "a"
            GL.glUseProgram(prog)
            GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, self._tex["c" if grade.spatial(p) else dst], 0)
            v = lambda k: float(grade.val(p, k))  # noqa: B023, E731
            GL.glUniform1f(self._u(prog, "n"), lut.shape[0])
            GL.glUniform2f(self._u(prog, "size"), W, H)
            GL.glUniform1i(self._u(prog, "shape"), grade.WINDOWS.index(grade.val(p, "w_shape")))
            GL.glUniform4f(self._u(prog, "w"), v("w_x"), v("w_y"), v("w_w"), v("w_h"))
            GL.glUniform2f(self._u(prog, "rs"), np.deg2rad(v("w_rot")), v("w_soft"))
            GL.glUniform1i(self._u(prog, "inv"), int(v("inv")))
            GL.glUniform1f(self._u(prog, "gain"), v("key"))
            ops = grade.spatial(p)
            GL.glUniform1i(self._u(prog, "show"), 3 if ops else show)
            self._bind(prog, "img", 0, GL.GL_TEXTURE_2D, self._tex[src])
            self._bind(prog, "lut", 1, GL.GL_TEXTURE_3D, self._luts[i])
            GL.glDrawArrays(GL.GL_TRIANGLE_STRIP, 0, 4)
            if ops:
                self._soft(ops, src, dst, show, W, H)
            src = dst
            if show:
                break
        return src

    def _pass(self, prog, to, **tex):
        """O trecere: texturile date, un dreptunghi plin, rezultatul în textura `to`."""
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, self._tex[to], 0)
        for k, (name, t) in enumerate(tex.items()):
            self._bind(prog, name, k, GL.GL_TEXTURE_2D, self._tex[t])
        GL.glDrawArrays(GL.GL_TRIANGLE_STRIP, 0, 4)

    def _soft(self, ops, src, dst, show, W, H):
        """Paleta Blur a unui nod: „c” are imaginea nodului și, în alfa, cheia lui; rezultatul se amestecă peste `src`."""
        m, now, other = min(W, H), "c", "f"
        if "f" not in self._tex or getattr(self, "_fsize", None) != (W, H):
            self._target("f", W, H)
            self._fsize = (W, H)
        for h, v, k in ops:
            GL.glUseProgram(self.p_soft)
            GL.glUniform4f(self._u(self.p_soft, "rect"), -1, -1, 1, 1)
            for sig, d, a, b in ((h, (1 / W, 0), now, "d"), (v, (0, 1 / H), "d", "e")):
                GL.glUniform3f(self._u(self.p_soft, "sig"), *(x * m for x in sig))
                GL.glUniform2f(self._u(self.p_soft, "dir"), *d)
                self._pass(self.p_soft, b, img=a)
            GL.glUseProgram(self.p_join)
            GL.glUniform4f(self._u(self.p_join, "rect"), -1, -1, 1, 1)
            GL.glUniform1i(self._u(self.p_join, "last"), 0)
            GL.glUniform3f(self._u(self.p_join, "amt"), *k)
            self._pass(self.p_join, other, img=now, soft="e")
            now, other = other, now
        GL.glUniform1i(self._u(self.p_join, "last"), 1)
        GL.glUniform1i(self._u(self.p_join, "show"), show)
        self._pass(self.p_join, dst, img=src, soft=now)

    def _read(self, name, img):
        if name == "img":
            self.graded.emit(img)
            return
        H, W = img.shape[:2]
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.fbo)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, self._tex[name], 0)
        GL.glPixelStorei(GL.GL_PACK_ALIGNMENT, 1)
        raw = GL.glReadPixels(0, 0, W, H, GL.GL_RGB, GL.GL_UNSIGNED_BYTE)
        self.graded.emit(np.frombuffer(raw, np.uint8).reshape(H, W, 3))

    # ---------- desenul de deasupra ----------
    def _hud(self):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.image_rect()
        if self.wipe is not None:
            from .widgets import to_image

            cut = QRectF(r.left(), r.top(), r.width() / 2, r.height())
            h, w = self.wipe.shape[:2]
            p.drawImage(cut, to_image(self.wipe), QRectF(0, 0, w / 2, h))
            p.setPen(QPen(QColor("#e8e8ea"), 1))
            p.drawLine(QPointF(cut.right(), r.top()), QPointF(cut.right(), r.bottom()))
        if self.badge:
            f = QFont(self.font())
            f.setPixelSize(11)
            p.setFont(f)
            p.setPen(QColor("#c9c9ce"))
            p.drawText(self.rect().adjusted(8, 6, -8, -6), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, self.badge)
        if self.window_params and grade.val(self.window_params, "w_shape") != "none":
            self._draw_window(p, r)
        if self.box:
            self._draw_box(p, r)
        p.end()

    # ---------- mânerele de transformare (pagina Edit) ----------
    def _box_points(self, r):
        """(colțurile în ordine, centrul, mânerul de rotație), în puncte de widget."""
        b = self.box
        v, (W, H) = b["v"], b["size"]
        at = lambda x, y: QPointF(r.left() + x / W * r.width(), r.top() + y / H * r.height())  # noqa: E731
        if b["kind"] == "xf":
            c = corners(v, W, H)
            pts = [at(*c[0]), at(*c[1]), at(*c[3]), at(*c[2])]
            mid = at(W / 2 + (v["anchor_x"] + v["pos_x"]) * W, H / 2 + (v["anchor_y"] + v["pos_y"]) * H)
        else:
            w, h = b["ext"][0] * v["zoom_x"], b["ext"][1] * v["zoom_y"]
            ox = {"left": 0, "right": -w}.get(v["align"], -w / 2)
            oy = {"top": 0, "bottom": -h}.get(v["anchor"], -h / 2)
            a = np.deg2rad(v["rotate"])
            cx, cy = v["x"] * W, v["y"] * H
            pts = [at(cx + x * np.cos(a) - y * np.sin(a), cy + x * np.sin(a) + y * np.cos(a)) for x, y in ((ox, oy), (ox + w, oy), (ox + w, oy + h), (ox, oy + h))]
            mid = at(cx, cy)
        top = (pts[0] + pts[1]) / 2
        d = pts[0] - pts[3]
        n = max(np.hypot(d.x(), d.y()), 1)
        return pts, mid, top + d * (22 / n)

    def _draw_box(self, p, r):
        pts, mid, rot = self._box_points(r)
        for pen in (QPen(QColor(0, 0, 0, 130), 3), QPen(QColor("#ffffff"), 1.2)):
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolygon(QPolygonF(pts))
            p.drawLine((pts[0] + pts[1]) / 2, rot)
        p.setPen(QPen(QColor("#2f6df0"), 1.6))
        p.setBrush(QColor("#ffffff"))
        for q in pts:
            p.drawRect(QRectF(q.x() - 4, q.y() - 4, 8, 8))
        p.drawEllipse(rot, 4.5, 4.5)
        p.setPen(QPen(QColor("#e64b3d"), 1.6))
        p.drawEllipse(mid, 3.5, 3.5)

    def _box_hit(self, q):
        pts, _, rot = self._box_points(self.image_rect())
        near = lambda a: np.hypot(a.x() - q.x(), a.y() - q.y()) < 10  # noqa: E731
        return "rot" if near(rot) else "zoom" if any(near(a) for a in pts) else "move" if QPolygonF(pts).containsPoint(q, Qt.FillRule.WindingFill) else ""

    def _box_edit(self, q):
        mode, q0, v = self._grab
        r, b = self.image_rect(), self.box
        _, mid, _ = self._box_points(r) if mode == "move" else (0, self._mid, 0)
        x, y = (("xf.pos_x", "xf.pos_y") if b["kind"] == "xf" else ("txt.x", "txt.y"))
        pre = x[:x.index(".") + 1]
        if mode == "move":
            d = q - q0
            nx, ny = v[x[len(pre):]] + d.x() / r.width(), v[y[len(pre):]] + d.y() / r.height()
            home = (0.0, 0.0) if b["kind"] == "xf" else (.5, .5)            # se lipește de mijlocul cadrului
            nx = home[0] if abs(nx - home[0]) * r.width() < 6 else nx
            ny = home[1] if abs(ny - home[1]) * r.height() < 6 else ny
            return {x: round(nx, 5), y: round(ny, 5)}
        a, c = q0 - mid, q - mid
        if mode == "rot":
            t = np.rad2deg(np.arctan2(c.y(), c.x()) - np.arctan2(a.y(), a.x())) + v["rotate"]
            t = (t + 180) % 360 - 180
            return {pre + "rotate": round(0.0 if abs(t) < 1.5 else float(t), 2)}
        k = np.hypot(c.x(), c.y()) / max(np.hypot(a.x(), a.y()), 4)
        return {pre + z: round(float(min(max(v[z] * k, .02), 10)), 4) for z in ("zoom_x", "zoom_y")}

    def _handles(self, r):
        """Mânerele ferestrei: albastre pentru mărime, roz pentru softness, cel de sus rotește. Puncte în widget."""
        v = lambda k: float(grade.val(self.window_params, k))  # noqa: E731
        m = min(r.width(), r.height())
        a, b, s, t = v("w_w") * m, v("w_h") * m, 1 + v("w_soft"), np.deg2rad(v("w_rot"))
        if grade.val(self.window_params, "w_shape") == "gradient":
            q = v("w_h") * (.5 + v("w_soft")) * m
            local = [("move", 0, 0), ("rot", max(40, m * .2), 0), ("soft", 0, -q), ("soft", 0, q)]
        else:
            local = [("move", 0, 0), ("rot", 0, -max(18, b * .47)), *(("wh", x * a, y * b) for x in (-1, 1) for y in (-1, 1)),
                     *(("w", x * a, 0) for x in (-1, 1)), *(("h", 0, y * b) for y in (-1, 1)),
                     *(("soft", x * a * s, 0) for x in (-1, 1)), *(("soft", 0, y * b * s) for y in (-1, 1))]
        ox, oy = r.left() + v("w_x") * r.width(), r.top() + v("w_y") * r.height()
        return [(k, QPointF(ox + x * np.cos(t) - y * np.sin(t), oy + x * np.sin(t) + y * np.cos(t))) for k, x, y in local]

    def _draw_window(self, p, r):
        v = lambda k: float(grade.val(self.window_params, k))  # noqa: E731
        m = min(r.width(), r.height())
        p.save()
        p.translate(r.left() + v("w_x") * r.width(), r.top() + v("w_y") * r.height())
        p.rotate(v("w_rot"))
        a, b, s = v("w_w") * m, v("w_h") * m, 1 + v("w_soft")
        shape = grade.val(self.window_params, "w_shape")
        dark = QPen(QColor(0, 0, 0, 120), 3)         # dublură închisă: conturul se vede și pe cer alb
        solid, soft, box = QPen(QColor("#ffffff"), 1.8), QPen(QColor(255, 255, 255, 190), 1), QPen(QColor(255, 255, 255, 110), 1)
        if shape == "gradient":
            k = v("w_h") * (0.5 + v("w_soft")) * m
            for y, pen in ((0, dark), (0, solid), (-k, soft), (k, soft)):
                p.setPen(pen)
                p.drawLine(QPointF(-m, y), QPointF(m, y))
        else:
            draw = p.drawEllipse if shape == "circle" else p.drawRect
            for k, pen in ((1, dark), (1, solid), (s, soft)):
                p.setPen(pen)
                draw(QRectF(-a * k, -b * k, 2 * a * k, 2 * b * k))
            if shape == "circle":
                p.setPen(box)
                p.drawRect(QRectF(-a, -b, 2 * a, 2 * b))
        p.restore()
        H = self._handles(r)
        p.setPen(QPen(QColor("#ffffff"), 1.2))
        p.drawLine(H[0][1], H[1][1])
        for kind, q in H:
            p.setBrush(QColor("#ffffff"))
            p.setPen(QPen(QColor({"soft": "#d63ad0", "move": "#111111"}.get(kind, "#2f6df0")), 1.8))
            p.drawEllipse(q, 4, 4)

    # ---------- mouse ----------
    def _pos(self, e):
        r, q = self.image_rect(), e.position()
        return (q.x() - r.left()) / max(r.width(), 1), (q.y() - r.top()) / max(r.height(), 1)

    def mousePressEvent(self, e):  # noqa: N802
        self.pressed.emit()
        x, y = self._pos(e)
        if self.picking:
            self.picked.emit(min(max(x, 0), 1), min(max(y, 0), 1))
            return
        if self.box and e.button() == Qt.MouseButton.LeftButton:
            mode = self._box_hit(e.position())
            if mode:
                self._mid = self._box_points(self.image_rect())[1]
                self._grab = (mode, e.position(), dict(self.box["v"]))
            return
        w = self.window_params
        if not w or grade.val(w, "w_shape") == "none":
            return
        q = e.position()
        d = [(np.hypot(*(h - q).toTuple()), i, k) for i, (k, h) in enumerate(self._handles(self.image_rect()))]
        near = min(d)
        mode = near[2] if near[0] < 10 else "move"
        if e.modifiers() & Qt.KeyboardModifier.AltModifier:
            mode = "rot"
        self._drag = (mode, x - float(grade.val(w, "w_x")), y - float(grade.val(w, "w_y")))

    def mouseMoveEvent(self, e):  # noqa: N802
        if self._grab:
            if self._grab[1] != e.position():
                self.box_edited.emit(self._box_edit(e.position()), False)
        elif self.box:
            S = Qt.CursorShape
            self.setCursor({"rot": S.CrossCursor, "zoom": S.SizeFDiagCursor, "move": S.SizeAllCursor}.get(self._box_hit(e.position()), S.ArrowCursor))
        if self._drag:
            self.window_edited.emit(self._edit(e), False)

    def mouseReleaseEvent(self, e):  # noqa: N802
        if self._grab:
            if (self._grab[1] - e.position()).manhattanLength() > 1:
                self.box_edited.emit(self._box_edit(e.position()), True)
            self._grab = None
        if self._drag:
            self.window_edited.emit(self._edit(e), True)
            self._drag = None

    def _edit(self, e):
        mode, ox, oy = self._drag
        x, y = self._pos(e)
        r, w = self.image_rect(), self.window_params
        m = min(r.width(), r.height())
        dx, dy = (x - float(grade.val(w, "w_x"))) * r.width() / m, (y - float(grade.val(w, "w_y"))) * r.height() / m
        if mode == "move":
            return {"w_x": round(x - ox, 4), "w_y": round(y - oy, 4)}
        v = lambda k: float(grade.val(w, k))  # noqa: E731
        lines = grade.val(w, "w_shape") == "gradient"
        if mode == "rot":                    # mânerul de rotație stă deasupra centrului (la gradient, în dreapta)
            a = float(np.rad2deg(np.arctan2(dy, dx))) + (0 if lines else 90)
            return {"w_rot": round((a + 180) % 360 - 180, 1)}
        a = np.deg2rad(v("w_rot"))
        u, t = abs(float(dx * np.cos(a) + dy * np.sin(a))), abs(float(-dx * np.sin(a) + dy * np.cos(a)))
        if mode == "soft":
            k = t / max(v("w_h"), .01) - .5 if lines else (u / v("w_w") if u / v("w_w") > t / v("w_h") else t / v("w_h")) - 1
            return {"w_soft": round(min(max(k, 0), 2), 4)}
        return {f"w_{k}": round(min(max(0.01, d), 3), 4) for k, d in (("w", u), ("h", t)) if k in mode}
