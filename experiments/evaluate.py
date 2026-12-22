"""Quiz Barths on a game with many questions, for comparisons less noisy than the
20-question quiz logged during raising. Learns nothing.

    uv run python experiments/evaluate.py count count-same count-grown --n 200
"""

import argparse
import random

from barth.games import available
from barth.life import Barth

p = argparse.ArgumentParser()
p.add_argument("game")
p.add_argument("names", nargs="+")
p.add_argument("--n", type=int, default=200)
p.add_argument("--seed", type=int, default=777)
a = p.parse_args()

game = available()[a.game]
for name in a.names:
    b = Barth.load(name)
    q = game().quiz(b, random.Random(a.seed), a.n)
    rounds = sum(h["rounds"] for h in b.life.get("games", {}).get(a.game, []))
    print(f"{name:24} layers {b.mind.config['layers']}  rounds {rounds:5}  " +
          "  ".join(f"{k} {v:.0%}" for k, v in q.items()), flush=True)
