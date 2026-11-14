---
name: client-system
description: Sistemul vizual și sonor al fiecărui client al agenției, adică ce repetăm în fiecare clip ca omul să recunoască contul înainte să citească numele. Acoperă culoarea dominantă și accentul, stilul de motion, subtitrările, sunetul, thumbnailul, hook-urile care au mers și regulile clientului. Folosește-l la PRIMUL proiect al unui client (îl construiești și îl salvezi cu `client_system save`) și la începutul ORICĂRUI proiect nou al lui (`client_link` + `client_system apply`). Folosește-l și când clientul spune „să arate ca data trecută”, „să se vadă că suntem noi” sau „brandul nostru”.
---

# Sistemul clientului

Canalele mari au fiecare un singur sistem, pe care îl repetă: Veritasium e aproape negru cu un singur accent,
Dan Koe e alb-negru, iar MKBHD are fundal albastru cu un singur roșu (am măsurat 132 de thumbnailuri, vezi
`color-theory/references/thumbnails-masurat.md`). Cercetarea de brand spune același lucru. Jenni Romaniuk
(Ehrenberg-Bass) numește aceste elemente **active distinctive**: semne care trimit la brand fără nume. Un activ
contează doar dacă e **cunoscut** (mulți îl leagă de brand) și **unic** (nu trimite la un concurent). Devine
cunoscut doar dacă îl folosești de fiecare dată.

Pentru agenție, asta înseamnă că fiecare clip al aceluiași client folosește același sistem. Un efect nou
„fain” care rupe sistemul strică mai mult decât ajută.

## 1. Ce intră în sistem

| parte | ce alegi | de unde vine |
|---|---|---|
| **culoarea** | dominanta (fundaluri, ~60%) + UN accent (~10%) | din ce filmează (lumina, haina, produsul) sau din brandul real; `motion_style(palette="auto")` |
| **stilul de motion** | un pachet (`motion_blocks`), maximum 2-3 blocuri „semnătură” | skill motion-design |
| **subtitrările** | stilul, fontul, culoarea cuvântului-cheie | `brand_captions`, skill captions-and-text |
| **sunetul** | cât de tare e muzica sub voce, cât de des apar efecte, ce fel de efecte | skill sound-theory (ex. Iman: muzica la −22 dB, efecte rare și grele) |
| **thumbnailul** | fundalul, cine/ce e în față, accentul, câte cuvinte | skill thumbnail; o frază în `thumbs` |
| **hook-urile** | tipurile care au mers la el | din `perf_report` (skill performance-loop) |
| **regulile** | ce vrea și ce nu, cu vorbele lui („fără emoji”, „mereu cu prețul”) | din brief și din revizii |
| **conturile** | tipul fiecărui cont: business / creator / personal | decide ce muzică e voie (skill music-rights) |
| **rundele** | câte runde de revizie sunt incluse (implicit 2) | din contract (skill client-review) |

**Logo-ul** stă mic în colț sau la final. Un intro de brand la început taie din vizualizări, iar `reel_check`
îl marchează P1 pe reels.

## 2. Cum îl construiești (primul proiect)

1. `client_link(project, "nume-client")`.
2. Montează primul clip normal. Alegi stilul, paleta și subtitrările în timp ce îl faci.
3. Când clientul aprobă versiunea:
   ```
   client_system(project, "save", fields='{"accounts": {"instagram": "business", "tiktok": "business"},
     "sound": "muzica la -22 dB sub voce, efecte doar pe cifre", "thumbs": "fundal închis, fața în dreapta,
     un cuvânt galben", "rules": ["fără emoji", "prețul mereu pe ecran"], "rounds": 2}')
   ```
   Salvarea ia singură din proiect stilul, paleta, subtitrările și kitul de brand.

## 3. Cum îl folosești (orice proiect nou)

1. `client_link`, apoi `client_system(project, "apply")`. Se pun stilul, paleta, subtitrările și kitul de brand.
2. Citește ce întoarce la „de respectat” (sunet, thumbnail, reguli) și ține-te de el.
3. **Variezi conținutul, nu sistemul.** Hook-ul, povestea și momentele sunt noi la fiecare clip; culorile,
   tipografia și felul în care sună rămân aceleași.
4. După postare, ce merge intră înapoi în sistem: `hooks` se completează din `perf_report`.

## 4. Când schimbi sistemul

Rar, cu motiv și cu clientul de acord: un rebrand, o nișă nouă sau cifre care arată clar că nu merge (cel
puțin 5-6 postări, nu una). Schimbarea se face o dată și complet, nu câte puțin în fiecare clip.

## Greșeli

- un stil nou la fiecare clip „ca să nu fie plictisitor”: omul nu mai recunoaște contul;
- trei culori de accent: niciuna nu mai e accent;
- culoarea brandului pusă peste tot (fundal, text, chenar): devine fundal, nu mai e semn;
- copiat sistemul altui creator (ex. galbenul lui Hormozi): nu e unic, deci trimite la el, nu la client.

Sursele: `references/surse.md`.

## Rețete: clipul aprobat devine model

Sistemul spune cum arată clientul. **Rețeta** spune cum e construit un clip care a mers: ce bloc, la ce parte din
durată, cât ține, cu ce setări și ce sunet, plus aspectul (stil, paletă, subtitrări, culoare, nivelul muzicii).
Fără texte și fără filmări: conținutul rămâne al clipului lui.

- După ce clientul aprobă un clip (sau după ce cifrele arată că a mers): `client_recipe(save, name="reel-sfat")`.
- La clipul următor de același tip: `client_recipe(apply, name="reel-sfat")` pune aspectul și îți dă scheletul.
  Îl urmezi cu conținutul nou: aceleași blocuri, în aceeași ordine, pe cuvintele-lovitură ale clipului nou
  (`reel_plan`). Dacă clipul nou e mai lung sau mai scurt, păstrezi părțile din durată, nu secundele.
- O rețetă pe tip de clip (sfat, testimonial, anunț), nu una pentru tot. Două-trei pe client ajung.
- Rețeta e un punct de plecare. Un clip care repetă identic scheletul celui dinainte începe să arate a șablon:
  schimbă un element la fiecare clip (hook-ul, ordinea a două blocuri).
