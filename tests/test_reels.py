"""Unelte de reel: blocurile noi, blocuri în spatele persoanei (cu strat de prim-plan), fundal de studio și persoana
mutată, tranziții de agenție, montaj pe beat cu tipar și pulsuri pe beat."""
import numpy as np
import pytest
from drums import drum_track

from vedit import motion as mo
from vedit.ff import run
from vedit.probe import probe
from vedit.project import Project
from vedit.style import grab_frame


def _has_chrome() -> bool:
    try:
        return bool(mo.engine.chrome_bin())
    except mo.MotionError:
        return False


needs_chrome = pytest.mark.skipif(not _has_chrome(), reason="fără Chromium")


def frame(path, t, width=320):
    info = probe(path)
    return grab_frame(path, t, info.width, info.height, width=width).astype(int)


def test_new_blocks_validate():
    with pytest.raises(ValueError, match="un singur cuvânt"):
        mo.validate("stack_title", {"word": "nemaipomenitdelung"}, 2, {})
    with pytest.raises(ValueError, match="maxim 9"):
        mo.validate("orbit_words", {"text": "unu doi trei patru cinci șase șapte opt nouă zece"}, 3, {})
    with pytest.raises(ValueError, match="times"):
        mo.validate("orbit_words", {"text": "stop buying", "times": [0, 9]}, 2, {})
    with pytest.raises(ValueError, match="color"):
        mo.validate("pixel_wipe", {"color": "roșu"}, 0.5, {})
    with pytest.raises(ValueError, match="imagine necunoscută"):
        mo.validate("float_cards", {}, 2, {"card1": "a1", "card9": "a2"})
    with pytest.raises(ValueError, match="card1"):
        mo.validate("float_cards", {}, 2, {})
    assert mo.validate("pixel_wipe", {}, 0.4, {}) == []          # tranzițiile scurte sunt permise
    assert mo.validate("day_counter", {"to": 3, "label": "zile"}, 2, {}) == []
    assert "reel" in mo.styles_list()
    with pytest.raises(ValueError, match="maxim 10"):
        mo.validate("extrude", {"word": "nemaipomenit"}, 2, {})
    with pytest.raises(ValueError, match="intensity"):
        mo.validate("light_rays", {"intensity": 0.8}, 3, {})
    with pytest.raises(ValueError, match="count"):
        mo.validate("particles", {"count": 40}, 2, {})
    with pytest.raises(ValueError, match="accent_to"):
        mo.validate("stack_title", {"word": "STOP", "accent_to": "albastru"}, 2, {})
    with pytest.raises(ValueError, match="accent_at"):
        mo.validate("bubble", {"text": "da", "accent_to": "#2050FF", "accent_at": 9}, 2, {})
    with pytest.raises(ValueError, match="doar cu accent_to"):
        mo.validate("kinetic", {"text": "da", "accent_at": 1}, 2, {})
    assert mo.validate("stack_title", {"word": "STOP", "reveal": "glow", "accent_to": "#2050FF", "accent_at": 1}, 2, {}) == []
    with pytest.raises(ValueError, match="stars"):
        mo.validate("review", {"name": "A", "text": "bun", "stars": 4.5}, 3, {})
    with pytest.raises(ValueError, match="progress.value"):
        mo.validate("progress", {"value": 7, "steps": 5}, 3, {})
    with pytest.raises(ValueError, match="steps"):
        mo.validate("progress", {"value": 1, "steps": 30}, 3, {})
    assert mo.validate("progress", {"value": 80}, 3, {}) == []
    assert [k for k, _, _ in mo.hits("extrude", {"word": "PASIV"}, 1.0, 2.0)] == ["riser", "impact"]


def test_photo_keeps_original_for_image_blocks(vhome, tmp_path):
    import cv2

    img = tmp_path / "card.jpg"
    cv2.imwrite(str(img), np.full((200, 160, 3), 90, np.uint8))
    p = Project("poze")
    p.add_asset(str(img), "a0")
    assert p.s.assets["a0"].path.endswith(".still.mp4")
    assert mo.image_file(p.s.assets["a0"].path).endswith("card.jpg")   # originalul a rămas lângă clip


