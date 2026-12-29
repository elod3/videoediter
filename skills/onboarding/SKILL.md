---
name: onboarding
description: Prima pornire a lui vedit pe un calculator nou (Mac sau Linux). Instalează tot ce trebuie, face un montaj de probă și pune omului 30 de întrebări ca să-i afle gustul (ce clipuri face, ritm, subtitrări, culoare, sunet, motion). Rezultatul e GUSTUL-MEU.md, pe care îl citești înaintea oricărui montaj. Folosește-l când GUSTUL-MEU.md nu există, sau când omul zice „hai să începem”, „instalează”, „setup”, „onboarding”, „vreau să-mi refac gustul”.
---

# Onboarding

Omul tocmai a primit vedit și l-a deschis cu tine. Nu știe nimic despre el. Tu faci instalarea,
îi arăți că merge și afli cum vrea clipurile. Vorbești pe limba lui, scurt, fără termeni tehnici
până nu-i cere el.

Trei etape, în ordinea asta. Spune-i la început, într-o frază, ce urmează și cam cât durează
(instalarea 10–20 de minute, întrebările vreo 10).

## 1. Instalarea

Verifică întâi ce există deja (`uname -s`, `uname -m`, `python3 --version`, `ffmpeg -version`,
`brew --version`). Instalează doar ce lipsește. Explică-i într-un rând fiecare lucru pentru care
îi ceri parola.

**Mac:**
1. Homebrew, dacă lipsește: comanda oficială de pe brew.sh. Îi cere parola de Mac și poate să ceară
   „Command Line Tools”; spune-i să le accepte. Pe Apple Silicon adaugă `/opt/homebrew/bin` în PATH
   (`~/.zprofile`), cum scrie la finalul instalării.
2. `brew install python@3.12 ffmpeg node` (node e doar pentru Chromium-ul motorului de motion,
   dacă `motion_preview` îl cere).
3. Chromium pentru blocurile de motion: `brew install --cask chromium`. Dacă macOS îl blochează
   („nu poate fi verificat”), `xattr -dr com.apple.quarantine /Applications/Chromium.app`.
4. În folderul proiectului:
   ```bash
   python3.12 -m venv .venv && source .venv/bin/activate
   pip install -U pip
   pip install -e '.[whisper,reframe,tts,publish,dev]'
   ```
   Fără `diarize` (cere cont Hugging Face) și fără `server` (site-ul nu-i trebuie).
5. Overlay-urile reale: `vedit-overlays fetch`, dacă merge. **Nu** rula `vedit-sfx fetch` (vezi mai jos,
   la efectele sonore).
6. Blender se instalează singur la primul bloc 3D (`vedit-blender`); nu-l instala acum.

**Linux:** aceiași pași cu managerul de pachete al distribuției (pe Arch: `pacman -S python ffmpeg chromium`).

**Serverul MCP:** `.mcp.json` pornește `vedit-mcp`, care e în `.venv/bin`. Ca să-l găsească Claude
Code, omul trebuie să pornească `claude` cu venv-ul activ. Dacă nu vrea să țină minte asta, schimbă
`command` din `.mcp.json` în calea absolută `<folder>/.venv/bin/vedit-mcp`. Apoi spune-i să iasă din
Claude Code și să-l pornească din nou, ca să se încarce serverul, și să-ți scrie „gata” (sau
„continuăm onboardingul”).

**Verificare:** `make demo`, apoi `pytest -q -x tests/test_render.py` (sau primele teste care trec
repede). Dacă pică ceva legat de Linux (bwrap, VAAPI, căi), notează și mergi mai departe: nu e
blocant pe Mac. Nu raporta „merge” fără să fi randat un clip.

**Montajul de probă:** cu tool-urile vedit, `demo/vlog.mp4` pentru TikTok (pauze tăiate, 9:16,
subtitrări). Dă-i calea fișierului și spune-i să-l deschidă (`open <fișier>` pe Mac). Ăsta e
momentul „aha”; abia apoi treci la întrebări.

