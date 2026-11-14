---
name: retention
description: Structura atenției într-un clip și citirea graficului de retenție, ca la un producător de canal mare. Acoperă cele trei momente în care pleacă oamenii (primele secunde, mijlocul, finalul anunțat), hook-ul ca promisiune ținută (nu ca truc), golul de informație și de ce o buclă deschisă trebuie închisă, scara mizelor și re-angajarea la intervale, ordinea „arată înainte să explici”, finalul abrupt și bucla, și cum pui curba din YouTube Studio / Instagram Insights peste montaj ca să vezi CE a făcut oamenii să plece sau să revadă. Unealta e `retention_map`; hook-ul îl verifică `reel_check`. Citește-l la planul oricărui clip (înainte de tăieturi), când alegi ordinea fragmentelor, la `hook_teaser` / `hook_variants` / `highlights_find`, la 48-72 h după o postare și când un clip „nu ține”, „pleacă lumea la început”, „are views puține” sau „e plictisitor la mijloc”.
---

# Retenție și poveste

Un clip nu e văzut „de la cap la coadă”: e văzut atât timp cât secunda următoare pare să merite. Montajul nu poate
face un subiect slab interesant, dar poate pierde un subiect bun. Skill-ul ăsta e despre cum să nu-l pierzi și
cum afli, din cifre, unde l-ai pierdut.

Teoria e în `references/teorie.md`, sursele în `references/surse.md`. Metricile pe platforme și jurnalul de
postări sunt în skill-ul `performance-loop`; regulile de hook pe ecran în `reels-pro` și `shorts-from-longform`.

## 1. Unde pleacă oamenii

Graficul de retenție are aceeași formă aproape peste tot: o cădere abruptă la început, o pantă lină la mijloc
și o cădere la final. YouTube o spune în documentația lui: clipurile „se subțiază” pe parcurs, deci o pantă lină
e normală; ce contează sunt abaterile de la ea.

| unde | ce se întâmplă | pârghia |
|---|---|---|
| **primele secunde** (3 s la un short, 30 s la un clip lung) | omul decide dacă promisiunea îl privește | §2 |
| **mijlocul** | pleacă când nu mai așteaptă nimic | §3, §4 |
| **finalul** | pleacă în clipa în care simte că s-a terminat | §5 |

Documentul de producție MrBeast (scurs în 2024) pune aceeași ordine de importanță: primul minut, apoi minutele
1-3, apoi 3-6; cine ajunge la jumătate rămâne de obicei până la capăt.

## 2. Hook-ul: o promisiune, ținută

Hook-ul nu e un truc de trei secunde. E răspunsul la „de ce m-aș uita la asta?”, dat înainte ca omul să apuce să
întrebe.

- **Începe cu ideea, nu cu contextul.** Cifra, întrebarea, rezultatul sau contradicția, în prima frază. Salutul,
  numele și „în clipul ăsta o să vă arăt” vin după, sau deloc (`reel_check` le prinde ca P1).
- **Deschide un gol de informație.** Curiozitatea apare când omul află că îi lipsește ceva anume (Loewenstein):
  „casa asta a costat cu 40% mai puțin; diferența a fost un singur material”. Golul trebuie să fie **mic și
  precis**. „O să fii șocat” nu e un gol, e zgomot.
- **Ține promisiunea.** YouTube cere explicit ca titlul și thumbnailul să reflecte conținutul și măsoară cine mai
  e acolo după 30 s. Un hook care promite altceva decât livrează clipul aduce o cădere exact când omul își dă
  seama, plus un cont care învață algoritmul că oamenii pleacă de la el.
- **Arată, nu anunța.** „Nu le mai spune ce o să vadă, arată-le” (documentul MrBeast, despre minutele 1-3).
  Imaginea rezultatului în primul cadru bate descrierea lui.
- **Text mare pe ecran din cadrul 0** (mulți se uită fără sunet): `hook_apply`, `hook_teaser`.
- Pentru conturile care pot testa: `hook_variants` face 2-3 începuturi pentru același clip.

## 3. Mijlocul: omul rămâne cât așteaptă ceva

- **Închide bucla pe care ai deschis-o și deschide alta înainte.** Răspunsul la întrebarea din hook nu vine în
  secunda 4 (pleacă satisfăcut) și nici în ultima (pleacă enervat), ci pe parcurs, în timp ce apare întrebarea
  următoare.
- **Scara mizelor.** Fiecare parte e puțin mai mult decât cea dinainte: mai mare, mai scump, mai greu, mai
  personal. La o listă: nu pune tot ce e bun la început. Păstrează al doilea cel mai bun punct pentru final și
  cel mai bun pentru început.
- **Comprimă timpul la început.** Zilele sau pașii de pregătire trec repede în primele secunde; încetinești când
  omul e deja prins (la MrBeast: „crazy progression”).
- **Re-angajarea.** La un clip lung, ceva care merită văzut la ~3 minute și iar la ~6. La un short de 40 s,
  echivalentul e un lucru nou la 12-15 s și la 25-30 s: o cifră, o imagine, o întorsătură. Nu un efect: o
  informație.
