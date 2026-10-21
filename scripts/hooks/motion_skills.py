"""Hook UserPromptSubmit (Claude Code, proiectul vedit): când mesajul e despre motion graphics / motor, agentul
primește lista de skill-uri de citit înainte să atingă ceva. Instrucțiunile vin doar din mesajul userului; hook-ul
doar amintește unde e meseria scrisă."""
import json
import re
import sys

WORDS = (r"motion|anima|grafic|titlu|kinetic|tipografi|effectcraft|after effects|\bae_|ae script|reel|short|"
         r"tiktok|efect|glow|3d|camer|cifr|counter|lower third|burst|sweep|motor|blocuri|motion_add|subtitr|"
         r"tranzi|easing|curb|keyframe")


def main() -> None:
    try:
        prompt = json.load(sys.stdin).get("prompt", "")
    except (json.JSONDecodeError, AttributeError):
        return
    if not re.search(WORDS, prompt.lower()):
        return
    ctx = ("vedit / motion graphics: înainte să lucrezi la motion sau la motor, citește skill-urile proiectului "
           "(Skill tool): motion-principles (meseria: timing, curbe, coregrafie, compoziție, ce arată ieftin), "
           "motion-effectcraft (blocurile ae_*, EffectCraft = nivel After Effects, cod JSX verificat în "
           "references/cookbook.md), reels-pro (reels verticale), motion-design (stiluri, ce bloc pe ce moment). "
           "Verifică fiecare bloc pe cadre (motion_preview) înainte de render.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
