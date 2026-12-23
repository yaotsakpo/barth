"""Knowledge: what Barth learned by reading, kept sentence by sentence with its source, its
topic, and its place in what it read (which text, which paragraph, which sentence).

The place matters. A sentence cut out of its paragraph can change meaning: in "Birds are
living feathered dinosaurs. They were the only line of dinosaurs to survive to the present
day.", the second sentence alone, next to "Dinosaurs are reptiles.", says that dinosaurs are
alive today. So Barth never hands its voice a bare sentence: it hands passages, each picked
sentence with the sentences before it in the same paragraph, in the order they were written.

Barth answers only from these passages (see voice.py): when it is asked about an allowed
topic, its voice is given passages of what it learned about that topic, and nothing else.
"""

from __future__ import annotations

import re

CONTEXT = 2  # sentences before a picked one, in the same paragraph, that come with it

_SENTENCE = re.compile(r"(?<=[.!?。！？])\s+")


def _paragraphs(text: str) -> list[list[str]]:
    out = []
    for para in re.split(r"\n+", text):
        para = para.strip()
        if not para or para.startswith("="):  # empty lines and section headings ("== Diet ==")
            continue
        sents = [s.strip() for s in _SENTENCE.split(para) if len(s.strip()) >= 3]
        if sents:
            out.append(sents)
    return out


def sentences(text: str) -> list[str]:
    """Every sentence of a text, in order."""
    return [s for para in _paragraphs(text) for s in para]


def entries(text: str, source: str, topic: str | None, doc: str) -> list[dict]:
    """The sentences of one text, each with where it came from and where it sits in it."""
    return [{"text": s, "source": source, "topic": topic, "doc": doc, "p": p, "i": i}
            for p, para in enumerate(_paragraphs(text)) for i, s in enumerate(para)]


def about(knowledge: list[dict], topic: str) -> list[dict]:
    """The sentences learned about this topic, in the order they were read."""
    return [k for k in knowledge if k.get("topic") == topic]


def _place(e: dict, n: int) -> tuple:
    # sentences learned before places were kept stand alone: their own text, their own paragraph
    return (e["doc"], e["p"]) if "doc" in e else ("", n)


def _context(facts: list[dict]) -> list[list[int]]:
    """For each fact, the indices of the sentences that come with it: up to CONTEXT before it in
    the same paragraph, then itself."""
    where = {(_place(e, n), e.get("i", 0)): n for n, e in enumerate(facts)}
    out = []
    for n, e in enumerate(facts):
        place, i = _place(e, n), e.get("i", 0)
        out.append([where[(place, j)] for j in range(i - CONTEXT, i + 1) if (place, j) in where])
    return out


def windows(facts: list[dict]) -> list[str]:
    """Each fact as it reads in its paragraph: with the sentences before it. This is what is
    searched, so "They were the only line to survive" is found as a sentence about birds."""
    return [" ".join(facts[j]["text"] for j in ctx) for ctx in _context(facts)]


def passages(facts: list[dict], picked: list[int]) -> list[list[dict]]:
    """The picked facts, each with the sentences before it in its paragraph, overlapping ones
    merged, in the order they were written. Each passage is a run of consecutive sentences."""
    ctx = _context(facts)
    chosen = sorted({j for n in picked for j in ctx[n]},
                    key=lambda j: (_place(facts[j], j), facts[j].get("i", 0)))
    out: list[list[dict]] = []
    for j in chosen:
        e = facts[j]
        last = out[-1][-1] if out else None
        if last is not None and _place(last, -1) == _place(e, j) and "doc" in e \
                and e.get("i") == last.get("i", -9) + 1:
            out[-1].append(e)
        else:
            out.append([e])
    return out
