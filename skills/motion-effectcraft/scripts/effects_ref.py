"""Regenerează references/effects.md din EffectCraft-ul instalat (după o versiune nouă)."""
import collections
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from vedit.motion.effectcraft import cli

SKIP = ("Audio", "Obsolete", "Keying", "Immersive Video", "Utility", "3D Channel")
d = json.loads(subprocess.run([cli(), "exec", "effect.list", "--empty", "--json"], capture_output=True, text=True,
                              check=True).stdout)
ver = subprocess.run([cli(), "--version"], capture_output=True, text=True, check=True).stdout.split()[-1]
cats: dict = collections.OrderedDict()
for e in sorted(d, key=lambda e: (e["category"], e["name"])):
    cats.setdefault(e["category"], []).append(e)
out = ["# Efectele EffectCraft (generat din `effectcraft-cli exec effect.list`)", "",
       (f"Generat automat din EffectCraft {ver} ({len(d)} de efecte). În JSX: "
        "`layer.property(\"ADBE Effect Parade\").addProperty(<nume afișat | id | matchName AE>)`,"),
       ("apoi `efect.property(<nume parametru>)` sau `efect.property(<index de la 1>)`. Meniurile (popup) au valori de "
        "la 1 în JSX."), "Regenerare: `python3 skills/motion-effectcraft/scripts/effects_ref.py`.", ""]
for c, es in cats.items():
    if c in SKIP:
        out.append(f"## {c}\n\n" + ", ".join(e["name"] for e in es) + " (detalii: `effect.list {\"filter\": \"<nume>\"}`)\n")
        continue
    out.append(f"## {c}\n")
    for e in es:
        ps = []
        for p in e["params"]:
            s = p["name"]
            if p.get("options"):
                opts = "/".join(f"{i + 1}={o['label']}" for i, o in enumerate(p["options"][:8]))
                s += f" [{opts}{'…' if len(p['options']) > 8 else ''}]"
            elif isinstance(p.get("default"), list):
                s += "=" + json.dumps(p["default"])
            elif p.get("default") is not None and not isinstance(p.get("default"), dict):
                s += f"={p['default']}"
            if p.get("sliderMin") is not None and p.get("sliderMax") is not None:
                s += f" ({p['sliderMin']}..{p['sliderMax']})"
            ps.append(s)
        out.append(f"- **{e['name']}** `{e['id']}`{' GPU' if e.get('gpu') else ''}: " + "; ".join(ps))
    out.append("")
Path(__file__).resolve().parents[1].joinpath("references", "effects.md").write_text("\n".join(out), encoding="utf-8")
print(f"{len(d)} efecte scrise")