## 2. Cele 30 de întrebări

Scopul: un alt editor să poată monta pentru el fără să-l mai întrebe nimic. Pune întrebările în
6 runde de câte 5, cu `AskUserQuestion` (maxim 4 pe apel, deci două apeluri pe rundă) când are
variante clare, sau în chat când e răspuns liber. La fiecare variantă scrie un exemplu concret,
nu un termen („tăieturi la 1–2 secunde, ca la Hormozi”, nu „ritm alert”). Lasă-l mereu să sară o
întrebare. Dacă un răspuns face inutile altele (de ex. nu folosește muzică), sari peste ele.

Între runde, o propoziție despre ce ai înțeles până acum, ca să te corecteze.

**Runda 1 — Cine ești și pentru cine montezi**
1. Ce faci tu: îți montezi clipurile tale, ale clienților, ale firmei?
2. Pe ce platforme ies clipurile (TikTok, Reels, Shorts, YouTube lung, LinkedIn)?
3. Ce tip de clipuri faci cel mai des (vorbit la cameră, podcast, vlog, produs, eveniment, tutorial)?
4. Cine se uită: vârstă, ce caută, în ce limbă?
5. Ce trebuie să facă omul după clip (să urmărească, să cumpere, să sune, nimic)?

**Runda 2 — Gustul, din exemple**
6. Dă-mi 1–3 creatori sau conturi al căror montaj îți place. (Dacă dă linkuri, le folosești mai
   târziu cu `reference-style`; acum doar notezi.)
7. Ce te enervează la clipurile altora (prea multe efecte, subtitrări care sar, muzică tare...)?
8. Trei cuvinte pentru cum vrei să se simtă clipurile tale.
9. Mai degrabă curat și calm, sau încărcat și energic? (scală 1–5)
10. Cât de lungi să fie de obicei (sub 30 s, 30–60 s, 1–3 min, mai lungi)?

**Runda 3 — Ritm și tăieturi**
11. Pauzele și „ăăă”-urile: le tai pe toate, doar pe cele lungi, sau las vorbirea naturală?
12. Cât de des schimb cadrul (zoom, unghi, B-roll): la 1–2 s, 3–5 s, doar când are sens?
13. Primele 2 secunde: încep direct cu fraza cea mai tare, cu o întrebare, cu un text pe ecran?
14. Jump cut-urile (zoom mic pe tăietură) îți plac, sau le vrei ascunse?
15. Finalul: CTA vorbit, text, logo, sau se termină brusc?

**Runda 4 — Text și subtitrări**
16. Subtitrări: deloc, discrete jos, mari pe centru, cuvânt cu cuvânt?
17. Cuvintele-cheie evidențiate (culoare, mărime) sau totul la fel?
18. Majuscule, litere normale sau mixt?
19. Un font anume (al brandului) sau aleg eu? Dacă are, numele și unde e fișierul.
20. Emoji și iconițe în text: da, rar, niciodată?

**Runda 5 — Culoare, sunet, motion**
21. Culorile brandului (coduri hex sau un link la site/logo de unde le iau).
22. Look-ul imaginii: natural, cald, rece, contrastat „de film”, luminos și curat?
23. Muzică: deloc, discretă sub voce, în față; ce gen?
24. Efecte sonore (whoosh pe tranziții, pop pe text): da, puține, deloc?
    **Înainte de întrebarea asta, spune-i sincer, cu vorbele tale:** efectele sonore din vedit sunt
    slabe acum. Nu există încă o bibliotecă de sunete bună; cele generate sunt sintetizate și nu sună
    profesionist. Autorul lui vedit o să cumpere o bibliotecă pe viitor, dar până atunci nu recomandă
    efecte sonore. Dacă are el sunetele lui (un pachet cumpărat, un folder), atunci merg: le importi cu
    `vedit-sfx import <folder> --license "<de unde le are>"` și le folosești pe alea. Notează în gust: „efecte sonore: doar din
    biblioteca mea” sau „fără efecte sonore până la biblioteca nouă”. Fără bibliotecă proprie, nu pune
    efecte sonore în montaje, chiar dacă un skill le sugerează (de ex. `reels-pro`, `motion-graphics`).