@needs_chrome
@pytest.mark.parametrize("block,params,images", [
    ("stack_title", {"top": "Fă scripturi", "word": "MAI BUNE", "accent": "cu formula asta", "reveal": "pixel"}, {}),
    ("orbit_words", {"text": "și algoritmul uită de tine", "emphasis": ["uită"]}, {}),
    ("day_counter", {"from": 1, "to": 3, "label": "zile", "title": "Vin vizualizări"}, {}),
    ("speed_lines", {"tone": "light"}, {}),
    ("pixel_wipe", {"mode": "burst"}, {}),
    ("bubble", {"text": "Sfatul ăsta îți schimbă viața"}, {}),
    ("float_cards", {"labels": ["Înainte", "După"]}, {"card1": "x", "card2": "x"}),
    ("extrude", {"word": "PASIV", "material": "copper", "sub": "casa care nu consumă"}, {}),
    ("extrude", {"word": "ZERO", "material": "accent", "lay": "floor"}, {}),
    ("light_rays", {"tone": "warm"}, {}),
    ("particles", {"mode": "drift"}, {}),
    ("particles", {"mode": "burst", "tone": "accent"}, {}),
    ("stack_title", {"word": "PASIVĂ", "reveal": "glow"}, {}),
    ("comment_reply", {"user": "ana", "text": "Cât costă o casă pasivă?"}, {}),
    ("review", {"name": "Mihai D.", "text": "Facturile au scăzut de patru ori.", "stars": 4}, {}),
    ("progress", {"value": 3, "steps": 5, "label": "Pasul"}, {}),
])
def test_new_blocks_draw(tmp_path, block, params, images):
    import cv2

    if images:
        im = tmp_path / "x.png"
        cv2.imwrite(str(im), np.dstack([np.full((240, 200), c, np.uint8) for c in (40, 120, 220)]))
        images = {k: str(im) for k in images}
    style = mo.resolve_style("reel", {"accent": "#E0262B"})
    params = {**params, "_scene": {"face": [0.42, 0.3, 0.16, 0.09], "luma": [0.2, 0.2, 0.2], "tone": "dark"}}
    png = mo.still(block, params, style, 270, 480, 2.0, 1.0 if block != "pixel_wipe" else 0.4, images)
    a = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    assert a.shape[2] == 4 and (a[..., 3] > 0).mean() > 0.005, block   # se desenează ceva


@needs_chrome
def test_text_blocks_step_off_the_face_and_captions():
    """Cu _dodge (pus de render când agentul n-a dat `position`), titlul de peste față se mută de pe ea, iar
    butonul de pe banda subtitrărilor iese de pe bandă."""
    import cv2

    style = mo.resolve_style("reel", {"accent": "#E0262B"})
    scene = {"face": [0.36, 0.38, 0.28, 0.14], "luma": [0.3, 0.3, 0.3], "tone": "dark"}

    def ink(block, params, rows):
        png = mo.still(block, {**params, "_scene": scene}, style, 270, 480, 3.0, 1.8)
        a = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
        return (a[rows, :, 3] > 160).mean()

    face = slice(int(0.36 * 480), int(0.54 * 480))
    caps = slice(int(0.63 * 480), int(0.73 * 480))
    title = {"text": "Cel mai recunoscut", "shade": False}
    assert ink("headline", title, face) > 0.02                                  # centrat: peste față
    assert ink("headline", {**title, "_dodge": True}, face) < 0.005             # mutat
    cta = {"text": "Urmărește pentru partea 2"}
    on = ink("cta", cta, caps)
    assert on > 0.01 and ink("cta", {**cta, "_dodge": True, "_caps": 0.68}, caps) < on * 0.2


