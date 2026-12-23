"""Interests: what the owner keeps talking about.

Barth's voice names the topic of each message the owner says, in whatever language it was
said ("j'adore les dinosaures" and "i love dinosaurs" are both about dinosaur). A topic the
owner brought up in at least MIN_MESSAGES of their recent messages is something they care
about. Game rounds are not the owner talking, so they are left out.
"""

from __future__ import annotations

MIN_MESSAGES = 2
WINDOW = 60  # only recent messages: interests change


def interests(topics: list[str | None]) -> list[tuple[str, int]]:
    """(topic, in how many recent messages), most talked-about first."""
    seen: dict[str, int] = {}
    for t in topics[-WINDOW:]:
        if t:
            seen[t] = seen.get(t, 0) + 1
    return sorted(((t, n) for t, n in seen.items() if n >= MIN_MESSAGES), key=lambda x: (-x[1], x[0]))
