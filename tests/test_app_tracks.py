"""Pistele: trase în sus sau în jos se fac singure; fade din colțuri; titlurile apar la timpul lor; firele se desfac la clic."""
import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("OpenGL")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from vedit import photo
from vedit.timeline import Photo

from test_app import proj, qwait, wait_for, win  # noqa: F401


def spin(s):
    qwait(int(s * 1000))


@pytest.fixture(autouse=True)
def empty(win):  # noqa: F811
    """Fiecare test își pune clipurile; proiectul din `win` vine cu două."""
    win.p.s.timeline.clips = []
    win.p.save()
    win.changed()


def rows(tv):
    return {n: (y, h) for n, y, h in tv._tracks()}


def drag(tv, a, b):
    a, b = QPoint(*map(int, a)), QPoint(*map(int, b))
    QTest.mousePress(tv, Qt.MouseButton.LeftButton, pos=a)
    for k in range(1, 6):
        QTest.mouseMove(tv, a + (b - a) * k / 5)
        spin(.01)
    QTest.mouseRelease(tv, Qt.MouseButton.LeftButton, pos=b)
    spin(.05)


def mid(tv, kind, i, tr):
    r = next(r for k, c, r, t in tv._items() if k == kind and tv._id(k, c) == i and t[0] == tr)
    return r.center().x(), r.center().y()


def test_drag_up_makes_video_tracks_and_down_makes_audio_tracks(win):
    w, tv = win, win.tv
    w.do("append", aid="a0", src_in=0, src_out=1.5)
    w.do("append", aid="a0", src_in=0, src_out=1.5)
    b = w.do("place", aid="a0", at=.5, src_in=0, src_out=1)
    spin(.1)
    assert w.p.tl.broll[0].track == 2
    x, y = mid(tv, "broll", b, "V")
    drag(tv, (x, y), (x + 3, rows(tv)["V3"][0] + 8))
    assert w.p.tl.broll[0].track == 3 and w.p.tl.broll[0].start == .5       # drept în sus: rămâne la timpul lui
    x, y = mid(tv, "broll", b, "V")
    drag(tv, (x, y), (x, rows(tv)["V3"][0] - 6))
    assert w.p.tl.broll[0].track == 4 and "V4" in rows(tv)
    x, y = mid(tv, "broll", b, "V")
    drag(tv, (x, y), (x, rows(tv)["V2"][0] + 8))
    assert w.p.tl.broll[0].track == 2 and "V4" not in rows(tv)
    # sunetul clipului de pe A1 în jos: pistă nouă
    c = w.p.tl.clips[0].id
    x, y = mid(tv, "clip", c, "A")
    drag(tv, (x, y + 12), (x, rows(tv)["A1"][0] + rows(tv)["A1"][1] + 8))
    u = w.p.tl.audio[0]
    assert (u.start, u.duration, u.track) == (0, 1.5, 5) and w.p.tl.clips[0].volume_db <= -90
    assert "A5" in w.mixer.strips and tv.tags["A5"] == ("A2", "Audio 2") and w.sel == ("audio", u.id)
    # încă una dedesubt, apoi tăiată cu Ctrl+B
    c = w.p.tl.clips[1].id
    x, y = mid(tv, "clip", c, "A")
    last = rows(tv)["A5"]
    drag(tv, (x, y + 12), (x, last[0] + last[1] + 8))
    assert [a.track for a in w.p.tl.audio] == [5, 6]
    w.player.seek(2.2)
    w.split()
    assert len(w.p.tl.audio) == 3 and len(w.p.tl.clips) == 2
    w._history("undo"), w._history("undo"), w._history("undo")
    assert not w.p.tl.audio and w.p.tl.clips[0].volume_db == 0


