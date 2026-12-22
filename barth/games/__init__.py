"""Games: the ways people help Barth grow. Anyone can write one.

A game is an experience, not knowledge: it talks to Barth, asks things, and corrects
or praises it, exactly as a person at the keyboard could. It must not touch Barth's
weights or memory directly.

Write a game by subclassing Game and implementing two methods:

    class Counting(Game):
        name = "counting"
        description = "counts things with Barth"

        def round(self, barth, rng) -> bool:
            barth.hear("one apple, two apples.", reply=False)
            said = barth.hear("how many apples?", recall=False)
            right = said == "two apples."
            barth.praise() if right else barth.teach("two apples.")
            return right

        def quiz(self, barth, rng, n) -> dict[str, float]:
            # measure the skill with barth.say(...) only: no hear/teach, no learning
            ...

Publish it as a Python package with an entry point in the "barth.games" group:

    [project.entry-points."barth.games"]
    counting = "barth_counting:Counting"

A Barth only plays community games its owner has enabled (barth enable).
"""

from __future__ import annotations

import random
from importlib.metadata import entry_points


class Game:
    name: str = ""
    description: str = ""
    builtin: bool = False

    def round(self, barth, rng: random.Random) -> bool:
        """Play one round. Return whether Barth got it right."""
        raise NotImplementedError

    def quiz(self, barth, rng: random.Random, n: int) -> dict[str, float]:
        """Measure the skill without learning: only barth.say(). Scores in [0, 1] by group."""
        raise NotImplementedError

    def play(self, barth, rounds: int, seed: int, progress=None) -> float:
        rng = random.Random(seed)
        results: list[bool] = []
        for r in range(rounds):
            results.append(bool(self.round(barth, rng)))
            if progress:
                last = results[-100:]
                progress(r + 1, rounds, sum(last) / len(last))
        last = results[-100:]
        return sum(last) / max(1, len(last))


def in_mind(barth, scene: list[str], question: str) -> str:
    """What Barth has in mind when asked during a quiz: exactly what play gives it.

    Its recent memories plus the scene, searched the same way hear() does, so a quiz
    never puts Barth in a situation play never did. Reads memory, learns nothing.
    """
    from ..memory import frame, relevant_lines
    return frame(relevant_lines(barth.heard_lines()[-500:] + scene, question), question)


def available() -> dict[str, type[Game]]:
    """Built-in games plus every installed community game."""
    from .count import Count
    from .describe import Describe
    from .where_is import WhereIs
    games: dict[str, type[Game]] = {g.name: g for g in (WhereIs, Describe, Count)}
    for ep in entry_points(group="barth.games"):
        try:
            cls = ep.load()
            if isinstance(cls, type) and issubclass(cls, Game) and cls.name:
                games.setdefault(cls.name, cls)
        except Exception:  # a broken community game must not break Barth
            continue
    return games
