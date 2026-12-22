"""Needs: Barth notices what it keeps failing at, and what to do about it.

Built on learning progress (Oudeyer, Kaplan & Hafner 2007; Oudeyer et al.): for each
kind of thing Barth is asked, track how often it gets it right, and how fast that is
changing. A hit rate cannot move while it is still 0%, so progress also counts how
surprised Barth is by the right answer: that drops long before the first right reply
("getting closer"). Progress tells apart:

  new        too few tries to say
  learning   getting better: practice is working
  mastered   gets it right
  steady     neither good nor improving, but not failing much
  stuck      keeps failing and is not getting better: a gap

A *topic* is the shape of what was asked, with all but its most common words blanked
out: "where is the zos?" and "where is the ball?" -> "where is the *?". Most common
means in at least 5% of what it heard, the same stop-term rule memory search uses. No grammar or meaning is assumed, and the
shape is readable by anyone, so the owner can see what Barth thinks it struggles with.
Outcomes come from the owner (or a game): a correction (/teach) is a miss, praise is
a hit.

What a stuck topic leads to, in order (each step goes through the gate):
  1. practice: during sleep, replay that topic more (Barth may do this itself)
  2. if still stuck after PRACTICE_NIGHTS sleeps: ask the owner for help (held for them)
"""

from __future__ import annotations

import re
import time

WINDOW = 10          # outcomes per window when measuring progress
MIN_TRIES = 8        # fewer than this: "new"
MASTERED = 0.8       # recent hit rate at or above: mastered
PROGRESS = 0.15      # change in hit rate between windows that counts as progress
CLOSER = 0.10        # relative drop in surprise at the right answer that counts as progress
STUCK_BELOW = 0.5    # recent hit rate below this, with no progress: stuck
PRACTICE_NIGHTS = 3  # sleeps of practice before asking the owner

_WORD = re.compile(r"[a-z0-9']+")


def word_counts(lines: list[str]) -> dict[str, int]:
    """In how many lines each word appears."""
    df: dict[str, int] = {}
    for line in lines:
        for w in set(_WORD.findall(line.lower())):
            df[w] = df.get(w, 0) + 1
    return df


def shape(message: str, df: dict[str, int], n_lines: int) -> str:
    """The message with words Barth rarely hears replaced by *."""
    common = max(3, n_lines // 20)
    out = _WORD.sub(lambda m: m.group(0) if df.get(m.group(0), 0) >= common else "*",
                    message.lower().strip())
    return re.sub(r"\*(\s*\*)+", "*", out)


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def assess(outcomes: list[int], surprise: list[float] | None = None) -> dict:
    recent = outcomes[-WINDOW:]
    older = outcomes[-2 * WINDOW:-WINDOW]
    rate = _mean(recent)
    progress = rate - _mean(older) if older else 0.0
    s_recent, s_older = (surprise or [])[-WINDOW:], (surprise or [])[-2 * WINDOW:-WINDOW]
    closer = (1 - _mean(s_recent) / _mean(s_older)) if s_older and _mean(s_older) > 0 else 0.0
    if len(outcomes) < MIN_TRIES:
        status = "new"
    elif rate >= MASTERED:
        status = "mastered"
    elif abs(progress) >= PROGRESS or closer >= CLOSER:  # absolute learning progress
        status = "learning"
    elif rate < STUCK_BELOW:
        status = "stuck"
    else:
        status = "steady"
    return {"tries": len(outcomes), "rate": round(rate, 2), "progress": round(progress, 2),
            "closer": round(closer, 2), "status": status}


class Needs:
    """Per-topic outcomes, kept in the Barth's life record."""

    def __init__(self, store: dict):
        self.topics: dict = store.setdefault("topics", {})

    def record(self, topic: str, hit: bool, surprise: float | None = None) -> None:
        """surprise: bits/byte Barth had for the right answer before learning from it."""
        t = self.topics.setdefault(topic, {"outcomes": [], "surprise": [], "misses": 0, "practice": None})
        t["outcomes"] = (t["outcomes"] + [int(hit)])[-200:]
        if surprise is not None:
            t.setdefault("surprise", [])
            t["surprise"] = (t["surprise"] + [round(surprise, 3)])[-200:]
        t["misses"] += not hit

    def report(self) -> list[dict]:
        rows = []
        for topic, t in self.topics.items():
            a = assess(t["outcomes"], t.get("surprise"))
            rows.append({"topic": topic, **a, "misses": t["misses"], "practice": t["practice"]})
        order = {"stuck": 0, "learning": 1, "steady": 2, "new": 3, "mastered": 4}
        return sorted(rows, key=lambda r: (order[r["status"]], -r["misses"]))

    def stuck(self) -> list[str]:
        return [r["topic"] for r in self.report() if r["status"] == "stuck"]

    def start_practice(self, topic: str) -> None:
        t = self.topics[topic]
        t["practice"] = {"since": time.time(), "nights": 0,
                         "rate_at_start": assess(t["outcomes"], t.get("surprise"))["rate"], "asked": None}

    def end_practice(self, topic: str) -> None:
        self.topics[topic]["practice"] = None