def test_titles_move_between_tracks_and_go_under(win):
    w, tv = win, win.tv
    w.do("append", aid="a0", src_in=0, src_out=2)
    t = w.do("title_add", at=.5, name="Text+", text="Sub", style={"size": 40.0}, dur=1)
    spin(.1)
    x, y = mid(tv, "title", t, "V")
    drag(tv, (x, y), (x, rows(tv)["V2"][0] + 10))
    assert w.p.tl.texts[0].track == 2
    from vedit.app.media import Composer
    q = Composer(w.lib)
    see = lambda: q.frame(w.p.tl, w.p.tl.starts(), 1.0).over  # noqa: E731
    clean = see()
    assert clean[..., 3].any()
    w.do("place", aid="a0", at=0, src_in=0, src_out=2, track=3)                 # un clip plin peste titlu îl acoperă
    wait_for(lambda: not w.lib.pending)
    hid = see()
    assert hid[..., 3].min() == 255 and list(w.p.tl.under()) == [2]
    img = _jpg(w, 1.0)
    d = np.abs(img[::3, ::3].astype(int) - _fit(hid[..., :3], img)[::3, ::3]).mean()
    assert d < 6
    q.close()


def _jpg(w, t):
    import cv2
    from pathlib import Path
    return cv2.cvtColor(cv2.imread(str(Path(w.p.frame_at(t, "app_frame")))), cv2.COLOR_BGR2RGB)


def _fit(x, like):
    import cv2
    return cv2.resize(x, like.shape[1::-1], interpolation=cv2.INTER_AREA).astype(int)


def test_corner_fades(win):
    w, tv = win, win.tv
    w.do("append", aid="a0", src_in=0, src_out=2)
    w.do("place", aid="a0", at=.2, src_in=0, src_out=1.5)
    spin(.1)
    for kind, tr, i, field in (("clip", "V", w.p.tl.clips[0].id, "vin"), ("clip", "A", w.p.tl.clips[0].id, "fade_in"), ("broll", "V", w.p.tl.broll[0].id, "vin")):
        r = next(r for k, c, r, t in tv._items() if k == kind and t[0] == tr)
        drag(tv, (r.left() + 4, r.top() + 5), (r.left() + .5 * tv.px, r.top() + 5))
        x = next(x for x in (*w.p.tl.clips, *w.p.tl.broll) if x.id == i)
        assert getattr(x, field) == pytest.approx(.5, abs=.05), field
    r = next(r for k, c, r, t in tv._items() if k == "clip" and t == "V1")
    drag(tv, (r.right() - 4, r.top() + 5), (r.right() - .4 * tv.px, r.top() + 5))
    assert w.p.tl.clips[0].vout == pytest.approx(.4, abs=.05) and w.p.tl.clips[0].duration == 2
    w.do("delete", kind="broll", i=w.p.tl.broll[0].id)
    full, half = _jpg(w, 1.0).mean(), _jpg(w, w.p.tl.clips[0].vin / 2).mean()
    assert 0.3 * full < half < .75 * full                                       # la jumătatea fade-ului, jumătate de imagine
    from vedit.app.media import Composer
    q = Composer(w.lib)
    fr = q.frame(w.p.tl, w.p.tl.starts(), w.p.tl.clips[0].vin / 2)
    a = fr.over[..., 3:] / 255 if fr.over is not None else 0
    assert abs((fr.base * (1 - a)).mean() - half) < 8
    q.close()


