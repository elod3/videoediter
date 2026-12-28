# Cercetare și măsurători (25 dec 2026)

Laptop cu Iris Xe, fără placă dedicată. Godot 4.8-stable, Forward+.

- 60 de cadre 1080×1920 cu alfa: ~5,6 s de randare, ~9 s cu pornire. Blenderul (EEVEE) stă la ~5 s pe *un* cadru.
- `--headless` nu desenează nimic (driver video gol). Merge într-un `kwin_wayland --virtual`: un ecran care nu există,
  dar cu placa video adevărată. Fără kwin: `xvfb-run` cu OpenGL pe procesor, mult mai lent.
- Un `SubViewport` randează la orice mărime, indiferent de fereastră. `--fixed-fps` leagă timpul de cadru.
- Alfa: alb la opacitate 64 / 128 / 191 a ieșit 137 / 188 / 225. Deci 3D-ul iese înmulțit cu alfa în spațiu *liniar*
  și abia apoi codat sRGB. Shaderul din `_driver.gd` desparte culoarea; altfel marginile ies închise.
- `quit()` nu închide mereu procesul (observat cu un `.glb` mare): driverul scrie `ok`, iar vedit îl oprește.
- `GPUParticles3D` cu `particle_flag_rotate_y` ține hârtiile în picioare; confetti e scris ca funcție de timp.

Realismul (aceeași zi):

- SDFGI pătează negru clădirile cu pereți subțiri: scos. HDRI + SSIL + SSAO + SSR arată bine și e mai rapid.
- Exporturile de arhitectură pot veni fără normale (casa Arcadian): fără ele lumina iese moartă. Se calculează la încărcare.
- Motion blur: media în liniar, pe 16 biți, a 6 momente din obturator. `blend_add` înmulțește singur cu alfa.
- Muchiile unui model de 1,25 milioane de triunghiuri: 7 s în numpy.
- Fab are o căutare publică nedocumentată (`/i/listings/search`); poate dispărea, iar atunci restul surselor merg.

Surse: docs.godotengine.org (Creating movies, SubViewport, command line), SHA256 de pe pagina release-ului
github.com/godotengine/godot/releases/tag/4.8-stable.
