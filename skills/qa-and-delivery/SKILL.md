---
name: qa-and-delivery
description: Verificarea finală înainte de livrare către client - rulează QA obiectiv, repară problemele, decide când video-ul e gata. Folosește la finalul oricărei editări.
---

# QA & livrare

> Înainte de `qa_check`: `reel_check(path=<render>)` (regulile de slop: static, elemente mari suprapuse,
> fără sunet, fața acoperită). Un P0 acolo = nu predai.

1. `render(preview=false)` → `qa_check()`.
2. Pentru fiecare problemă din `issues`:
   | Problemă | Fix |
   |---|---|
   | durata ≠ timeline | re-randează o dată; dacă persistă, raportează bug |
   | loudness în afara țintei | verifică dacă e muzică prea tare (`music_set` mai jos), re-randează |
   | true peak > -0.5 | scade `volume_db` la muzică cu 3 dB |
   | cadre negre | găsește clipul la acel timp (`timeline_view`) și `clip_trim` / `clip_remove` |
   | liniști > 1.5s | `range_remove` pe intervalul respectiv (e timp de timeline) |
3. Maxim 3 bucle. După a treia, livrează cu lista problemelor rămase.
4. Verificările de meserie (măsurate, nu „mi se pare”):
   - `cut_check`: nicio tăietură în mijlocul unui sunet, finalul nu e tăiat pe ultimul cuvânt (skill `edit-theory`).
     Ce e P1 apare și în `qa_check`, la `cuts`;
   - `frame_check` pe hook, pe un cadru cu grafică și pe unul cu subtitrări: fața unde trebuie, textul destul de
     mare, cu contrast, în afara interfeței aplicației (skill-urile `composition`, `typography`);
   - `color_check` pe un cadru cu fața și `mix_check` după sunet;
   - cifrele de pe ecran: `numbers_check` pe sursa lor;
   - primele 2 secunde au hook (`reel_check`) și durata respectă brief-ul.
5. Raport final: cale, durată, format, 3-5 bullet-uri cu ce s-a făcut, probleme rămase.

## Calitate pe Instagram (nov 2026)

Un fișier 1080x1920 „HD” poate arăta prost pe Instagram. Clipul Ty Gibson pt Rise Up a ieșit HD din vedit și a
arătat a terci în aplicație. Cauzele, în ordinea în care contează:
1. **Sursa.** Podcastul de pe YouTube luat la 1080p / 0,8 Mbps, decupat vertical: în cadru intrau ~600 px, mărite la
   1080. Același episod exista în 4K / 13 Mbps. La orice sursă de YouTube: `yt-dlp -F`, apoi cea mai mare rezoluție
   (`-f 'bv*[height>=2160]+ba/bv*+ba'`). `reel_check` dă P1 când imaginea e mărită peste 1,5x sau sursa e sub
   0,04 biți/pixel.
2. **Instagram recomprimă tot** și ține clipul la calitate mai mică cât are puține vizualizări (Mosseri, 2024).
   Nu poți plăti ca să scapi de asta; poți doar să-i dai cea mai curată imagine. Mărirea și artefactele sursei se
   văd de două ori după recomprimarea lor.
3. **La urcare:** din aplicație, cu „Upload at highest quality” pornit (Settings → Data usage and media quality),
   pe Wi-Fi, fără filtre sau editări în aplicația Instagram. Spune-i asta omului care postează.
4. **Fișierul:** 1080x1920, H.264 High, yuv420p, bt709, fps-ul sursei, ~8-12 Mbps. Fără 4K (IG îl scalează el, mai
   prost) și fără `unsharp` sau grain puternic peste o sursă slabă: ascuțirea scoate artefactele în față, iar
   encoderul IG le transformă în blocuri.

## Brand și livrare

- **Brand** doar dacă clientul a dat logo / culori / font / intro-outro (sau brief-ul o cere). Aplică-l ÎNAINTE de
  preview, ca să-l vezi o dată cu `frames_look(asset="render:preview")`:
  - `brand_logo`: colțul opus textului de pe ecran (implicit `tr`); `scale` 0.08-0.15, `opacity` 0.7-0.9.
    Pe 9:16 evită `br` (acolo stau butoanele TikTok/Reels).
  - `brand_captions`: text deschis + contur închis (sau invers). La karaoke `highlight` = culoarea de accent a brandului.
  - `brand_intro_outro`: doar clipuri date de client; durata livrată crește (`qa_check` ține cont).
- **Livrare pe platformă**: în loc de `render(preview=false)`, `export_preset(platform)` pentru fiecare platformă
  cerută (fișiere `<platform>.mp4`). Citește `warnings`: format schimbat → `auto_reframe` și re-export;
  durată peste limită → scurtează sau spune-i clientului. Aceleași reguli pentru `qa.issues` ca mai sus.
- **Mai multe platforme odată:** `export_all("reels,shorts,tiktok")` (sau cu `youtube`, `instagram_feed`).
- **Predare către un editor uman:** `handoff_export()` scrie în `renders/handoff/` montajul ca FCP 7 XML (+
  `montaj.fcproj` pentru FilmCraft), cu clipurile, blocurile de motion și subtitrările pe piste separate. Spune-i
  omului ce scrie la final în `CITESTE.txt` (ce nu a trecut).
- **Testare de hook:** `hook_variants("12.4-15.6,40-43.2", preview=false)` = 2-4 versiuni cu alt început, pentru Trial
  Reels / A-B; montajul principal rămâne. Spune-i omului care e varianta principală și care sunt testele.
- `captions_export(fmt="srt")` când se livrează pe YouTube / LinkedIn (subtitrări încărcate separat) sau la cerere.
  Implicit `standard="netflix"`: fișierul se reface din cuvinte (42 caractere, 2 rânduri, 5/6–7 s, max 20 caractere/s,
  2 cadre pauză, lipit de tăieturi), pentru că bucățile de 2-3 cuvinte de pe reel sunt prea rapide ca CC. `children`
  pentru conținut de copii (17 caractere/s); `standard=""` doar dacă clientul vrea exact ce e pe ecran. Citește
  `issues` (de obicei vorbire foarte rapidă) și spune-le omului. `captions_check` arată și flash-urile din reel.
  Surse: `skills/captions-and-text/references/standarde.md`.
- Thumbnail / copertă: skill `thumbnail` (`thumbnail_variants`, alegi din planșă); `thumbnail_export` doar pentru unul rapid.
- Postarea pe conturile clientului: skill `postare` (pregătești pachetul, omul cere publicarea).