def test_animated_titles_play_on_time(win):
    """La redare fiecare secundă de text se desenează odată; toate cadrele trebuie să fie diferite, nu primul repetat."""
    from vedit.app.library import FUSION_TITLES
    from vedit.app.live import Text
    w = win
    w.do("append", aid="a0", src_in=0, src_out=3)
    text, style, anim = FUSION_TITLES["Fade On"]
    w.do("title_add", at=1.0, name="Fade On", text=text, style=style, anim=anim, dur=2)
    tl, q = w.p.tl, Text()
    q.load(tl, (320, 180))
    q.ahead(1.0, 1)
    fps = tl.fps
    n = [round(fps * 1.0) + k for k in range(int(fps * .3))]
    wait_for(lambda: all(q.at(k / fps, False) is not None or k == n[0] for k in n[-3:]))
    a = [0 if (r := q.at(k / fps, False)) is None else int(r[2][..., 3].max()) for k in n]
    assert a == sorted(a) and a[-1] > 180 and a[len(a) // 3] < a[-1]
    q.close()


def test_free_audio_is_mixed_like_the_export(win):
    from vedit.render import build_command
    w = win
    w.do("append", aid="a0", src_in=0, src_out=2)
    whole = w.lib.mix(w.p.tl, w.p.tl.starts(), .5, 4800)
    wait_for(lambda: w.lib.pcm("a0") is not None)
    whole = w.lib.mix(w.p.tl, w.p.tl.starts(), .5, 4800)
    i = w.do("detach", cid=w.p.tl.clips[0].id, at=0.0)
    assert np.abs(w.lib.mix(w.p.tl, w.p.tl.starts(), .5, 4800).astype(int) - whole).max() <= 1
    w.do("arrange", kind="audio", i=i, start=1.0)
    assert np.abs(w.lib.mix(w.p.tl, w.p.tl.starts(), .5, 4800)).max() == 0
    cmd = " ".join(build_command(w.p.tl, w.p.s.assets, "x.mp4")[0])
    assert "adelay=1000" in cmd and "anull[aout]" not in cmd
    f = w.p.dir / "x.mp4"
    from vedit.render import render
    render(w.p.tl, w.p.s.assets, str(f), preview=True)
    import subprocess
    pcm = lambda a: np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a), "-t", "0.4", "-i", str(f), "-f", "s16le", "-"], capture_output=True).stdout, np.int16)  # noqa: E731
    a, b = pcm(.3), pcm(1.3)
    assert len(a) and len(b), subprocess.run(["ffprobe", "-hide_banner", str(f)], capture_output=True, text=True).stderr
    assert np.abs(a).max() < 60 < 500 < np.abs(b).max()


def test_click_on_a_wire_disconnects(win):
    from vedit.app import nodesview as nv
    w = win
    w.do("append", aid="a0", src_in=0, src_out=2)
    w.go("Color")
    spin(.2)
    c = w.color
    c.change({"gain_y": .5}, True)
    v, R = c.nodes, c.nodes._rects()
    a, b = v._from(R, "g1"), v._to(R, "out")
    QTest.mouseClick(v, Qt.MouseButton.LeftButton, pos=((a + b) / 2).toPoint())
    spin(.05)
    assert [e["src"] for e in nv.graph_of(w.p.tl.clips[0])["edges"]] == ["in"]
    assert nv.live_stages(nv.graph_of(w.p.tl.clips[0]))[0] == []                # fără fir, culoarea nu se mai aplică
    from vedit.nodes import compile_graph
    assert compile_graph(w.p.tl.clips[0].nodes, "x", 320, 180) == ""
    R = v._rects()
    drag(v, (v._from(R, "g1").x(), v._from(R, "g1").y()), (v._to(R, "out").x(), v._to(R, "out").y()))
    assert len(w.p.tl.clips[0].nodes.edges) == 2
    w.go("Fusion")
    spin(.2)
    g = w.fusion.graph
    g.act("add", "blur")
    n = {x["id"]: x for x in g.g["nodes"]}
    e = g.g["edges"][0]
    a, b = g._out(n[e["src"]]), next(q for p, q, _ in g._ports(n[e["dst"]]) if p == e["port"])
    k = len(g.g["edges"])
    QTest.mouseClick(g, Qt.MouseButton.LeftButton, pos=((a + b) / 2).toPoint())
    assert len(g.g["edges"]) == k - 1 and len(w.p.tl.clips[0].fusion.edges) == k - 1


def test_particles_and_3d(win):
    w = win
    w.do("append", aid="a0", src_in=0, src_out=1)
    w.go("Fusion")
    spin(.1)
    base = _jpg(w, .5).astype(int)
    for kind in ("particles", "shape3d"):
        w.do("effect_add", kind="clip", i=w.p.tl.clips[0].id, fx=kind)
        now = _jpg(w, .5).astype(int)
        assert np.abs(now - base).max() > 60, kind
        base = now


