# Contributing to Barth

The core stays small. Barth grows through what people add around it. Most useful right now:

1. **Get around the gate.** If Barth can learn from a source or topic its owner did not sign, that is the most important bug there is. Open an issue with the steps.
2. **Add a source.** A place Barth may go to learn, once an owner allows it.
3. **Notice what the owner cares about better.** `barth/interests.py` counts repeated words; there is room to do much better.
4. **Kid-friendly answers.** Pick, or rewrite, what Barth read so a child understands it, without adding anything that did not come from an allowed source.
5. **Write a game.** Games are one way to give Barth experience; see below.

## Add a source

A source is a function from a topic to plain text, registered under the site's name in `barth/sources.py`:

```python
def _gutenberg(topic: str) -> str:
    ...  # fetch, strip markup, return at most MAX_CHARS of text

SOURCES["gutenberg.org"] = _gutenberg
```

A source never decides whether it may be used. Barth asks inbin-gate first, and an owner has to name the site in their signed policy (`barth policy <name> "learn from gutenberg.org about ..."`). Send a polite User-Agent (`USER_AGENT`), and nothing about the user.


## Write a game

```python
# barth_counting/__init__.py
import random
from barth.games import Game

class Counting(Game):
    name = "counting"
    description = "counts things with Barth"

    def round(self, barth, rng: random.Random) -> bool:
        n = rng.randint(1, 5)
        thing = rng.choice(["apple", "star", "stone"])
        barth.hear(" ".join([thing] * n), reply=False)
        said = barth.hear("how many?", recall=False)
        right = str(n)
        barth.praise() if said == right else barth.teach(right)
        return said == right

    def quiz(self, barth, rng: random.Random, n: int) -> dict[str, float]:
        # Measure with barth.say(...) only. Never hear/teach/praise here: a quiz must not teach.
        ...
```

```toml
# pyproject.toml of your package
[project.entry-points."barth.games"]
counting = "barth_counting:Counting"
```

### Rules for games

1. **Talk, don't operate.** Use `hear`, `teach`, `praise`, `say`, `answer`. Never edit `barth.mind` or `barth.memory` directly.
2. **Bring variety.** A game that uses the same ten words teaches Barth to memorize them. Many new names and situations every round teach the skill underneath. Measured: [research/decisions/001-transformer-mind.md](research/decisions/001-transformer-mind.md).
3. **Quiz on what was not drilled.** Test on things the game never asked about, and on words it never used. If copying can pass your quiz, it measures copying.
4. **No knowledge smuggling.** A game may say things to Barth, like a parent. It must not load a pretrained model into Barth's mind.

## Run the tests

```bash
uv sync
uv run pytest
```
