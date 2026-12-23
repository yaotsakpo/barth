"""Knowledge: what Barth learned by reading, kept sentence by sentence with its source and topic.

Barth answers only from these sentences (see voice.py): when it is asked about an allowed
topic, its voice is given the sentences it learned about that topic, and nothing else.
"""

from __future__ import annotations

import re

MAX_FACTS = 25


def sentences(text: str) -> list[str]:
    out = []
    for s in re.split(r"(?<=[.!?。！？])\s+|\n+", text):
        s = s.strip()
        if 20 <= len(s) <= 300:
            out.append(s)
    return out


def about(knowledge: list[dict], topic: str, limit: int = MAX_FACTS) -> list[dict]:
    """The sentences learned about this topic, in the order they were read (an article's
    opening sentences, which say what the thing is, come first)."""
    return [k for k in knowledge if k.get("topic") == topic][:limit]
