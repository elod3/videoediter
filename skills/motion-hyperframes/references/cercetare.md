# Cercetare și măsurători (25 dec 2026)

Hyperframes 0.10.71 (HeyGen, Apache-2.0), Node ≥ 22.19, 118 MB cu tot cu dependențe.

- 60 de cadre 1080×1920 PNG cu alfa: ~5 s, în bwrap, fără rețea. Un singur cadru: ~3 s.
- Instalat cu `npm ci --ignore-scripts` din `vedit/motion/hf/package-lock.json`: fiecare pachet are suma fixată.
- Telemetria e oprită mereu (`HYPERFRAMES_NO_TELEMETRY`, `DO_NOT_TRACK`) și oricum nu are rețea.
- `--format png-sequence` scrie `frame_000001.png…`; vedit le renumerotează de la `00000.png`.
- Chromium refuză căile lungi de socket: `TMPDIR` trebuie să fie `/tmp`.
- Aceeași treabă ca motorul HTML al lui vedit (Chromium + GSAP). Ce aduce în plus: pagini libere, proiecte și
  catalogul lor. Pentru blocurile existente nu e motiv de mutat.

Surse: hyperframes.heygen.com (docs), github.com/heygen-com/hyperframes, `hyperframes render --help`.
