"""How many? A caregiver lists what it sees, then asks how many of one thing there are.

A new skill: the answer is not in what was said, it has to be worked out by counting.

Quiz: names never seen, counts one to four. (No count Barth was never told the word
for: it cannot say a word it never heard.)
Partial grade:
  <group> number   answered with some number word
"""

from __future__ import annotations

import random

from . import Game, in_mind
from .where_is import made_up

NUMBERS = ["one", "two", "three", "four", "five"]
FILLER = ["cat", "dog", "ball", "cup", "box", "bird", "hat", "duck"]


def scene(rng: random.Random, count: int):
    name = made_up(rng)
    items = [name] * count + [rng.choice(FILLER) for _ in range(rng.randint(1, 3))]
    rng.shuffle(items)
    return name, "i see " + ", ".join(f"a {x}" for x in items) + "."


class Count(Game):
    name = "count"
    description = "a caregiver lists what it sees, then asks how many of one thing"
    builtin = True

    def round(self, b, rng: random.Random) -> bool:
        count = rng.randint(1, 4)
        name, line = scene(rng, count)
        b.hear(line, reply=False)
        said = b.hear(f"how many {name}?", recall=False)
        right = NUMBERS[count - 1] + "."
        b.praise() if said == right else b.teach(right)
        return said == right

    def quiz(self, b, rng: random.Random, n: int = 20) -> dict[str, float]:
        out = {}
        for group, counts in {"made-up": [1, 2, 3, 4]}.items():
            exact = number = 0
            for _ in range(n):
                count = rng.choice(counts)
                name, line = scene(rng, count)
                q = f"how many {name}?"
                said = b.say(in_mind(b, [line], q), recall=False, temperature=0.01)
                exact += said == NUMBERS[count - 1] + "."
                number += said.rstrip(".") in NUMBERS
            out[group] = exact / n
            out[f"{group} number"] = number / n
        return out
