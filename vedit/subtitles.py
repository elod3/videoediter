"""Closed captions to broadcast standard (Netflix Timed Text Style Guide), for files uploaded next to the video.

On-screen reel captions are 2-3 word chunks that abut each other; uploaded as an SRT on YouTube or LinkedIn
they flash too fast to read. `segment` rebuilds cues from the words: at most 42 characters per line and 2 lines,
5/6 s to 7 s on screen, at most 20 characters per second (17 for children), 2 frames between cues, in and out
times pulled onto nearby cuts. `check` reports what breaks those rules. Sources: skills/captions-and-text/references.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .timeline import Timeline

NETFLIX = {"max_chars": 42, "max_lines": 2, "cps": 20.0, "min_dur": 5 / 6, "max_dur": 7.0, "gap_frames": 2,
           "snap": 0.5, "pause": 1.0}
CHILDREN = dict(NETFLIX, cps=17.0)

# a line should not end on these (they belong with the next word): articles, prepositions, conjunctions
_STICKY = {
    # Romanian
    "un", "o", "niște", "al", "a", "ai", "ale", "cel", "cea", "cei", "cele", "în", "la", "pe", "de", "cu", "din",
    "pentru", "prin", "spre", "despre", "fără", "până", "după", "între", "sub", "peste", "și", "sau", "dar",
    "iar", "ci", "că", "să", "dacă", "când", "care", "ce", "nu", "mai", "foarte", "este", "e", "sunt",
    # English
    "the", "an", "my", "your", "his", "her", "our", "their", "this", "that", "to", "in", "on", "at", "of",
    "for", "with", "from", "by", "and", "or", "but", "if", "i", "not", "very",
    # Hungarian
    "az", "egy", "és", "vagy", "de", "hogy", "ha", "nem",
}


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class Cue:
    start: float
    end: float
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(self.lines)

    @property
    def cps(self) -> float:
        return len(self.text) / max(self.end - self.start, 1e-6)


def words_of(tl: Timeline) -> list[Word]:
    """The spoken words in timeline time, from the captions (each caption knows its words' durations)."""
    out: list[Word] = []
    for c in sorted(tl.captions, key=lambda c: c.start):
        toks = c.text.split()
        if not toks:
            continue
        durs = c.word_durs if c.word_durs and len(c.word_durs) == len(toks) else None
        span = c.end - c.start
        if durs is None:
            durs = [span / len(toks)] * len(toks)
        # spread the caption's spare time evenly into the gaps between its words
        spare = max(0.0, span - sum(durs)) / max(len(toks), 1)
        t = c.start
        for tok, d in zip(toks, durs):
            if out and len(tok) > 1 and tok.startswith("-") and t - out[-1].end < 0.3:   # Whisper's "s -a"
                out[-1] = Word(out[-1].start, min(c.end, t + d), out[-1].text + tok)
            else:
                out.append(Word(t, min(c.end, t + d), tok))
            t += d + spare
    return out


def break_lines(text: str, max_chars: int = 42, max_lines: int = 2) -> list[str] | None:
    """One line if it fits; else the best two-line break (bottom-heavy, after punctuation, not after a sticky
    word, top line not one or two words). None = does not fit."""
    if len(text) <= max_chars:
        return [text]
    if max_lines < 2:
        return None
    toks = text.split()
    best, best_score = None, None
    for i in range(1, len(toks)):
        top, bot = " ".join(toks[:i]), " ".join(toks[i:])
        if len(top) > max_chars or len(bot) > max_chars:
            continue
        score = abs(len(top) - len(bot))
        if len(top) > len(bot):
            score += 6                                   # prefer the bottom line longer (pyramid)
        last = toks[i - 1]
        if re.search(r"[,.;:!?…]$", last):
            score -= 12                                  # break after punctuation
        if last.lower().strip(",.;:!?…\"'„”") in _STICKY:
            score += 25                                  # never strand an article / preposition
        if i <= 2 and len(toks) > 4:
            score += 10                                  # no one- or two-word top line
        if best_score is None or score < best_score:
            best, best_score = [top, bot], score
    return best


def _rebalance(groups: list[list[Word]], r: dict) -> list[list[Word]]:
    """A cue should end where the speaker pauses in the text (comma, full stop), not mid-phrase: when a cue runs
    past its last punctuation mark, the tail moves to the next cue if it still fits there."""
    cap = r["max_chars"] * r["max_lines"]
    for i in range(len(groups) - 1):
        g, nxt = groups[i], groups[i + 1]
        if re.search(r"[,.;:!?…]$", g[-1].text):
            continue
        marks = [k for k, w in enumerate(g[:-1]) if re.search(r"[,.;:!?…]$", w.text)]
        if not marks:
            continue
        k = marks[-1] + 1
        if len(" ".join(w.text for w in g[:k])) < cap * 0.35:
            continue
        moved = g[k:] + nxt
        text = " ".join(w.text for w in moved)
        if (break_lines(text, r["max_chars"], r["max_lines"]) is not None
                and moved[-1].end - moved[0].start <= r["max_dur"] and moved[0].start - g[k - 1].end < r["pause"]):
            groups[i], groups[i + 1] = g[:k], moved
    return [g for g in groups if g]


def _cuts(tl: Timeline) -> list[float]:
    return sorted(set(round(s, 3) for s in tl.starts()[1:]))


def segment(tl: Timeline, rules: dict | None = None) -> list[Cue]:
    """Rebuild cues from the words to the standard (see the module doc)."""
    r = dict(NETFLIX, **(rules or {}))
    words = words_of(tl)
    gap = r["gap_frames"] / (tl.fps or 30.0)
    groups: list[list[Word]] = []
    for w in words:
        g = groups[-1] if groups else None
        if g:
            text = " ".join(x.text for x in g + [w])
            sentence_end = re.search(r"[.!?…]$", g[-1].text) is not None
            fits = break_lines(text, r["max_chars"], r["max_lines"]) is not None
            if (fits and w.end - g[0].start <= r["max_dur"] and w.start - g[-1].end < r["pause"]
                    and not (sentence_end and len(" ".join(x.text for x in g)) >= r["max_chars"] * 0.6)):
                g.append(w)
                continue
        groups.append([w])
    groups = _rebalance(groups, r)
    cues = [Cue(g[0].start, g[-1].end, break_lines(" ".join(x.text for x in g), r["max_chars"], r["max_lines"])
                or [" ".join(x.text for x in g)]) for g in groups]
    cuts = _cuts(tl)
    for i, c in enumerate(cues):
        nxt = cues[i + 1].start if i + 1 < len(cues) else None
        # in-time just after a cut: start on the cut
        for k in cuts:
            if 0 < c.start - k <= r["snap"] and (i == 0 or cues[i - 1].end <= k - gap):
                c.start = k
                break
        # long enough to read, at least the minimum duration, without touching the next cue
        want = max(c.end, c.start + r["min_dur"], c.start + len(c.text) / r["cps"])
        limit = (nxt - gap) if nxt is not None else want
        c.end = max(c.end, min(want, limit))
        # out-time just before a cut: run to the cut, 2 frames short
        for k in cuts:
            if 0 < k - c.end <= r["snap"] and (nxt is None or nxt >= k):
                c.end = max(c.end, k - gap)
                break
        c.end = min(c.end, c.start + r["max_dur"])
        if nxt is not None and c.end > nxt - gap:
            c.end = max(c.start + 0.05, nxt - gap)
        c.start, c.end = round(c.start, 3), round(c.end, 3)
    return cues


def check(cues: list[Cue], fps: float = 30.0, rules: dict | None = None) -> list[str]:
    """What breaks the standard, one line per problem, with the cue's time."""
    r = dict(NETFLIX, **(rules or {}))
    gap = r["gap_frames"] / fps
    out = []
    for i, c in enumerate(cues):
        at = f"{c.start:.2f}s"
        d = c.end - c.start
        if len(c.lines) > r["max_lines"]:
            out.append(f"{at}: {len(c.lines)} rânduri (max {r['max_lines']})")
        for ln in c.lines:
            if len(ln) > r["max_chars"]:
                out.append(f"{at}: rând de {len(ln)} caractere (max {r['max_chars']}): {ln[:30]}…")
        if d < r["min_dur"] - 1e-3:
            out.append(f"{at}: pe ecran {d:.2f}s (min {r['min_dur']:.2f}s)")
        if d > r["max_dur"] + 1e-3:
            out.append(f"{at}: pe ecran {d:.2f}s (max {r['max_dur']:.0f}s)")
        if c.cps > r["cps"] + 0.05:
            out.append(f"{at}: {c.cps:.1f} caractere pe secundă (max {r['cps']:.0f}): vorbitorul e rapid, "
                       f"condensează rândul sau acceptă-l")
        if i + 1 < len(cues) and cues[i + 1].start - c.end < gap - 1e-3:
            out.append(f"{at}: mai puțin de {r['gap_frames']} cadre până la următoarea")
    return out


def check_onscreen(tl: Timeline) -> list[str]:
    """Burned-in reel captions: the looser rules that still matter (flashes and walls of text)."""
    out = []
    for c in tl.captions:
        d = c.end - c.start
        if d < 0.2 and len(c.text) > 3:
            out.append(f"{c.start:.2f}s: „{c.text}” stă pe ecran {d:.2f}s, prea puțin ca să fie citit")
        if len(c.text) > 2 * NETFLIX["max_chars"]:
            out.append(f"{c.start:.2f}s: {len(c.text)} caractere deodată, împarte-l")
        if d > 0 and len(c.text) / d > 30:
            out.append(f"{c.start:.2f}s: {len(c.text) / d:.0f} caractere pe secundă, nu le citește nimeni")
    return out


def to_file(cues: list[Cue], fmt: str = "srt", offset: float = 0.0) -> str:
    """The cues as SRT or WebVTT, line breaks kept."""
    from .captions import _clean, _stamp

    out = []
    for i, c in enumerate(cues, 1):
        lines = [_clean(x) for x in c.lines if _clean(x)]
        if not lines:
            continue
        if fmt == "vtt":
            lines = [x.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") for x in lines]
            out.append(f"{_stamp(c.start + offset, '.')} --> {_stamp(c.end + offset, '.')}\n" + "\n".join(lines))
        else:
            out.append(f"{len(out) + 1}\n{_stamp(c.start + offset, ',')} --> {_stamp(c.end + offset, ',')}\n"
                       + "\n".join(lines))
    body = "\n\n".join(out) + ("\n\n" if out else "")
    return ("WEBVTT\n\n" + body) if fmt == "vtt" else body
