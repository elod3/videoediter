# @help: un cuvânt 3D adevărat (Blender): metal sau vopsea cu bevel care prinde lumina, reflexii din HDRI, se ridică și se întoarce spre cameră, camera nu stă; rând mic plat deasupra. Pe cifra sau cuvântul care e miezul frazei
# @params: {"word": "str*", "top": "str", "material": "chrome|copper|gold|steel|paint|clay", "position": "top|center|bottom", "hdri": "studio|city|courtyard|interior|sunset"}
# @dur: [1.4, 5]
# @hits: [["whoosh", -0.12, -4], ["impact", 0.5, 0]]
import math

camera(lens=70, dist=12)
m = P.get("material") or "chrome"
# măsurat pe grila de probă: cromul arată forma doar cu orașul în reflexie (în studio fața iese neagră),
# cuprul și aurul cu ferestrele studioului din lateral; vopseaua cu lumini moi, altfel se arde spre roz
studio(P.get("hdri") or ("city" if m in ("chrome", "steel") else "studio"), 0.9, rotate=0 if m in ("chrome", "steel") else 90)
three_point(0.5 if m in ("paint", "clay") else 0.7)

y = {"top": 0.22, "center": 0.5, "bottom": 0.72}.get(P.get("position")) or free_y(0.18)
word = text(P["word"].upper(), "huge", depth=0.16, bevel=0.022, material=m)
fit(word, 0.82, 0.2)
word.location.z = ypos(y)

# intrarea: de sub locul lui, culcat pe spate, se ridică și se îndreaptă (expo), cu o mică răsucire
z = word.location.z
half = word.dimensions.y * 0.5
key(word, "location.z", [(0, z - visible()[1] * 0.18), (0.55, z)], "expo")
key(word, "rotation_euler.x", [(0, math.radians(20)), (0.6, math.radians(90))], "expo")
key(word, "rotation_euler.z", [(0, math.radians(-14)), (0.7, math.radians(3)), (DUR, math.radians(-3), "sine")], "expo")

if P.get("top"):
    top = text(P["top"], "display", depth=0, bevel=0, material=mat("emit", "ink"))
    fit(top, 0.5, 0.035)
    # din z (poziția finală), nu din word.location: fit() actualizează scena și cheile readuc cuvântul la cadrul 0
    top.location.z = z + half + top.dimensions.y * 0.5 + visible()[1] * 0.02
    tz = top.location.z
    key(top, "location.z", [(0.12, tz - visible()[1] * 0.03), (0.6, tz)], "expo")
    key(top, "scale", [(0.12, 0), (0.5, top.scale.x)], "expo")

dolly(0.07)
exit_all()