def test_photo_page(win, tmp_path):
    import cv2
    f = tmp_path / "poza.png"
    x = np.zeros((400, 600, 3), np.uint8)
    x[:] = (60, 90, 120)
    cv2.imwrite(str(f), x)
    w = win
    w.go("Photo")
    w.photo.add([str(f)])
    wait_for(lambda: w.photo.pics.get(str(f)) is not None)
    spin(.1)
    q = w.photo.color
    q.change({"gain_y": .5}, True)
    i = w.p.tl.photos[0].id
    assert w.p.tl.photos[0].nodes
    w.do("photo_change", i=i, aspect="1:1")
    out = photo.export(w.p.tl.photos[0], tmp_path / "gata", "PNG")
    y = cv2.imread(str(out))
    assert y.shape[:2] == (400, 400) and y.mean() < x.mean() - 5
    assert np.abs(photo.develop(cv2.cvtColor(x, cv2.COLOR_BGR2RGB), None)[0, 0] / 257 - (120, 90, 60)).max() < 1
    assert isinstance(w.p.tl.photos[0], Photo) and not w.p.tl.photos[0].model_dump()["nodes"] is None


def test_playhead_reaches_the_very_end(win):
    """La capăt linia roșie stă pe marginea clipului, iar pe ecran rămâne ultimul cadru, nu negru."""
    w, tv = win, win.tv
    w.do("append", aid="a0", src_in=0, src_out=2)
    spin(.1)
    pl = w.player
    seen = []
    pl.frame.connect(seen.append)
    pl.seek(99)
    wait_for(lambda: seen and seen[-1].base is not None)
    assert pl.t == pl.dur and pl.shown == pytest.approx(pl.dur - 1 / pl.tl.fps)
    r = next(r for k, c, r, t in tv._items() if t == "V1")
    assert abs(tv.x(tv.t) - r.right()) <= 2 and w.views[0].bar.f == 1
    assert seen[-1].base.mean() > 5 and w.cur == w.p.tl.clips[0].id
    pl.step(-1)
    assert pl.t == pytest.approx(pl.dur - 1 / pl.tl.fps)
    pl.seek(pl.dur - .25)
    pl.play()
    wait_for(lambda: not pl.playing)
    assert pl.t == pl.dur


def test_hover_on_a_title_shows_it_alone(win):
    """Cursorul pe un titlu din Effects: în viewer doar textul; stânga-dreapta = momentul din animație; plecat = montajul la loc."""
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QEnterEvent, QMouseEvent

    from vedit.app.library import Row
    w = win
    w.do("append", aid="a0", src_in=0, src_out=2)
    w.effects.show_category("Titles")
    row = next(r for r in w.effects.area.widget().findChildren(Row) if r.name == "Rise Fade")
    before, v = w.p.tl.model_dump(), w.tr.view

    def move(f):
        q = QPointF(f * (row.width() - 1), 15)
        row.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, q, q, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        wait_for(lambda: v.peek is not None and w.peek.text.has(round(f * (5 * w.peek.text.fps - 1)) / w.peek.text.fps))
        spin(.1)
        return v.peek

    q = QPointF(1, 15)
    row.enterEvent(QEnterEvent(q, q, q))
    mid = move(.5)
    assert mid.max() > 200 and mid.mean() < 60 and v.peek[:20].max() == 0         # text pe negru, fără filmare
    start = move(0.0)
    assert start.max() < 40                                                        # animația n-a început
    assert w.tr.bar.f == 0 and np.array_equal(move(.5), mid)
    row.leaveEvent(None)
    assert v.peek is None and w.p.tl.model_dump() == before
    move(.5)
    w.effects.show_category("Generators")                                          # lista s-a schimbat sub cursor
    assert v.peek is None


