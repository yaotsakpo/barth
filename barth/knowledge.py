"""Knowledge: what Barth learned by reading, kept sentence by sentence with where it came from.

When asked, Barth answers with the sentences it learned that are about what was asked, and
says where they came from. When it has learned nothing about it, it says so ("I don't know
about volcanoes yet"); what the owner asks about becomes something it wants to learn, which
inbin-gate then rules on. It never makes up an answer, and it never knows anything that did
not come from a source its owner allowed.

Barth's own mind (mind.py) learns from the same text in the background; these answers are
the words it read, not a model's guess.
"""

from __future__ import annotations

import re

from .interests import COMMON, _base

_WORD = re.compile(r"[a-z]+")
QUESTION_WORDS = {"what", "who", "where", "when", "why", "how", "which", "tell", "do", "does", "did",
                  "can", "is", "are", "was", "were"}


def content_words(text: str) -> set[str]:
    return {_base(w) for w in _WORD.findall(text.lower()) if len(w) >= 4 and w not in COMMON}


def sentences(text: str) -> list[str]:
    out = []
    for s in re.split(r"(?<=[.!?])\s+|\n+", text):
        s = s.strip()
        if 20 <= len(s) <= 300 and s[0].isupper():
            out.append(s)
    return out


def is_question(message: str) -> bool:
    m = message.strip().lower()
    return m.endswith("?") or (m.split() or [""])[0] in QUESTION_WORDS


def _fits(question: str, sentence: str, asked: set[str]) -> int:
    """How well a sentence fits the kind of question: a "what" question wants what the thing
    is ("Dinosaurs are a group of..."), a "when" question wants a time."""
    first = (_WORD.findall(question.lower()) or [""])[0]
    low = sentence.lower()
    if first in ("what", "who", "tell"):
        m = re.match(r"(?:(?:a|an|the) )?([a-z]+)[a-z ]{0,30}? (is|are|was|were) (a|an)\b", low)
        return int(bool(m) and _base(m.group(1)) in asked)
    if first == "when":
        return int(bool(re.search(r"years? ago|million years|century|\bmya\b|\bin \d{4}\b", low)))
    return 0


def find(knowledge: list[dict], message: str, k: int = 2, skip: set[str] = frozenset()) -> list[dict]:
    """The learned sentences most about what the message asks (at most k), best first.

    Only sentences about something asked count. Among them: first the ones that fit the kind of
    question (what it is, or when); then the ones matching more of the words; then ones that
    start with what was asked about; then shorter ones, easier for a child."""
    q = content_words(message)
    if not q:
        return []
    scored = []
    for i, kn in enumerate(knowledge):
        if kn["text"] in skip:
            continue
        words = content_words(kn["text"])
        hit = len(q & words)
        if hit:
            first = _base((_WORD.findall(kn["text"].lower()) or [""])[0])
            scored.append((-_fits(message, kn["text"], q), -hit, -(first in q), len(kn["text"]), i))
    best = sorted(scored)[:k]
    best = [x for x in best if x[:2] == best[0][:2]] if best else []  # a second only if just as fitting
    return [knowledge[i] for *_, i in best]


def respond(knowledge: list[dict], message: str, interest_rank: dict[str, int],
            already_said: set[str] = frozenset()) -> tuple[str, list[str], str | None] | None:
    """(answer, its sources, the topic it does not know or None). The answer comes from what
    it learned; or it says it does not know yet. None when the message is not about anything
    (then its own mind replies)."""
    q = content_words(message)
    if not q:
        return None
    q_asked = is_question(message)
    # a question gets the best answer even if said before; a "did you know" is always new
    found = find(knowledge, message, k=2 if q_asked else 1, skip=frozenset() if q_asked else already_said)
    if found:
        text = " ".join(kn["text"] for kn in found)
        if not q_asked:
            text = "Did you know? " + text
        return text, sorted({kn["source"] for kn in found}), None
    topic = max(q, key=lambda w: (interest_rank.get(w, 0), len(w)))
    said = next(w for w in _WORD.findall(message.lower()) if _base(w) == topic)  # the word as they said it
    return f"I don't know about {said} yet.", [], topic
