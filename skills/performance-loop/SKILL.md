---
name: performance-loop
description: Bucla de după postare: citim cifrele fiecărui clip (cât se vede, câți sar în primele secunde, câte trimiteri), le punem lângă montaj (hook, durată, ritm, stil) și învățăm ce merge pentru FIECARE client. Acoperă metricile care contează pe Instagram (trimiteri și like-uri raportate la reach, timp de vizionare, reels_skip_rate), YouTube Shorts (viewed vs swiped), YouTube lung (retenția, Test & Compare) și TikTok. Folosește-l la 48-72 h după fiecare postare (`perf_record`), lunar pentru raportul clientului (`perf_report`) și înainte de a planifica clipurile următoare.
---

# Bucla de performanță

O agenție bună nu livrează doar clipuri, ci și **ce a învățat** din ele. Fiecare postare e un mic experiment:
ce hook, ce durată, ce ritm. Fără cifre, la al zecelea clip faci la fel ca la primul.

## 1. Ce contează pe fiecare platformă

| platforma | metricile | de ce |
|---|---|---|
| **Instagram** | `shares` și `likes` raportate la `reach`, `ig_reels_avg_watch_time`, `reels_skip_rate` | Mosseri a spus public că timpul de vizionare, like-urile și trimiterile raportate la reach sunt semnalele principale. Trimiterea prin mesaj e considerată cea mai puternică. `reels_skip_rate` = câți au sărit în primele 3 s (estimat de Meta) |
| **YouTube Shorts** | `viewed_vs_swiped`, `avg_view_pct` | din 31 martie 2025, vizualizarea se numără la fiecare pornire. „Viewed vs swiped away” spune dacă primele ~2 s au ținut omul |
| **YouTube lung** | `avg_view_pct`, `ctr`, retenția la 30 s | pierderea cea mai mare e la început (după vidIQ: ~95% → ~65% la 30 s). Thumbnailurile se testează cu Test & Compare (până la 3 variante, câștigă după timpul de vizionare, nu după click) |
| **TikTok** | `full_watch_rate`, `avg_watch_time`, `shares` | TikTok spune că semnalele sunt interacțiunile, inclusiv ce vezi până la capăt și ce revezi, fără să dea ponderi |

Alt cont nu se compară. Comparăm **clientul cu el însuși**: fiecare postare față de mediana postărilor lui.

## 2. Pașii

1. **La 48-72 h după postare**, iei cifrele din Insights (Instagram), Studio (YouTube) sau TikTok Studio și le
   înregistrezi:
   ```
   perf_record(project, "instagram", '{"views": 12000, "reach": 9000, "shares": 140, "saved": 80,
     "likes": 600, "ig_reels_avg_watch_time": 9800, "reels_skip_rate": 41}', url="...")
   ```
   Timpul de vizionare se dă în milisecunde, ca în API. Montajul (durată, tăieturi pe minut, hook-ul,
   primele cuvinte, blocurile, stilul, muzica) se salvează singur alături.
2. **Lunar** (sau la 6+ postări): `perf_report(project)`. Postările apar sortate după metrica principală, fiecare
   cu abaterea de la mediană și cu montajul lui.
3. **Citește ca un analist, nu ca un astrolog:**
   - sub 3 postări pe o platformă: nicio concluzie;
   - o singură diferență între cel mai bun și cel mai prost clip nu e o regulă. Caută ce se **repetă** la
     primele trei față de ultimele trei;
   - subiectul contează mai mult decât montajul. Un clip cu un subiect slab nu se salvează din hook;
   - o postare la altă oră sau cu reclamă plătită nu se compară cu restul.
4. **Ce iese**, intră în sistem: hook-urile care merg în `client_system(save, fields='{"hooks": [...]}')`.
5. **Raportul pentru client** are 3-5 rânduri, cu cifre: ce a mers, de ce credem asta, ce încercăm luna
   viitoare. Fără grafice decorative.

## 3. Experimente

O singură variabilă pe rând, pe 3-4 postări: același tip de clip, doar hook-ul altfel, sau doar durata
altfel. Pe YouTube lung, thumbnailurile se testează direct cu Test & Compare: 3 variante, același clip.

## 4. Automatizarea (de făcut)

API-urile dau aceleași cifre, dar conectarea conturilor cere permisiuni noi:
- Instagram: `instagram_manage_insights` / `instagram_business_manage_insights`, endpointul
  `/<media-id>/insights`;
- YouTube: `yt-analytics.readonly`, raportul `audienceRetention`.

Conturile din `vedit-accounts` au acum doar permisiunile de publicare. Până le adăugăm, cifrele se introduc de
mână.

Sursele: `references/surse.md`.