@needs_chrome
def test_accent_shifts_inside_block():
    """accent_to: scrisul de mână e roșu înainte de accent_at și albastru după (tot ce folosește var(--accent))."""
    import cv2

    style = mo.resolve_style("reel", {"accent": "#E0262B"})
    params = {"word": "ÎNAINTE", "accent": "și după", "accent_to": "#2050FF", "accent_at": 1.0, "position": "center"}

    def hue_counts(t):
        a = cv2.imdecode(np.frombuffer(mo.still("stack_title", params, style, 270, 480, 2.0, t), np.uint8),
                         cv2.IMREAD_UNCHANGED).astype(int)
        b, g, r, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
        return int(((r > b + 80) & (al > 200)).sum()), int(((b > r + 80) & (al > 200)).sum())

    red0, blue0 = hue_counts(0.9)
    red1, blue1 = hue_counts(1.6)
    assert red0 > 50 and blue0 < 5, (red0, blue0)
    assert blue1 > 50 and red1 < 5, (red1, blue1)


@needs_chrome
def test_block_behind_person_with_front_layer(vhome, seg_assets, monkeypatch):
    """stack_title cu behind: cuvântul uriaș dispare pe corpul persoanei, scrisul de mână (.fg) rămâne peste ea."""
    import cv2

    monkeypatch.setenv("VEDIT_SEG_MODEL", str(seg_assets / "modnet.onnx"))
    p = Project("reel_behind")
    p.add_asset(str(seg_assets / "messi.jpg"), "a0")
    p.add_clip("a0", 0, 2.0)
    with p.edit() as tl:
        tl.width, tl.height = 548, 342
    p.motion_style_set("reel", "#FF00FF")
    ref = cv2.resize(cv2.imread(str(seg_assets / "messi.jpg")), (548, 342))[..., ::-1].astype(int)
    params = {"word": "GOOOL", "tone": "accent", "position": "center", "size": 0.95, "reveal": "slide"}
    p.motion_add("stack_title", 0.1, 1.9, params)
    front = frame(p.render(preview=True)["path"], 1.2, width=548)
    p.undo()
    out = p.motion_add("stack_title", 0.1, 1.9, params, behind=True)
    assert "în spate" in out and "a0" in p.tl.mattes and p.tl.motion[0].scene.get("luma")
    back = frame(p.render(preview=True)["path"], 1.2, width=548)
    magenta = lambda f: (f[..., 0] > 200) & (f[..., 1] < 80) & (f[..., 2] > 200)
    torso = (slice(130, 200), slice(215, 265))
    assert magenta(front)[torso].mean() > magenta(back)[torso].mean() * 3 + 0.01      # pe corp, cuvântul e în spate
    assert magenta(back).sum() > 300                                                   # și se vede în rest
    assert np.abs(back[torso] - ref[torso]).mean() < np.abs(front[torso] - ref[torso]).mean()
    assert "m0" in p.tl.view() and "MOT" in p.tl.view()


def test_studio_background_and_moved_person(vhome, seg_assets, monkeypatch):
    monkeypatch.setenv("VEDIT_SEG_MODEL", str(seg_assets / "modnet.onnx"))
    p = Project("studio")
    p.add_asset(str(seg_assets / "messi.jpg"), "a0")
    p.add_clip("a0", 0, 1.5)
    with p.edit() as tl:
        tl.width, tl.height = 548, 342
    with pytest.raises(ValueError, match="fundal nou"):
        p.background("c0", "blur", scale=0.5)
    p.background("c0", "studio", "#5E6B3A")
    bg = p.tl.clips[0].bg
    assert bg.mode == "studio" and 0.5 < bg.foot <= 1.0
    full = frame(p.render(preview=True)["path"], 0.7, width=548)
    corner = full[5:40, 400:540]
    assert abs(corner[..., 1].mean() - corner[..., 0].mean()) > 8 and corner.std() < 25   # publicul a dispărut
    p.background("c0", "studio", "#5E6B3A", scale=0.5, x=0.75, y=0.95, move=0.3)
    assert "persoana=50%" in p.tl.view()
    small = frame(p.render(preview=True)["path"], 1.0, width=548)
    torso = (slice(130, 200), slice(215, 265))                   # tricoul, în locul vechi: acum e fundal
    assert small[torso].std() < full[torso].std() * 0.7
    right = small[200:330, 330:530]                               # persoana a ajuns jos-dreapta
    assert right.std() > corner.std() + 5
    p.background("c0", "silhouette")
    sil = frame(p.render(preview=True)["path"], 0.7, width=548)
    assert (sil[5:40, 400:540] > 230).all(axis=2).mean() > 0.9 and (sil[torso] < 40).all(axis=2).mean() > 0.6


