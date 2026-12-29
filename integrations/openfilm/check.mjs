// Citește un film.html cu cititorul de referință OpenFilm (film-doc.mjs, MIT) și spune ce vede: pistele, clipurile
// și problemele. Fără rețea și fără restul OpenFilm. Folosit de vedit/openfilm.py și de teste.
//   node check.mjs <film.html>
import { readFileSync } from 'node:fs';
import { readFilmFile } from './film-doc.mjs';

const r = readFilmFile(readFileSync(process.argv[2], 'utf8'));
const tracks = (r.value?.tracks ?? []).map((t) => t.clips.map((c) => ({ kind: c.kind, src: c.src, at: c.at ?? 0 })));
console.log(JSON.stringify({ problems: r.problems ?? [], stage: r.value?.stage ?? null, tracks }));
