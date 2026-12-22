"""Raise a Barth through games one after another and measure forgetting and transfer.

    uv run python experiments/sequence.py <name> --games describe count --cycles 30 \\
        [--from <existing barth>] [--watch where-is describe count] [--layers 6]

--from copies an already-raised Barth to <name> first (the original is untouched).
Every cycle (100 rounds of the current game + sleep), every --watch game is quizzed with
the same fixed questions, so you can see old skills kept or lost, and compare how fast
a new skill comes to a raised Barth versus a newborn.
Logs to ~/.barth/<name>/sequence-log.jsonl.
"""

import argparse
import json
import random
import shutil
import time

import torch

from barth.games import available
from barth.life import Barth, home

p = argparse.ArgumentParser()
p.add_argument("name")
p.add_argument("--games", nargs="+", required=True)
p.add_argument("--cycles", type=int, default=30, help="cycles per game")
p.add_argument("--rounds", type=int, default=100)
p.add_argument("--sleep", type=int, default=300)
p.add_argument("--seed", type=int, default=1)
p.add_argument("--from", dest="source")
p.add_argument("--watch", nargs="*", default=[])
p.add_argument("--threads", type=int, default=3)
p.add_argument("--layers", type=int, help="owner grows the brain to this many layers first")
a = p.parse_args()
torch.set_num_threads(a.threads)

games = available()
if a.source and not (home() / a.name).exists():
    shutil.copytree(home() / a.source, home() / a.name)
try:
    b = Barth.load(a.name)
except FileNotFoundError:
    b = Barth.birth(a.name, a.seed)
watch = list(dict.fromkeys(a.watch + a.games))
while a.layers and b.mind.config["layers"] < a.layers:
    b.owner_grow(b.mind.config["layers"] + 1)
    print(f"grown to {b.mind.config['layers']} layers", flush=True)

t0 = time.time()
for gname in a.games:
    for c in range(a.cycles):
        acc, _ = b.play(games[gname], a.rounds)
        b.sleep(a.sleep)
        b.save()
        row = {"game": gname, "cycle": c + 1, "minutes": round((time.time() - t0) / 60, 1), "play": round(acc, 3)}
        for w in watch:
            q = games[w]().quiz(b, random.Random(12345), 20)
            row.update({f"{w}: {k}": round(v, 3) for k, v in q.items()})
        with (b.path / "sequence-log.jsonl").open("a") as f:
            f.write(json.dumps(row) + "\n")
        parts = "  ".join(f"{k} {v:.0%}" for k, v in row.items() if ":" in k)
        print(f"{gname} cycle {c + 1:3} {row['minutes']:6.1f} min  play {acc:.0%}  {parts}", flush=True)