def test_shrunk_person_keeps_the_whole_source():
    """Persoana micșorată pe vertical dintr-un 16:9: fereastra din sursă e cât tot cadrul final (umerii nu se
    termină drept în mijlocul imaginii); deasupra sursei, fereastra iese în afară și e completată transparent."""
    import re

    from vedit.probe import MediaInfo
    from vedit.render import subject_xform, wide_subject
    from vedit.timeline import Background, Clip, Crop, Timeline

    m = MediaInfo(path="x.mp4", duration=10, width=1920, height=1080, has_video=True)
    tl = Timeline(width=1080, height=1920)
    c = Clip(id="c0", asset="a0", src_in=0, src_out=5, crop=Crop(cx=0.4),
             bg=Background(mode="studio", scale=0.5, x=0.5, y=1.0, foot=1.0))
    f = wide_subject(tl, c, m, 1080, 1920)
    pad = re.search(r"pad=(\d+):(\d+):(\d+):(\d+)", f)
    ww, wh, x0, y0 = map(int, re.search(r"crop=(\d+):(\d+):(\d+):(\d+)", f).groups())
    assert abs(ww - 2 * 1080 * 9 / 16) <= 4 and wh == 2160          # de două ori fereastra veche, pe ambele laturi
    assert int(pad.group(4)) == 1080 and y0 + wh == 1080 + 1080      # baza ferestrei = baza sursei, sus transparent
    assert abs(x0 - int(pad.group(3)) + ww / 2 - 0.4 * 1920) <= 4    # centrată tot pe vorbitor
    assert subject_xform(c, 1080, 1920, 30, wide=True) == ("", "1920.0")
    c.bg.move = 0.5   # alunecarea spre loc rămâne pe drumul vechi (imaginea scalată în timp)
    assert wide_subject(tl, c, m, 1080, 1920) == "" and subject_xform(c, 1080, 1920, 30)[0]


def test_agency_transitions_render(vhome, talking_video):
    p = Project("tr")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 2)
    p.add_clip("a0", 3, 5)
    p.add_clip("a0", 5.5, 7.5)
    p.transition_set("c1", "invertwhip", 0.2)
    p.transition_set("c2", "chromawhip", 0.25)
    out = p.render(preview=True)["path"]
    assert abs(probe(out).duration - (6 - 0.45)) < 0.12
    # pe mijlocul primei tranziții e un cadru negativ: e inversul aceluiași whip fără negativ
    mid = 1.8 + 0.1
    p.transition_set("c1", "whipleft", 0.2)
    plain = frame(p.render(preview=True, name="plain")["path"], mid)
    neg = frame(out, mid)
    assert np.abs(neg - (255 - plain)).mean() < 20 < np.abs(neg - plain).mean()


@pytest.fixture(scope="module")
def beat_media(tmp_path_factory):
    d = tmp_path_factory.mktemp("bm")
    drum_track(str(d / "d.wav"), 120, dur=12)
    music = str(d / "music.m4a")
    run(["-y", "-i", str(d / "d.wav"), "-c:a", "aac", music])
    src = str(d / "src.mp4")
    run(["-y", "-f", "lavfi", "-t", "10", "-i", "testsrc2=size=640x360:rate=25", "-c:v", "libx264",
         "-preset", "ultrafast", "-pix_fmt", "yuv420p", src])
    return {"music": music, "src": src}


