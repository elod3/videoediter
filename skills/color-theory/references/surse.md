# Surse (citite în octombrie 2026)

Etichete: **standard** (normă), **măsurat** (date), **meserie** (un profesionist cu nume), **teorie** (școală de
gândire, nu lege).

| afirmația din skill | sursa | eticheta |
|---|---|---|
| Raportul de lumină: definiția ASC (key+fill):fill, treptele (2 trepte = 4:1, 3 = 8:1) | Wikipedia „Lighting ratio” | standard |
| Key/fill și key/fundal ca limbaj vizual; fundalul de obicei cu 1-2 trepte sub key în ficțiune; exemplul 8:1 (3 trepte) | Wandering DP, „Lighting Ratios 101” (wanderingdp.com) | meserie |
| Cele 7 contraste: nuanță, clar-obscur, cald-rece, complementar, simultan, saturație, cantitate | Johannes Itten (Bauhaus), aplicat în grading de Tobia Montanari, colorist certificat BMD (tobiamontanari.com, 2025) | teorie |
| Calibrarea pe gri neutru 18% din cauza contrastului simultan | idem | meserie |
| Separarea culorilor, „cel puțin două cadrane pe vectorscop”, cald în lumini / rece în umbre, ordinea expunere → raport → balans → secundare | Cullen Kelly, colorist (Netflix, HBO), „How a Pro Colorist Maximizes Color Separation”, Frame.io Insider, 2024 | meserie |
| Pielea sănătoasă stă într-o bandă îngustă pe linia pielii, indiferent de etnie; spre roșu = congestionat, spre galben = bolnav; excepția luminii colorate; ochii mint (adaptarea cromatică) | Cullen Kelly, „5 Tips for Getting Perfect Skin Tones”, Frame.io Insider, 2020 (actualizat 2023) | meserie |
| Color script ca partitură a emoției, scenă cu scenă | Lou Romano (The Incredibles), ghidul audio MoMA „Pixar: 20 Years of Animation” | meserie |
| Contrast minim pentru text 4,5:1 și 3:1 pentru text mare; contrastul se calculează pe luminanță, nu pe nuanță | W3C WCAG 2.2, SC 1.4.3 | standard |
| Subtitrări albe pe negru pentru lizibilitate maximă; 160-180 de cuvinte pe minut, ~0,3 s pe cuvânt | BBC Subtitle Guidelines | standard |
| Colorfulness și contrastul nu aduc vizualizări în cadrul aceluiași canal | Hitfactor Labs (2026), github.com/HitFactorApp/youtube-thumbnail-color-contrast-study | măsurat |
| Fața crește cu performanța, contrastul nu; ~o treime din cadru; evită roșul / albul / negrul YouTube | vidIQ Research, „YouTube Thumbnail Study: What 500 Breakout Thumbnails Reveal” (2026) | măsurat (ultima recomandare: părerea lor) |
| Ce fac 11 canale mari (separarea subiectului, ~28%, piele pe albastru) | măsurătoarea noastră, `thumbnails-masurat.md` | măsurat |
| Curba S-Log3 (prag 0,01125, pantă 261,5, coduri 95 / 420 pentru negru / gri 18%) și primarele S-Gamut3 / S-Gamut3.Cine | Sony, „Technical Summary for S-Gamut3.Cine/S-Log3 and S-Gamut3/S-Log3”; verificat față de colour-science (github.com/colour-science/colour) | standard |
| Curba V-Log (cut 0,01 / 0,181, b 0,00873, c 0,241514, d 0,598206) și primarele V-Gamut | Panasonic, „V-Log/V-Gamut Reference Manual”; verificat față de colour-science | standard |
| Curba Apple Log (R0, Rt, c, β, γ, δ), primare Rec.2020 | Apple, „Apple Log Profile White Paper” (2023), prin colour-science; Apple Log 2 nu e acoperit | standard |
| Curba de afișare de după conversie (Reinhard extins, gri 18% fix, alb la 6 trepte peste gri) | alegerea noastră: conversie neutră, nu look-ul producătorului | al nostru |
| Componentele unui print: curbă de contrast cu talpă și umăr, plafon, punct de negru, split-tone | Cullen Kelly, „Digital Print Stock Design: A Framework for the Post-Film Era”, SMPTE 2021 (rezumatul); constantele din `style._film` sunt reglajul nostru | meserie + al nostru |
| Halation: lumina reflectată de suport expune din spate stratul sensibil la roșu; halou roșu spre portocaliu-auriu, vizibil pe partea întunecată a marginilor de contrast | Dehancer, „Halation and its simulation” (blog.dehancer.com/articles/halation); digitalproduction.com (2024) | meserie |
| Fereastra de nuanță a pielii în LAB (centru 52°, ±24°) | reglajul nostru, verificat pe pielea / cerul / iarba din `tests/test_color_pro.py` | al nostru |
