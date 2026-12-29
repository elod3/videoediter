Aplicația de montaj vedit, cu tot ce-i trebuie în ea. Nu cere Python sau ffmpeg.

| Calculator | Fișier |
|---|---|
| Mac cu M1 sau mai nou, macOS 12+ | `vedit-mac-apple-silicon.zip` |
| Windows 10 sau 11 | `vedit-windows.zip` |
| Linux | `vedit-linux.tar.gz` |

**Mac:** dezarhivează, mută `vedit` în Applications și deschide-l. Prima dată macOS îl blochează, fiindcă nu e semnat: System Settings > Privacy & Security > Open Anyway.

**Windows:** dezarhivează tot folderul și pornește `vedit.exe`. Dacă apare avertismentul SmartScreen: More info > Run anyway.

**Aveai versiunea fără interfață?** Poate rămâne instalată. Proiectele din `~/vedit/vedit_projects` apar singure; altfel le alegi din „Alt folder…”. Apoi apasă o dată Help > Connect Claude Code, ca și Claude Code din terminal să lucreze cu aplicația nouă. Nu mai modifica proiectele cu versiunea veche: pierde fade-urile și pistele noi.

**Aveai 0.2.0?** Descarcă de aici încă o dată și pune aplicația peste cea veche. De la 0.2.1 încolo aplicația anunță singură versiunile noi și se actualizează din butonul Update, dacă vrei tu.

**Nou în 0.2.1**
- Bara „A apărut vedit…” și Help > Check for Updates.
- Help > Motion Engines: instalează Blender, Godot, Hyperframes, EffectCraft și Chromium. Se instalează și singure când are agentul nevoie de ele; nu mai trebuie Node.js sau Chrome puse de tine.
- Reparat: animațiile Blender lipseau din aplicație, iar pe Windows nu porneau animațiile HTML.

Modelele pentru subtitrări și voiceover se descarcă la prima folosire. Panoul Agent cere Claude Code, iar Voice Isolation cere Demucs.