def test_beat_montage_pattern_lead_and_pulses(vhome, beat_media):
    p = Project("pattern")
    p.add_asset(beat_media["src"], "a0")
    p.add_asset(beat_media["music"], "music")
    with pytest.raises(ValueError, match="pattern"):
        p.beat_montage("music", pattern="2,x")
    msg = p.beat_montage("music", pattern="2,1,1", lead=0.03, max_duration=8)
    assert "tipar 2,1,1" in msg
    beats = p.beats("music").beats
    durs = [c.duration for c in p.tl.clips]
    period = 60 / 120
    want = [2, 1, 1] * 10
    assert all(abs(d - w * period) < 0.04 for d, w in zip(durs, want)), durs
    assert abs(p.tl.music.src_in - (beats[0] - 0.03)) < 0.005              # beat-ul vine la 0.03 s după tăietură
    with pytest.raises(ValueError, match="kind"):
        p.beat_fx("zoomz")
    out = p.beat_fx("punch", 1.0, 4.0)
    assert "p0" in out and "BEAT" in p.tl.view()
    with pytest.raises(ValueError, match="deja"):
        p.beat_fx("punch", 2.0, 3.0)
    p.beat_fx("rgb", 4.0, -1, every=2)
    p.beat_fx("flash", 0.0, 1.0)
    path = p.render(preview=True)["path"]
    assert abs(probe(path).duration - p.tl.duration) < 0.1
    first = p.tl.beat_fx[2].offset                                          # flash: mai luminos chiar pe beat
    on, after = frame(path, first + 0.01).mean(), frame(path, first + 0.2).mean()
    assert on > after + 3, (on, after)
    p.beat_fx("flash", off=True)
    assert len(p.tl.beat_fx) == 0


# ---------------------------------------------------------------- runda 2: decupaj, verificare, plan, rampă

def test_matte_backend_choice(monkeypatch):
    from vedit import segment

    monkeypatch.setenv("VEDIT_MATTE", "modnet")
    assert segment.backend() == "modnet"
    monkeypatch.setenv("VEDIT_MATTE", "auto")
    monkeypatch.setenv("VEDIT_SEG_MODEL", "/x/modnet.onnx")
    assert segment.backend() == "modnet"                      # un model MODNet setat explicit rămâne ales
    monkeypatch.delenv("VEDIT_SEG_MODEL")
    try:
        import onnxruntime  # noqa: F401
        assert segment.backend() == "rvm"
    except ImportError:
        assert segment.backend() == "modnet"


def test_smooth_speed_ramp_math_and_render(vhome, talking_video):
    from vedit.timeline import Clip, Timeline

    c = Clip(id="c0", asset="a0", src_in=0, src_out=2, speed=1, speed_to=3, ramp_span=[0, 2])
    assert abs(c.body - 2 / 2 * np.log(3)) < 1e-6
    for dt in (0.0, 0.4, 0.9):
        assert abs(c.tl_at(0, c.src_at(dt)) - dt) < 1e-6           # src_at și tl_at sunt inverse
    whole = c.body
    tl = Timeline(clips=[c])
    tl.split_at(0.5)
    assert len(tl.clips) == 2 and abs(sum(x.body for x in tl.clips) - whole) < 1e-6   # tăietura păstrează rampa
    p = Project("ramp")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 4)
    assert "rampă lină" in p.speed_ramp("c0", 1.0, 3.0)
    assert "rampă" in p.tl.view() and len(p.tl.clips) == 1
    out = p.render(preview=True)["path"]
    assert abs(probe(out).duration - p.tl.duration) < 0.1 and p.tl.duration < 2.3


