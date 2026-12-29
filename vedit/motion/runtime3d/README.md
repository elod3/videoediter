# runtime3d: scenele ilustrate (blocurile `ill_*`)

- `three.min.js`, `GLTFLoader.js`, `SkeletonUtils.js`: three.js **0.147.0** (MIT, `LICENSE-three`), ultima versiune cu
  build clasic (fără module ES: paginile se deschid din `file://`). Luate din pachetul npm `three@0.147.0`, integritate
  `sha512-LPTOslYQXFkmvceQjFTNnVVli2LaVF6C99Pv34fJypp8NbQLbTlu3KinZ0zURghS5zEehK+VQyvWuPZ/Sm8fzw==`.
- `ill.js`: lumea monocromă, personajul cu animații programate pe timp (determinist), camera, etichetele.
- Personajul NU e în repo (7,6 MB): `UAL1_Standard.glb` din Universal Animation Library de Quaternius (**CC0**,
  quaternius.com), manechinul fără față + 43 de animații. Implicit în `~/.local/share/vedit/ill/`, altfel
  `VEDIT_ILL_MODEL`. Fără el, blocurile `ill_*` dau o eroare clară, restul motorului merge.
