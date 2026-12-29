"""Hook UserPromptSubmit (Claude Code, proiectul vedit): când mesajul e despre motion graphics / motor, agentul
primește lista de skill-uri de citit înainte să atingă ceva. Instrucțiunile vin doar din mesajul userului; hook-ul
doar amintește unde e meseria scrisă."""
import json
import re
import sys

WORDS = (r"motion|anima|grafic|titlu|kinetic|tipografi|effectcraft|after effects|\bae_|ae script|reel|short|"
         r"tiktok|efect|glow|3d|camer|cifr|counter|lower third|burst|sweep|motor|blocuri|motion_add|subtitr|"
         r"tranzi|easing|curb|keyframe")
COLOR = r"culo|color|contrast|grading|grade|\blut\b|piel|thumbnail|tumbnail|copert|cover|palet|satura|lumin"
SOUND = r"sunet|sound|sfx|whoosh|muzic|music|audio|mix|voce|volum|bass|impact"
# agenția: clientul, reviziile, filmarea, drepturile, cifrele, originalitatea
AGENCY = (
    (r"client|brand|sistem|ca data trecut|recunoasc", "client-system (ce repetăm la fiecare clip al clientului; "
     "client_link + client_system apply)"),
    (r"revizi|feedback|notițe|notite|modific|\d:\d\d|v2\b|aprob", "client-review (rundele, notițele cu timp; "
     "review_notes)"),
    (r"filma|filmez|filmat|footage|lavalier|microfon|ecou|întuneca|intuneca|ars[ăa]?\b|fereastr", "shoot-guide "
     "(footage_check + pagina de filmare pentru client)"),
    (r"licen|copyright|drepturi|spotify|piesa|melodi|trend", "music-rights (ce muzică e voie pe cont business)"),
    (r"cifre|views|vizualiz|insights|analytics|statistic|retenți|retenti|a mers|n-a mers|raport", "performance-loop "
     "(perf_record / perf_report)"),
    (r"tăiet|taiet|taie|montaj|ritm|sacadat|sare\b|jump|punch|pauz|b-?roll|j-cut|l-cut", "edit-theory (unde și de "
     "ce tai, tăietura ascultată pe sunet, punch-in, lungimea cadrelor; verificare: cut_check)"),
    (r"font|tipografi|text|titlu|subtitr|majuscul|se cite|zon[ăa] sigur|safe", "typography (mărimea pe telefon, "
     "ierarhia, perechile de fonturi, zonele sigure; verificare: frame_check)"),
    (r"încadr|incadr|reframe|crop|cadr|vertical|9:16|headroom|compozi|capul|fața|fata\b", "composition (linia "
     "ochilor, aerul de deasupra capului, mărimea feței; verificare: frame_check)"),
    (r"hook|retenți|retenti|pleac|plictis|nu ține|nu tine|viral|poveste|story|început|inceput|final", "retention "
     "(promisiunea din hook, mijlocul, finalul; graficul de retenție pe montaj: retention_map)"),
    (r"repost|viral al|descărca|descarca|stock|reacți|reacti|compila|original", "originality (ce e transformare "
     "reală)"),
)


def main() -> None:
    try:
        prompt = json.load(sys.stdin).get("prompt", "")
    except (json.JSONDecodeError, AttributeError):
        return
    low = prompt.lower()
    extra = []
    if re.search(COLOR, low):
        extra.append("color-theory (contrastul, grading-ul, pielea pe vectorscop, thumbnailuri măsurate; verificare: "
                     "color_check)")
    if re.search(SOUND, low):
        extra.append("sound-theory (straturile lui Murch, mascarea, sincronizarea, telefonul, loudness; verificare: "
                     "mix_check după sfx_auto)")
    extra += [skill for pat, skill in AGENCY if re.search(pat, low)]
    if not re.search(WORDS, low):
        if extra:
            ctx = "vedit: înainte să lucrezi, citește skill-urile proiectului (Skill tool): " + "; ".join(extra) + "."
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}},
                             ensure_ascii=False))
        return
    ctx = ("vedit / motion graphics: înainte să lucrezi la motion sau la motor, citește skill-urile proiectului "
           "(Skill tool): motion-principles (meseria: timing, curbe, coregrafie, compoziție, ce arată ieftin), "
           "motion-effectcraft (blocurile ae_*, EffectCraft = nivel After Effects, cod JSX verificat în "
           "references/cookbook.md), reels-pro (reels verticale), motion-design (stiluri, ce bloc pe ce moment). "
           "Verifică fiecare bloc pe cadre (motion_preview) înainte de render."
           + (" Și: " + "; ".join(extra) + "." if extra else ""))
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
