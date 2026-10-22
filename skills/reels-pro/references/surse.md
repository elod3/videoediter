# Surse

Căutările web au dat în mare parte pagini de blog și cursuri; separ ce e primar de ce e secundar. Cifrele din
SKILL.md vin din analiza cadru cu cadru a referințelor (`breakdown-*.md`); sursele de mai jos sprijină principiile.

## Primare / oficiale
- Adobe, „Text behind subject” cu Object Mask în Premiere Pro (text între două copii ale clipului, masca pe
  opacitatea celei de sus, urmărire înainte/înapoi): https://www.adobe.com/learn/premiere-pro/web/text-behind-subject-object-mask
- Material Design 1, durate și easing (mobil 300 ms, tabletă +30%, desktop 150-200 ms; easing standard pentru
  funcțional, emfatic pentru stilizat): https://m1.material.io/motion/duration-easing.html
- Material Design 3, curbe de easing („emphasized decelerate” = cubic-bezier(0.05, 0.7, 0.1, 1.0)):
  https://api.flutter.dev/flutter/material/Easing/emphasizedDecelerate-constant.html
- Frank Thomas & Ollie Johnston, *The Illusion of Life* (1981), cele 12 principii (anticipation, follow through,
  slow in/slow out): https://en.wikipedia.org/wiki/Twelve_basic_principles_of_animation
- Walter Murch, *In the Blink of an Eye* (regula celor șase: emoție 51%, poveste 23%, ritm 10%, privire 7%, plan 2D 5%,
  spațiu 3D 4%; cifrele sunt popularizate de comentatori, nu din carte, tratează-le ca euristică):
  https://nofilmschool.com/2016/11/6-rules-good-cutting-according-oscar-winning-editor-walter-murch
- Motion blur și unghiul de obturator (180° = punct de pornire, nu lege; sursă contrară):
  https://www.wipster.io/blog/debunking-the-180-degree-shutter-rule

## Secundare (blog, ghiduri; verifică pe tine)
- Ierarhie tipografică: trei niveluri, raport de mărime și greutate, perechi serif/sans:
  https://www.toptal.com/designers/typography/typographic-hierarchy și https://linearity.io/blog/typography-in-design/
- Principiile animației aplicate în After Effects (overshoot 20-50% peste real, 2-4 cadre de anticipare, Graph Editor):
  https://claudeskills.info/skills/dylantarre/animation-principles/video-motion-graphics/ (colecție comunitară; cifrele diferă
  între ghiduri, le-am folosit doar ca ordin de mărime, nu ca regulă)
- Pattern interrupts și retenție: https://joyspace.ai/pattern-interrupt-reset-attention-span și
  https://adamconnell.me/improve-video-retention-social-media/ (surse de marketing: „la fiecare câteva secunde”; 5-8 s în
  briefurile de freelanceri; NU există o cifră solidă de „taie la 2-3 s”. Cifra de 1,8-3 s/scenă din SKILL.md vine din
  referințele analizate, nu din aceste surse)
- Sound design: whoosh pe mișcare, pop pe text, impact pe accent; „dacă totul face pop, pare supraprocesat”;
  tăcere > 1,5 s în short-form face spectatorul să creadă că s-a blocat (aceleași pagini de mai sus).
- Kinetic typography, introducere: https://www.linearity.io/blog/kinetic-typography/

## Ce n-am găsit
- Nicio sursă publică despre Milad Aslani (căutarea a dat doar un omonim fără legătură). Tot ce știm despre stilul lui e din
  clipul descărcat.
- Nicio sursă solidă despre „ce îi separă pe editorii lui Iman Gadzhi de slop” dincolo de analiza clipurilor: concluziile
  (puține elemente, contrast de registre, sunet pe lovitură, culoare per scenă) sunt din observație, nu citate.

## Ce pun editorii lui Iman pe ecran (măsurat, 22 oct 2026)

7 clipuri Iman Gadzhi (câte 4 min), vocea separată cu Demucs și transcrisă (faster-whisper), textul de pe ecran
citit cu tesseract la fiecare 0,5 s și potrivit cu cuvintele rostite în ±3 s. Un clip (WO-Gl6-6gLE) are subtitrări
pe tot și a fost scos. Rămân 69 de texte pe ecran în 6 clipuri.

| ce | rezultat |
|---|---|
| cuvinte rostite pe ecran | 14% în total; **28%** din cuvintele cu sens urmate de o pauză > 0,25 s, față de 14% fără pauză |
| lungimea cuvântului | nu prezice (13-18% pe toate lungimile) |
| cuvintele temei (repetate de 5+ ori) | 17% față de 15% |
| mărimea textului | 22% un cuvânt, 39% 2-4 cuvinte, 39% 5+ (fraze, enumerări) |
| cât stă pe ecran | mediana 3,5 s (quartile 1,7-6,7) |
| când apare | mediana +1,0 s după primul cuvânt rostit din el (quartile 0-2,9) |
| alegerea `reel_plan` (un cuvânt pe fereastră de 6 s, doar unde editorii au pus text) | scorul vechi (după lungime) 25%, cel nou 33%; pe 8 s: 21% → 32% |

Limite: OCR-ul greșește pe fundalurile lor grafice (potrivește „in”, „and” cu zgomot), eșantionul e mic (84 de
ferestre). Câștigul e real, dar modest: `reel_plan` rămâne schelet, nu decizie.
