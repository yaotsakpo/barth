"""Episodic memory: every experience Barth has had, kept for replay during sleep."""

from __future__ import annotations

import json
import random
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from rank_bm25 import BM25Okapi


@dataclass
class Episode:
    text: str            # the byte sequence to learn from (stored as text)
    kind: str            # heard | taught | praised | read
    surprise: float      # bits/byte when it was experienced (or last replayed)
    weight: float = 1.0  # how much this experience counts when learning
    t: float = field(default_factory=time.time)
    replays: int = 0
    topic: str = ""      # the shape of what was asked (see needs.py), if anything was


LESSONS = ("taught", "praised")


def replay_weight(e: Episode, priority: float, lesson_focus: float,
                  practice: frozenset = frozenset(), practice_focus: float = 1.0) -> float:
    """How likely a memory is to be replayed.

    Surprise^priority is prioritized experience replay (Schaul et al. 2016): memories not
    yet learned come back more. On top, Barth deliberately favours moments it was taught
    or praised (lesson_focus) and memories that count more (weight).
    """
    w = max(e.surprise, 0.05) ** priority * e.weight
    if e.topic and e.topic in practice:  # topics Barth decided to practise (needs.py)
        w *= practice_focus
    return w * lesson_focus if e.kind in LESSONS else w


class Memory:
    def __init__(self, path: Path):
        self.path = path
        self.episodes: list[Episode] = []
        if path.exists():
            with path.open() as f:
                self.episodes = [Episode(**json.loads(line)) for line in f if line.strip()]

    def add(self, ep: Episode) -> None:
        self.episodes.append(ep)

    def __len__(self) -> int:
        return len(self.episodes)

    def sample(self, k: int, rng: random.Random, priority: float = 1.0,
               lesson_focus: float = 1.0) -> list[Episode]:
        """Pick episodes to replay (see replay_weight)."""
        return self.sample_corrected(k, rng, priority, lesson_focus, 0.0)[0]

    def sample_corrected(self, k: int, rng: random.Random, priority: float = 1.0,
                         lesson_focus: float = 1.0, correction: float = 0.5,
                         practice: frozenset = frozenset(), practice_focus: float = 1.0):
        """Pick episodes to replay, with prioritized replay's importance-sampling weights.

        Favouring surprising memories skews learning toward them; PER corrects that with
        weights (N * P_i) ** -correction, scaled so the largest is 1. Only the surprise
        skew is corrected: favouring lessons is on purpose. Returns (episodes, weights).
        """
        if not self.episodes or k <= 0:
            return [], []
        w = [replay_weight(e, priority, lesson_focus, practice, practice_focus) for e in self.episodes]
        idx = rng.choices(range(len(self.episodes)), weights=w, k=k)
        if correction <= 0:
            return [self.episodes[i] for i in idx], [1.0] * k
        pri = [max(e.surprise, 0.05) ** priority for e in self.episodes]
        total, n = sum(pri), len(pri)
        iw = [(n * pri[i] / total) ** -correction for i in idx]
        top = max(iw)
        return [self.episodes[i] for i in idx], [x / top for x in iw]

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("w") as f:
            for e in self.episodes:
                f.write(json.dumps(asdict(e)) + "\n")
        tmp.replace(self.path)


# ---------- remembering what relates to the moment ----------

REMEMBER = "\x01"  # marks the memories Barth is holding in mind
NOW = "\x02"       # marks what is being said to it now


def _grams(s: str, n: int = 3) -> list[str]:
    s = s.lower()
    return [s[i:i + n] for i in range(len(s) - n + 1)]


def relevant_lines(lines: list[str], message: str, k: int = 4) -> list[str]:
    """The k lines most related to the message, oldest first.

    Standard BM25 ranking (Robertson & Zaragoza; rank_bm25's Okapi BM25) over character
    3-grams, so no words or grammar are assumed. Rare pieces such as "zos" count more
    than common ones such as "the". Pieces in over 5% of lines are dropped from the
    query as stop terms, the usual search-engine practice. Exact repeats of the message are skipped. Ties go to the more recent
    line, so what was said last about something comes to mind.
    """
    if not lines:
        return []
    docs = [_grams(l) or ["\x00"] for l in lines]
    # with few lines, a piece in half of them still says something (BM25's default floor)
    bm = BM25Okapi(docs, epsilon=0 if len(lines) >= 20 else 0.25)
    query = set(_grams(message))
    if len(lines) >= 20:  # stop terms: pieces in over 5% of lines say nothing about this message
        df: dict[str, int] = {}
        for d in docs:
            for x in set(d):
                df[x] = df.get(x, 0) + 1
        query = {x for x in query if df.get(x, 0) <= max(1, len(lines) // 20)}
    if not query:
        return []
    scores = bm.get_scores(list(query))
    if len(lines) < 20 and max(scores, default=0) <= 0:
        # BM25's weights vanish with only a line or two; then plain shared pieces decide
        scores = [len(query & set(d)) for d in docs]
    m = message.strip().lower()
    cand = [(s, i) for i, s in enumerate(scores) if s > 0 and lines[i].strip().lower() != m]
    top = sorted(cand, reverse=True)[:k]
    return [lines[i] for s, i in sorted(top, key=lambda x: x[1])]


def frame(memories: list[str], message: str) -> str:
    """What Barth has in mind when it replies: related memories, then the message."""
    return REMEMBER + "\n".join(memories) + NOW + message + "\n"