@needs_chrome
def test_registers_captions_and_fly_draw():
    style = mo.resolve_style("reel", {"accent": "#E0262B"})
    words = "consistența e ce se adună".split()
    params = {"words": words, "starts": [0, .4, .55, .7, .9], "ends": [.35, .5, .65, .85, 1.2], "emph": [0],
              "mode": "registers"}
    import cv2

    a = cv2.imdecode(np.frombuffer(mo.still("captions", params, style, 270, 480, 1.6, 0.3, {}), np.uint8),
                     cv2.IMREAD_UNCHANGED)
    red = (a[..., 2] > 180) & (a[..., 1] < 90) & (a[..., 3] > 200)
    assert red.sum() > 300                                            # cuvântul-cheie, uriaș, în accent
    fly = {"text": "și pagina ta tace", "layout": "fly", "times": [0, .3, .6, .9]}
    b = cv2.imdecode(np.frombuffer(mo.still("orbit_words", fly, style, 270, 480, 2.0, 1.2, {}), np.uint8),
                     cv2.IMREAD_UNCHANGED)
    assert (b[..., 3] > 0).mean() > 0.003


def test_motion_hits_and_sfx_auto(vhome, talking_video):
    h = mo.hits("stack_title", {"word": "X", "top": "a b", "reveal": "pixel"}, 2.0, 1.5)
    assert ("glitch", 2.27, 0) in h and any(k == "whoosh" and t < 2.0 for k, t, _ in h)
    assert [k for k, _, _ in mo.hits("day_counter", {"from": 1, "to": 3}, 0, 2.5)].count("click") == 2
    p = Project("hits")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 6)
    p.motion_add("bubble", 1.0, 3.0, {"text": "salut"})
    out = p.sfx_auto(transitions=False, punch_ins=False)
    assert "pop" in out and any(abs(x.at - 1.08) < 0.01 for x in p.tl.sfx)   # pe lovitură, nu pe începutul blocului


def test_sfx_auto_keeps_whooshes_apart(vhome, talking_video):
    """Patru cuvinte mari la 1,6 s unul de altul: nu patru whoosh-uri la rând, dar fiecare lovitură își păstrează
    impactul (altfel reel_check ar vedea blocuri fără sunet)."""
    p = Project("dens")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 8)
    for k in range(4):
        p.motion_add("stack_title", 0.5 + k * 1.6, 1.9 + k * 1.6, {"word": f"W{k}"})
    p.sfx_auto(transitions=False, punch_ins=False)
    wh = [x.at for x in p.tl.sfx if x.kind == "whoosh"]
    assert len(wh) == 2 and wh[1] - wh[0] >= 3.5
    assert sum(x.kind == "impact" for x in p.tl.sfx) == 4
    p.motion_remove(",".join(m.id for m in p.tl.motion))
    for k in range(3):   # titlurile au doar whoosh: cele rămase fără el primesc un pop, nu tăcere
        p.motion_add("headline", 0.5 + k * 1.5, 1.8 + k * 1.5, {"text": f"titlu {k}"})
    p.sfx_auto(transitions=False, punch_ins=False)
    assert [x.kind for x in sorted(p.tl.sfx, key=lambda x: x.at)] == ["whoosh", "pop", "pop"]
    assert "fără sunet" not in p.reel_check()


def test_reel_check_flags_slop(vhome, talking_video):
    from vedit.timeline import Caption

    p = Project("slop")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 8)
    p.add_clip("a0", 0, 8)
    p.set_format("9:16")
    with p.edit() as tl:
        tl.captions = [Caption(start=0, end=15, text="doar subtitrări")]
    rep = p.reel_check()
    assert "P0" in rep and "doar cu subtitrări" in rep and "fără nicio schimbare" in rep
    with p.edit() as tl:
        tl.captions = []
    p.motion_add("stack_title", 0.2, 3.0, {"word": "UNU"})
    p.motion_add("kinetic", 1.0, 3.0, {"text": "doi"})
    rep = p.reel_check()
    assert "două elemente mari" in rep and "fără sunet" in rep
    p.motion_remove("m1")
    p.sfx_auto()
    assert "fără sunet" not in p.reel_check()
    p.motion_add("particles", 4.0, 6.0, {"mode": "drift"})
    p.motion_add("particles", 9.0, 11.0, {"mode": "burst"})
    p.motion_add("light_rays", 0.0, 15.0)
    rep = p.reel_check()
    assert "particles de 2 ori" in rep and "light_rays) ține 15 s" in rep
    assert "decor de atmosferă de 3 ori" in rep


