"""Raise a Barth for a long time with a game, sleeping between sessions, and log the quiz.

    uv run python experiments/raise.py <name> --cycles 60 --rounds 100 --sleep 300

Creates the Barth if it does not exist (in ~/.barth, or $BARTH_HOME), saves it after
every cycle, so you can stop at any time and talk to it with: barth talk <name>.
Appends one JSON line per cycle to ~/.barth/<name>/raise-log.jsonl.
"""

import argparse
import json
import time

from barth.games import available
from barth.life import Barth

p = argparse.ArgumentParser()
p.add_argument("name")
p.add_argument("--game", default="where-is")
p.add_argument("--cycles", type=int, default=60)
p.add_argument("--rounds", type=int, default=100)
p.add_argument("--sleep", type=int, default=300)
p.add_argument("--seed", type=int, default=1)
a = p.parse_args()

try:
    b = Barth.load(a.name)
except FileNotFoundError:
    b = Barth.birth(a.name, a.seed)
game = available()[a.game]
t0 = time.time()
for c in range(a.cycles):
    acc, q = b.play(game, a.rounds)
    b.sleep(a.sleep)
    b.save()
    row = {"cycle": c + 1, "minutes": round((time.time() - t0) / 60, 1), "memories": len(b.memory),
           "rounds_total": sum(h["rounds"] for h in b.life["games"][a.game]), "play": round(acc, 3),
           **{k: round(v, 3) for k, v in q.items()}}
    with (b.path / "raise-log.jsonl").open("a") as f:
        f.write(json.dumps(row) + "\n")
    parts = "  ".join(f"{k} {v:.0%}" for k, v in q.items() if not k.endswith(("new", "new object", "new place")))
    print(f"cycle {c + 1:3} {row['minutes']:6.1f} min  rounds {row['rounds_total']:5}  play {acc:.0%}  {parts}",
          flush=True)
