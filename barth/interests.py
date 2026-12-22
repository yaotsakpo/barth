"""Interests: what the owner keeps talking about.

Deliberately simple: a word the owner used in at least MIN_MESSAGES different messages,
that is not one of the most common English words, is something they care about.
"dinosaurs" and "dinosaur" count as one. Game rounds are not the owner talking, so
they are left out.
"""

from __future__ import annotations

import re

MIN_MESSAGES = 2
COMMON = set("""a about above after again all also am an and any are as at be because been before
being below between both but by can could did do does doing down during each few for from further
had has have having he her here hers him his how i if in into is it its just like me more most my
no nor not now of off on once only or other our out over own same she should so some such than that
the their them then there these they this those through to too under until up very was we were what
when where which while who whom why will with would you your yours yes okay ok hello hi hey please
thanks thank know think want tell said say see look much many really today tomorrow yesterday good
great love lot lots thing things something anything everything maybe sure well right let lets go
going get got make made""".split())

_WORD = re.compile(r"[a-z]+")


def _base(w: str) -> str:
    """One form for singular and plural: dinosaurs -> dinosaur, volcanoes -> volcano, stories -> story."""
    if len(w) <= 4:
        return w
    if w.endswith("ies"):
        return w[:-3] + "y"
    if w.endswith(("oes", "ches", "shes", "xes", "zes", "sses")):
        return w[:-2]
    if w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def interests(messages: list[str]) -> list[tuple[str, int]]:
    """(topic, in how many messages), most talked-about first."""
    seen: dict[str, int] = {}
    for m in messages:
        for w in {_base(w) for w in _WORD.findall(m.lower()) if len(w) >= 4 and w not in COMMON}:
            seen[w] = seen.get(w, 0) + 1
    return sorted(((w, n) for w, n in seen.items() if n >= MIN_MESSAGES), key=lambda x: (-x[1], x[0]))