25. Grafice animate (titluri, liste, cifre care cresc, hărți): multe, doar la cifre, deloc?

**Runda 6 — Cum lucrăm**
26. Cum filmezi: telefon, cameră, în ce format (vertical/orizontal), cu ce microfon?
27. Unde ții filmările (folder) și unde vrei clipurile gata?
    Întreabă și dacă lucrează în DaVinci Resolve (sau Final Cut). Dacă da, notează în gust și spune-i
    cum merge dus-întorsul: tu scrii montajul cu `resolve_export` (fișier .fcpxml), el îl deschide cu
    File > Import > Timeline; după ce taie / mută în Resolve, File > Export > Timeline în format
    FCPXML 1.9 și îți dă calea, iar tu îl aplici cu `resolve_import`. Din Resolve vin tăieturile,
    ordinea, viteza și B-roll-ul; încadrarea, subtitrările și efectele rămân în vedit. Pentru a termina
    tot montajul în Resolve, cu efecte și subtitrări pe piste separate: `handoff_export`.
28. Înainte de final vrei să vezi ceva: un storyboard (pagină cu cadrele montajului, înainte de
    randare; skill `storyboard`), un preview randat, amândouă, sau direct finalul?
29. Ce nu am voie să fac niciodată (să tai anumite lucruri, să pun muzică cu drepturi, să schimb
    culorile logo-ului...)?
30. Ceva ce n-am întrebat și ar trebui să știu?

## 3. GUSTUL-MEU.md și proba de gust

Scrie `GUSTUL-MEU.md` în rădăcina proiectului (e în `.gitignore`). Nu copia întrebările: traduce
răspunsurile în reguli de montaj pe care le poate aplica un editor, cu valori concrete acolo unde
skill-urile au praguri (de ex. „pauze peste 0,4 s tăiate”, „subtitrări 2–3 cuvinte, centru, bold,
cuvântul-cheie în #F2C14E”, „muzica la -24 LUFS sub voce”). Structura:

```markdown
# Gustul meu
_actualizat: <data>_

## Pe scurt
<3–4 rânduri: ce clipuri, pentru cine, cum se simt>

## Reguli
### Format și lungime
### Ritm și tăieturi
### Hook și final
### Subtitrări și text
### Culoare
### Sunet și muzică
### Motion
### Cum lucrăm (filmare, foldere, storyboard / preview)

## Niciodată
## Referințe (creatori, linkuri)
## Note din montaje
<se completează după fiecare montaj: ce a cerut să schimb>
```

Dacă a dat culori și font de brand, salvează-le și în vedit: `client_profile` / `client_system`
(skill `client-system`), cu numele lui ca client.

**Proba de gust:** refă montajul de probă pe `demo/vlog.mp4` după `GUSTUL-MEU.md`. Arată-i-l lângă
primul și întreabă: „E mai aproape? Ce ai schimba?” Fiecare răspuns devine o regulă în fișier. O
singură rundă de corecturi e destul; restul se învață la montajele reale.

La final spune-i, în 3 rânduri, cum lucrează de acum: îți dă calea unui clip și ce vrea („fă un
reel din ~/Movies/x.mov”), iar tu ții cont de gustul lui. Dacă vrea să schimbe ceva în gust, îți
spune și actualizezi fișierul.

## După onboarding (la fiecare montaj)

- Citește `GUSTUL-MEU.md` înainte de pasul „Plan” din `video-editor-core`. Regulile lui bat valorile
  implicite din skill-uri; o cerere explicită din chat bate gustul.
- Când îți corectează un montaj și corectura e despre gust (nu despre clipul ăla), adaug-o la
  „Note din montaje” și, dacă se repetă, mut-o în „Reguli”.