def test_reel_check_hook_and_one_visual_language():
    from vedit.reelcheck import check, report, strongest_line
    from vedit.timeline import Caption, Clip, Motion, Timeline

    tl = Timeline(width=1080, height=1920, clips=[Clip(id="c0", asset="a0", src_in=0, src_out=12)])
    tl.captions = [Caption(start=0.1, end=1.2, text="În momentul de față"), Caption(start=1.2, end=2.4, text="pe piață"),
                   Caption(start=6.0, end=7.2, text="care reduce consumul"), Caption(start=7.2, end=8.4, text="de energie"),
                   Caption(start=8.4, end=9.6, text="cu 90%."), Caption(start=10.0, end=11.0, text="Mulțumesc.")]
    a, b, text = strongest_line(tl)
    assert (a, b) == (6.0, 9.6) and text.endswith("90%.")        # fraza întreagă, nu „de energie cu 90%”
    tl.motion = [Motion(id=f"m{i}", block=blk, start=s0, end=s0 + 2) for i, (blk, s0) in enumerate(
        [("ae_lower_third", 0.1), ("stack_title", 3.0), ("extrude", 6.0), ("ae_title_3d", 9.0)])]
    rep = report(check(tl))
    assert "numele vorbitorului în hook" in rep and "nicio idee pe ecran" in rep    # banda cu numele nu e hook
    assert "începe cu context" in rep and "hook_teaser(start=6.00, end=9.60)" in rep
    assert "cuvânt mare în 3 stiluri" in rep


def test_frame_at_and_scene_card(vhome, talking_video):
    p = Project("card")
    p.add_asset(talking_video, "a0")
    p.add_clip("a0", 0, 2)
    p.add_clip("a0", 4, 6)
    p.set_format("9:16")
    png = p.frame_at(2.5)
    assert png.endswith("frame.png")
    import cv2

    assert cv2.imread(png).shape[0] > cv2.imread(png).shape[1]            # cadrul final, vertical
    with pytest.raises(ValueError, match="primul clip"):
        p.scene_card("c0")
    if not _has_chrome():
        pytest.skip("fără Chromium")
    out = p.scene_card("c1", corner="tl", hold=1.0)
    assert "scene_card" in out and p.tl.motion[0].images["image"] in p.s.assets
    path = p.render(preview=True)["path"]
    at_cut = frame(path, 2.05)                                             # cadrul plin al scenei vechi peste cea nouă
    plain = Project("card_plain")
    plain.add_asset(talking_video, "a0")
    plain.add_clip("a0", 0, 2)
    plain.add_clip("a0", 4, 6)
    plain.set_format("9:16")
    assert np.abs(at_cut - frame(plain.render(preview=True)["path"], 2.05)).mean() > 8


def test_reel_plan_from_transcript(vhome, talking_video):
    from vedit.transcribe import Transcript, Word

    p = Project("plan")
    p.add_asset(talking_video, "a0")
    text = "Nimeni nu cumpără videoclipuri. Cumpără un sistem. În 3 zile vin vizualizări."
    words, t = [], 0.1
    for i, w in enumerate(text.split()):
        words.append(Word(i=i, start=round(t, 2), end=round(t + 0.3, 2), text=w))
        t += 0.5 + (0.3 if w[-1] in ".," else 0)
    p.set_transcript("a0", Transcript(words=words))
    p.add_clip("a0", 0, 8)
    p.set_format("9:16")
    plan = p.reel_plan()
    assert "day_counter" in plan and '"to": 3' in plan and "stack_title" in plan
    assert "Videoclipuri" in plan or "VIDEOCLIPURI" in plan