- **Schimbarea de pe ecran slujește ideea.** Datele noastre nu arată că mai multe tăieturi țin oamenii
  (skill `edit-theory` §6). Un B-roll, o cifră sau un plan nou vin când se schimbă ideea.
- **Taie tot ce nu duce spre răspuns.** Propoziția care repetă ce s-a spus, explicația evidentă, „cum ziceam”.
  Testul: dacă o scoți și nu-i simte nimeni lipsa, n-avea ce căuta.

## 4. Ordinea fragmentelor

Dintr-un interviu sau un vlog scoți fragmente; ordinea lor nu e cea a filmării.
1. **cel mai tare moment în față**, ca hook (`highlights_find`, `hook_teaser`);
2. apoi contextul minim ca să se înțeleagă (o frază, nu trei);
3. apoi dezvoltarea, în trepte;
4. răspunsul complet la promisiunea din hook, aproape de final;
5. o singură frază după el.

Verifică firul: citește doar primele cuvinte ale fiecărui fragment la rând. Dacă nu sună ca un om care
povestește, ordinea e greșită.

## 5. Finalul

- **Abrupt.** „Finalurile trebuie să fie mereu abrupte, ca să protejeze retenția” (documentul MrBeast). În clipa în
  care omul aude „deci, în concluzie” sau vede un ecran de final, pleacă, iar platforma numără plecarea.
- **Nu anunța sfârșitul** decât dacă anunțul e chiar miza („și acum, prețul final”).
- **Bucla**: la un short, ultima frază curge în prima (clipul se reia singur și a doua vizionare se numără).
- CTA-ul, dacă brieful îl cere: o propoziție, legată de subiect, înaintea ultimei idei, nu după ea.
- Aerul de după ultimul cuvânt rămâne (0,2-0,4 s): abrupt nu înseamnă silabă tăiată (`cut_check`).

## 6. Citirea graficului: `retention_map`

La 48-72 h după postare, citești curba din YouTube Studio (Analytics → Engagement → Audience retention) sau din
Instagram Insights (graficul de retenție al reelului) și o dai ca puncte:

```
retention_map(project, "0:100, 1:84, 3:66, 8:58, 15:49, 22:47, 30:39, 38:33", platform="instagram")
```

Primești, peste montaj:
- **câți mai sunt după hook** (3 s la un short, 30 s la un clip lung, ca metrica „Intro” din YouTube);
- **căderile**: unde se pierd oameni de cel puțin două ori mai repede decât în restul clipului, cu ce se spunea
  (de la o secundă înainte: omul pleacă puțin după ce l-a pierdut ceva), ce bloc era pe ecran și câte tăieturi;
- **vârfurile**: unde curba urcă. YouTube le definește ca momente revăzute sau trimise; pot însemna și că ceva
  n-a fost clar și a trebuit revăzut.

Cum o citești:
| ce vezi | ce înseamnă de obicei | ce faci la următorul clip |
|---|---|---|
| sub ~60% după 3 s (compară cu mediana clientului, nu cu o cifră de pe internet) | promisiunea nu i-a privit sau a venit târziu | altă primă frază; ideea înaintea contextului |
| cădere pe o frază de context / pe o repetiție | aer mort în poveste | taie fraza sau acoper-o cu ce urmează |
| cădere când intră un bloc mare de text | text prea mult sau prea lung pe ecran | mai puține cuvinte, mai puțin timp |
| cădere în ultimele secunde | finalul s-a anunțat | termină pe idee, fără concluzie |
| vârf pe o cifră, o imagine, o glumă | asta e ce trimit oamenii | fă din ea hook-ul următorului clip |
| linie plată | se uită tot: nu atinge porțiunea | |

Rezultatul rămâne în proiect (`retention.json`). O curbă nu e o lege: caută ce se repetă pe 3+ clipuri ale
aceluiași client înainte să schimbi sistemul lui (`performance-loop` §2).

## 7. Ce nu funcționează (deși se spune)

- **„Schimbă ceva la fiecare 2-3 secunde.”** Vine de la vânzători de unelte. Pe 60 de reels măsurate, numărul de
  tăieturi nu urmează like-urile.
- **„Efectul Zeigarnik”** (ții minte ce e neterminat) e pomenit în orice curs de hook-uri. Meta-analiza din 2025
  n-a găsit un avantaj de memorie pentru sarcinile neterminate; rămâne doar tendința de a relua ce ai început.
  O întrebare deschisă ține omul dacă îl interesează răspunsul, nu printr-un mecanism magic.
- **Praguri universale** („70% la 3 secunde sau ești mort”). Platformele nu publică praguri. Compari clientul cu
  el însuși.
- **Hook-ul care minte.** Aduce prima secundă și pierde contul.

**Semnele unui clip care nu ține**: începe cu salutul; promite ceva vag; răspunde la întrebare în secunda 5 și
mai continuă 30; toate punctele au aceeași greutate; are „în concluzie”; se termină cu un ecran de final și un
CTA generic.
