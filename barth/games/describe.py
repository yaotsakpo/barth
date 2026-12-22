"""What is it like? A caregiver describes things, then asks about one quality.

Different from where-is: the answer is a single word, and Barth must pick the quality
of the right *kind* (color or size) about the right thing.

Variety matters: if play only ever used a few color words, Barth would memorize the
list instead of reading the answer from what it was told. So in play, qualities are
often made-up words too ("the color of the zos is blik.").

Quiz groups:
  made-up:    names never seen, qualities from play
  new words:  names never seen, real quality words never used in play (pink, gray, long, short)
Partial grade:
  <group> kind   answered with the quality of the asked kind that was in the scene
                 for some thing, i.e. read the right kind of line, maybe for the wrong thing
"""

from __future__ import annotations

import random

from . import Game, in_mind
from .where_is import made_up

COLORS = ["red", "blue", "green", "yellow", "white", "black"]
SIZES = ["big", "small", "tiny", "huge"]
NEW_COLORS = ["pink", "gray"]
NEW_SIZES = ["long", "short"]
FILLER = ["cat", "dog", "ball", "cup", "box", "bird", "hat", "duck"]
ASK = {"color": "what color is the {}?", "size": "how big is the {}?"}


def scene(rng: random.Random, colors=COLORS, sizes=SIZES, invent: float = 0.0):
    """A few things, each with a color and a size. Returns (lines, things).

    invent: chance that a quality is a made-up word instead of one from the lists.
    """
    def pick(words):
        return made_up(rng) if rng.random() < invent else rng.choice(words)

    things = {}
    lines = []
    for name in [made_up(rng)] + rng.sample(FILLER, rng.randint(1, 2)):
        things[name] = {"color": pick(colors), "size": pick(sizes)}
        lines.append(f"the color of the {name} is {things[name]['color']}.")
        lines.append(f"the size of the {name} is {things[name]['size']}.")
    rng.shuffle(lines)
    return lines, things


class Describe(Game):
    name = "describe"
    description = "a caregiver says what things look like, then asks about one quality"
    builtin = True

    def round(self, b, rng: random.Random) -> bool:
        lines, things = scene(rng, invent=0.5)
        for line in lines:
            b.hear(line, reply=False)
        name = next(iter(things))  # always ask about the made-up one: it cannot be remembered
        kind = rng.choice(list(ASK))
        said = b.hear(ASK[kind].format(name), recall=False)
        right = things[name][kind] + "."
        b.praise() if said == right else b.teach(right)
        return said == right

    def quiz(self, b, rng: random.Random, n: int = 20) -> dict[str, float]:
        out = {}
        for group, (colors, sizes) in {"made-up": (COLORS, SIZES),
                                       "new words": (NEW_COLORS, NEW_SIZES)}.items():
            exact = kind_ok = 0
            for _ in range(n):
                lines, things = scene(rng, colors, sizes)
                name = next(iter(things))
                kind = rng.choice(list(ASK))
                q = ASK[kind].format(name)
                said = b.say(in_mind(b, lines, q), recall=False, temperature=0.01)
                exact += said == things[name][kind] + "."
                kind_ok += said.rstrip(".") in {t[kind] for t in things.values()}
            out[group] = exact / n
            out[f"{group} kind"] = kind_ok / n
        return out
