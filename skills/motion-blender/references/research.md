# Cercetare: Blender ca motor de motion în vedit (27 oct 2026)

## Cum se rulează Blender fără ecran
- Fermele de randare (Flamenco, Deadline) rulează `blender -b` ca proces separat; așa face și vedit. Un crash
  într-o scenă nu oprește serverul MCP.
- Modulul `bpy` de pe PyPI e tot Blender, dar e legat de o singură versiune de Python. vedit rulează pe 3.14, deci
  nu se potrivește.
- Steagurile folosite (din `blender --help`, 5.2.1): `-b` (fără interfață), `--factory-startup` (fără preferințele
  omului), `-noaudio`, `-Y`/`--disable-autoexec` (scripturile din .blend nu pornesc singure), `--offline-mode`
  (fără internet, peste preferință), `--python-exit-code` (codul de ieșire la o excepție).
- Măsurat pe laptop (Intel Iris Xe, 8 GB): EEVEE și Cycles merg amândouă fără ecran, cu film transparent →
  PNG RGBA. 540×960: EEVEE ~3,5 s pe cadru cu compilarea shaderelor, Cycles 32 eșantioane ~3,7 s.
  1080×1920 EEVEE cu raytracing la rezoluție întreagă și 48 de eșantioane: ~5-6 s pe cadru.
- Raytracing-ul EEVEE la jumătate de rezoluție (implicit) dă margini în trepte pe metal (văzut pe inelul de
  crom). La rezoluție întreagă cu denoise, marginile sunt curate.

## Descărcare și verificare
- download.blender.org/release/Blender5.2/: arhive linux-x64 (.tar.xz), macos-arm64 (.dmg), windows-x64/arm64
  (.zip), plus `blender-5.2.3.sha256`. Blender 5.2 nu mai are build pentru Mac Intel.
- vedit fixează în cod SHA256-urile versiunii LTS 5.2.3. Pentru altă versiune ia fișierul .sha256 de pe același
  server (HTTPS).

## Culoare: Standard vs AgX
- Blender 4.0 a făcut AgX implicit în locul Filmic (wiki.blender.org/release_notes/4.0/color_management).
- AgX e o transformare de tonuri: duce culorile luminoase spre alb, ca filmul. Un hex de brand iese altfel.
  Standard e trecere directă spre ecran, deci culoarea aleasă = culoarea randată (fir blenderartists „AgX changes
  hue”; github.com/EaryChow/AgX). De aici regula: Standard pentru grafică de brand, AgX pentru fotorealism.

## Lumină și materiale (măsurat pe grile de probă, 12 variante)
- Crom: pe HDRI-ul `studio` fața literelor iese neagră (reflectă partea întunecată a studioului); pe `city` se
  vede forma. Cupru: `studio` rotit la 90° (ferestrele din lateral). Vopsea: lumina `three_point(0.5)`; la 1,4 se
  arde spre roz.
- HDRI-urile vin cu Blender (`datafiles/studiolights/world`: studio, city, courtyard, forest, interior, night,
  sunrise, sunset). Sunt fotografii reale, deci reflexiile arată ca o cameră adevărată.

## Siguranță
- `.blend`-urile pot conține scripturi care pornesc la deschidere; Blender le ține oprite implicit, iar vedit
  pune oricum `-Y`.
- Codul bpy e Python: pe Linux rulează în bwrap (fără rețea, home ascuns, scriere doar în folderul de lucru).
  Testul `test_sandbox_hides_home_and_network` verifică asta.
