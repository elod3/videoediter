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
