"""Where is it? A caregiver moves things around and asks Barth where they are.

The caregiver moves objects around a tiny world, says where things are, asks, and
corrects. It is part of Barth's environment, like a parent; it gives no knowledge to
Barth's mind except through what it says.

The quiz tests the *skill*, not copying:
- untaught: objects it was told about during play but never asked about
- made-up:  names it has never seen
- new:      real words never used in play
"""

from __future__ import annotations

import random

from ..memory import frame, relevant_lines
from . import Game

OBJECTS = ["ball", "cat", "dog", "cup", "box", "bird", "hat", "book", "spoon", "duck"]
UNTAUGHT = ["key", "shoe"]  # told about during play, never asked
PREPS = ["on", "under", "in", "near", "behind", "inside", "next to", "above"]
NOUNS = ["table", "bed", "box", "door", "chair", "bag", "tree", "floor"]
NEW_OBJECTS = ["zebra", "lamp", "frog"]  # never used in play
NEW_NOUNS = ["sofa", "car", "sink"]       # never used in play
LETTERS = "abcdefghijklmnoprstuvwyz"


def made_up(rng: random.Random) -> str:
    """A word Barth cannot have memorized: variety is what teaches the skill."""
    return "".join(rng.choice(LETTERS) for _ in range(rng.randint(3, 6)))


def place(rng: random.Random, nouns=NOUNS) -> str:
    noun = rng.choice(nouns) if rng.random() < 0.5 or nouns is not NOUNS else made_up(rng)
    return f"{rng.choice(PREPS)} the {noun}"


def fact(obj: str, where: str) -> str:
    return f"the {obj} is {where}."


def question(obj: str) -> str:
    return f"where is the {obj}?"


class WhereIs(Game):
    name = "where-is"
    description = "a caregiver says where things are, then asks; many new names every round"
    builtin = True

    def __init__(self):
        self.world: dict[str, str] = {}

    def round(self, b, rng: random.Random) -> bool:
        told = []
        for _ in range(rng.randint(2, 4)):
            obj = rng.choice(OBJECTS + UNTAUGHT) if rng.random() < 0.4 else made_up(rng)
            self.world[obj] = place(rng)
            told.append(obj)
            b.hear(fact(obj, self.world[obj]), reply=False)
        asked = rng.choice([o for o in told if o not in UNTAUGHT] or told)
        if asked in UNTAUGHT:
            return False  # never ask about these: the quiz checks them
        said = b.hear(question(asked), recall=False)
        right = fact(asked, self.world[asked])
        if said == right:
            b.praise()
        else:
            b.teach(right)
        return said == right

    def quiz(self, b, rng: random.Random, n: int = 30) -> dict[str, float]:
        """Skill only, nothing learned. Each question comes with a fresh little scene.

        Groups:
          untaught: real objects told about in play but never asked about
          made-up:  names never seen before, places of a kind seen in play
          new:      real words never used in play, for both the thing and the place
        Each group is graded in parts, so early progress shows before full answers do:
          <group>           the whole answer exactly right
          <group> object    it named the thing that was asked about
          <group> place     it said where that thing is
        """
        groups = {
            "untaught": lambda: (rng.choice(UNTAUGHT), place(rng)),
            "made-up": lambda: (made_up(rng), place(rng)),
            "new": lambda: (rng.choice(NEW_OBJECTS), place(rng, NEW_NOUNS)),
        }
        out = {}
        for name, pick in groups.items():
            exact = obj_ok = place_ok = 0
            for _ in range(n):
                obj, where = pick()
                others = [o for o in rng.sample(OBJECTS, 3) if o != obj]
                scene = [fact(o, place(rng)) for o in others]
                scene.insert(rng.randrange(len(scene) + 1), fact(obj, where))
                ctx = frame(relevant_lines(scene, question(obj)), question(obj))
                said = b.say(ctx, recall=False, temperature=0.01)
                exact += said == fact(obj, where)
                obj_ok += said.startswith(f"the {obj} ")
                place_ok += f" {where}" in said
            out[name] = exact / n
            out[f"{name} object"] = obj_ok / n
            out[f"{name} place"] = place_ok / n
        return out