def test_reel_plan_picks_like_an_editor():
    """Pauza de după contează, mărcile de discurs nu, iar același cuvânt a doua oară trece pe determinant
    (măsurat pe ce pun editorii lui Iman pe ecran, skill reels-pro)."""
    from vedit import reelplan

    def w(seq):  # (text, start) → (text, start, end, id), cu pauza dată de următorul start
        return [(t, a, a + 0.3, f"a0:w{k}") for k, (t, a) in enumerate(seq)]

    words = w([("Momentum,", 0.0), ("in", 0.6), ("my", 0.7), ("opinion,", 0.8), ("is", 1.6), ("powerful.", 1.8),
               ("You", 4.0), ("have", 4.2), ("stoner", 4.4), ("friends.", 4.7), ("You", 7.0), ("have", 7.2),
               ("gamer", 7.4), ("friends.", 7.7), ("Okay", 10.0)])
    hits = [h.word for h in reelplan.pick(words, 11.0, max_hits=4, min_gap=2.0)]
    assert "opinion," not in hits and "Okay" not in hits
    assert "stoner" in hits and "gamer" in hits and "friends." not in hits


def test_reel_plan_amounts_hook_and_cuts():
    """Sumele rostite devin cifre (stat), cel mult două la rând; hook-ul are mereu ceva în primele 2,5 s; blocul
    rămâne în clipul lui (nu trece peste tăietură)."""
    from vedit import reelplan

    W = lambda s: [(t, i * 0.3, i * 0.3 + 0.2, f"w{i}") for i, t in enumerate(s.split())]  # noqa: E731
    assert reelplan.amount(W("your first hundred thousand dollars online."), 3)[:2] == (100000, "$")
    assert reelplan.amount(W("earn your first $10 ,000 online."), 3)[0] == 10000
    assert reelplan.amount(W("am făcut 40 de mii de lei luna asta"), 2)[:3] == (40000, "", " lei")
    assert reelplan.amount(W("make a million dollars. One of the"), 2)[3] == ""          # eticheta nu sare propoziția
    assert reelplan.amount(W("this is great"), 1) is None
    assert reelplan.compact(100000, "$") == "$100K" and reelplan.compact(12500, "", " lei") == "12.5K lei"

    words = [(t, a, a + 0.3, f"a0:w{k}") for k, (t, a) in enumerate(
        [("So", 0.0), ("you", 0.2), ("want", 0.4), ("money.", 0.7), ("I", 3.0), ("made", 3.2), ("fifty", 3.5),
         ("thousand", 3.8), ("dollars", 4.1), ("at", 4.5), ("twenty.", 4.7), ("Never", 8.0), ("quit.", 8.4)])]
    hits = reelplan.pick(words, 10.0, max_hits=3, min_gap=2.0)
    assert hits[0].t < 2.5                                                     # hook-ul
    h = next(x for x in hits if x.word == "thousand")
    sc = reelplan.scene(h, 1, 4.5, clip_start=3.0, words=words, idx=7)       # tăietura la 4.5
    assert sc["block"] == "stat" and sc["params"]["value"] == 50000 and sc["end"] <= 4.3 and sc["start"] >= 3.0
    assert reelplan.scene(h, 1, 3.9, clip_start=3.7, words=words, idx=7) is None   # clip prea scurt: sare


def _spoken(durations):
    from vedit.reelcheck import check
    from vedit.timeline import Caption, Clip, Timeline

    clips = [Clip(id=f"c{i}", asset="a", src_in=0, src_out=d) for i, d in enumerate(durations)]
    t = Timeline(width=1080, height=1920, clips=clips,
                 captions=[Caption(start=0, end=sum(durations), text="ceva spus")])
    return [i for i in check(t) if "cadre de" in i.line()]


def test_spoken_reel_cut_too_fast_is_flagged():
    assert _spoken([1.5] * 12)


def test_spoken_reel_at_measured_pace_is_not():
    assert not _spoken([3.5] * 8)
