---
name: music-rights
description: Ce muzică are voie un clip, după contul pe care se postează (business, creator, personal) și după platformă (Instagram/Facebook, TikTok, YouTube). Acoperă cele două drepturi ale unei piese (compoziția și înregistrarea), Meta Sound Collection, TikTok Commercial Music Library, licențele cumpărate (Artlist, Epidemic), CC BY cu credit și miturile („10 secunde e voie”). Folosește-l ÎNAINTE de orice music_find / music_use / music_set pentru un client, când clientul trimite „o piesă de pe Spotify” și când `reel_check` dă P0 pe muzică.
---

# Muzica și drepturile

O piesă are **două drepturi**: compoziția (autorul, editura) și înregistrarea (casa de discuri). Ca s-o pui
pe un video îți trebuie permisiunea pentru amândouă. Platformele au acorduri cu casele de discuri, dar
acordurile acoperă **uzul personal**, nu reclama unei firme.

Nu există „10 secunde e voie” sau „30 de secunde e voie”. Nici faptul că piesa apare în biblioteca din
aplicație nu înseamnă că ai voie: un club de fotbal european a primit cerere de licență pentru o piesă luată
chiar din biblioteca Instagram, pe un cont business.

## 1. Pe ce cont se postează

Tipul conturilor stă în sistemul clientului: `client_system(save, fields='{"accounts": {...}}')`. Orice firmă
(clinică, firmă de construcții, magazin) postează **business**, chiar dacă în aplicație contul apare ca
„creator”: ce contează e că promovează o afacere.

| cont | Instagram / Facebook | TikTok | YouTube |
|---|---|---|---|
| **business** | doar **Meta Sound Collection** (~14.000 de piese, gratuite pentru uz comercial, doar pe FB/IG) sau o licență cumpărată | doar **Commercial Music Library** sau muzică licențiată de tine (bifa „Music Usage Confirmation” la upload) | **YouTube Audio Library** sau licență cumpărată; altfel Content ID ia veniturile sau blochează clipul |
| **creator / personal** | biblioteca din aplicație e acoperită pentru uz personal, nu pentru reclame plătite; o piesă pusă de noi în fișier poate fi mutată | la fel | Content ID: veniturile merg la deținător, clipul poate fi blocat în unele țări |

## 2. Ce folosim în vedit

| sursa | licența | pe business | cum |
|---|---|---|---|
| catalogul Kevin MacLeod (incompetech) | CC BY 4.0, uz comercial permis **cu credit** | da | `music_find` / `music_use`; creditul intră singur în descrierea postării |
| căutare după cum sună în catalog | ca piesa găsită | ca piesa găsită | `audio_search(query="warm acoustic guitar, hopeful", scope="music")`, apoi `music_use("music:incompetech/Piesa.mp3", src_in=<momentul>)`; query în engleză |
| biblioteca proprie (Artlist, Epidemic, cumpărate) | licența cumpărată | da, dacă abonamentul acoperă clientul | `vedit-music import <folder> --license "Artlist, abonament Előd, uz comercial"` |
| piesa trimisă de client („de pe Spotify”) | necunoscută | **nu** | refuzi politicos și propui alternativa (mai jos) |
| piesa în trend din aplicație | acord personal al platformei | doar dacă e în biblioteca comercială | **nu o punem în fișier**: clientul o adaugă din aplicație la postare, iar noi livrăm o versiune fără muzică |

**Licențele de abonament** (Artlist, Epidemic) acoperă de obicei canalele **unui** client, cel care plătește
abonamentul. Dacă abonamentul e al agenției, verifică în contract dacă acoperă clienții (de obicei trebuie
„business” sau „enterprise”).

## 3. `reel_check`

Cu proiectul legat de client (`client_link`), `reel_check` se uită la muzică:
- **P0**: cont business și muzica fără licență cunoscută, sau cu o licență care nu acoperă uzul comercial;
- **P1**: muzica fără licență cunoscută, pe orice alt cont.

Licența fiecărei piese stă în proiect (`meta`). O pune `music_use` sau `vedit-music import --license`.

## 4. Când clientul vrea „o piesă anume”

Îi spui scurt de ce nu, apoi dai alternative:
1. livrăm clipul **fără muzică** și **cu un marcaj** unde intră beat-ul, iar el adaugă piesa din aplicație;
   pe business, doar dacă e în biblioteca comercială;
2. o piesă asemănătoare din catalog (aceeași stare și BPM: `music_find(mood=, bpm_min=, bpm_max=)`);
3. o licență de sincronizare cumpărată pentru piesa exactă: scump, doar pentru reclame mari.

Ce nu e sfat juridic: pentru o campanie plătită mare, clientul verifică licența cu un avocat.

Sursele: `references/surse.md`; comparația surselor de muzică: `references/biblioteca.md`.