def test_text_is_never_late_when_playing(win):
    """Redarea ajunge la titlu înainte să fie desenat: așteaptă textul, nu arată cadrul fără el."""
    w = win
    w.do("append", aid="a0", src_in=0, src_out=2)
    w.lib.text.cache.clear()
    w.do("title_add", at=.4, name="Text+", text="Acum", style={"size": 10.0}, dur=1.4)
    from vedit.app.media import Composer
    q, tl = Composer(w.lib), w.p.tl
    w.lib.text.load(tl.seen(), w.lib.text.size)
    w.lib.text.cache.clear()
    for t in (.45, 1.1, 1.7):
        f = q.frame(tl, tl.starts(), t, wait=False)
        assert f.over is not None and f.over[..., 3].max() > 200, t
    assert q.frame(tl, tl.starts(), .2, wait=False).over is None
    q.close()


def test_trim_at_a_cut_takes_the_clip_under_the_cursor(win):
    w, tv = win, win.tv
    w.do("append", aid="a0", src_in=0, src_out=1.5)
    w.do("append", aid="a0", src_in=0, src_out=1.5)
    spin(.1)
    r = next(r for k, c, r, t in tv._items() if t == "V1" and c.id == w.p.tl.clips[0].id)
    drag(tv, (r.right() - 1, r.center().y()), (r.right() - .5 * tv.px, r.center().y()))
    assert [c.duration for c in w.p.tl.clips] == [pytest.approx(1, abs=.06), 1.5]


def test_inserting_under_a_sound_does_not_stretch_it(win):
    w = win
    w.do("append", aid="a0", src_in=0, src_out=1)
    w.do("append", aid="a0", src_in=0, src_out=1)
    w.do("audio_add", aid="a0", at=0, src_in=0, src_out=2)
    w.do("place", aid="a0", at=.5, src_in=0, src_out=1.2)
    w.do("append", aid="a0", at=1.0, src_in=0, src_out=1)
    assert w.p.tl.duration == 3 and w.p.tl.audio[0].duration <= 2.01 and w.p.tl.broll[0].duration <= 1.21


def test_effects_dropped_on_fairlight_and_sound_effect_selected(win):
    from PySide6.QtCore import QPointF

    from vedit.app.library import tree
    w = win
    w.do("append", aid="a0", src_in=0, src_out=1)
    w.do("append", aid="a0", src_in=0, src_out=1)
    w.go("Fairlight")
    spin(.05)
    for what in {x for _, cats in tree() for _, secs in cats for _, rows in secs for _, x in rows}:
        for y in (40, 90, 400):
            w.tv_fair._aim(what, QPointF(400, y))
    w.go("Edit")
    w.use("sfx|whoosh")
    w.player.seek(.3)                                       # cadrul cere mânerele elementului ales; un efect sonor n-are
    w._box()
    assert w.sel[0] == "sfx"


def test_moved_files_are_shown_offline_and_found_again(win, tmp_path, monkeypatch):
    import os
    import shutil

    from vedit.app import main as M

    w = win
    w.do("append", aid="a0", src_in=0, src_out=1)
    old = w.p.s.assets["a0"].path
    new = tmp_path / "mutat" / "adânc" / os.path.basename(old)
    new.parent.mkdir(parents=True)
    shutil.move(old, new)
    name = w.p.dir.name
    try:
        w.open(name)
        assert w.tv.gone == {"a0"} and "Relink" in w.status.text()
        with pytest.raises(ValueError, match="lipsesc de pe disc"):
            w.p.render(preview=True, name="gol")
        monkeypatch.setattr(M.QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path / "mutat")))
        w.relink()
        wait_for(lambda: not w.p.offline())
        assert w.p.s.assets["a0"].path == str(new) and not w.tv.gone
        w.p.render(preview=True, name="iar")
    finally:
        shutil.copy(new, old)
        w.p.s.assets["a0"].path = old
        w.p.save()
        w.open(name)


def test_failed_save_leaves_the_montage_as_it_is_on_disk(win, monkeypatch):
    w = win
    w.do("append", aid="a0", src_in=0, src_out=1)
    n, hist = len(w.p.tl.clips), len(w.p.s.history)

    def full():
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as m:
        m.setattr(w.p, "save", full)
        w.do("append", aid="a0", src_in=0, src_out=1)
    assert len(w.p.tl.clips) == n and len(w.p.s.history) == hist and "discul e plin" in w.status.text()
