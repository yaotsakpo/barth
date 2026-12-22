"""Reflection: Barth experiments on copies of itself to find a better way to learn.

This is one exploit/explore step of population-based training (Jaderberg et al. 2017):
copies of the mind each try a perturbed setting, and the best is kept. Growth trials
add a function-preserving layer (as Net2Net's Net2DeeperNet does). Because Barth's
held-back memories are few, a winner is only kept if it also wins on a second,
different split; one lucky split must not change how Barth learns.

Each trial copies the mind, consolidates on most memories with one setting changed,
and measures surprise on memories held back from that trial. Every trial gets the
same data order and the same budget of replayed memories, so a larger batch means
fewer steps, not more compute.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass

import torch

from .memory import replay_weight
from .settings import KNOBS, TUNABLE

MARGIN = 0.02  # bits/char a change must win by before Barth proposes it


@dataclass
class Trial:
    knob: str | None
    value: float | int | None
    surprise: float


def _neighbours(knob: str, v):
    if knob == "priority":
        return [max(0.0, v - 0.5), v + 0.5]
    out = [v / 2, v * 2]
    if KNOBS[knob].integer:
        out = sorted({max(1, int(round(x))) for x in out} - {v})
    return out


def run_trial(mind, opt, settings: dict, train, hold, budget: int, seed: int,
              grow: bool = False) -> float:
    m, o = copy.deepcopy((mind, opt))
    if grow:
        o.add_param_group({"params": list(m.grow().parameters())})
    for g in o.param_groups:
        g["lr"] = settings["lr"]
    rng = random.Random(seed)
    batch = int(settings["sleep_batch"])
    w = [replay_weight(e, settings["priority"], settings["lesson_focus"]) for e in train]
    for _ in range(max(1, budget // batch)):
        eps = rng.choices(train, weights=w, k=batch)
        loss = m.loss([e.text.encode() for e in eps], [e.weight for e in eps])
        o.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(m.parameters(), 1.0)
        o.step()
    return sum(m.surprise(e.text.encode()) for e in hold) / len(hold)


def reflect(mind, opt, episodes, settings: dict, seed: int, budget: int = 320,
            try_growth: bool = False):
    """Returns (baseline trial, all trials, best change or None).

    try_growth adds a trial of the same mind with one more layer (knob "layers")."""
    eps = list(episodes)
    random.Random(seed).shuffle(eps)
    n_hold = max(4, len(eps) // 5)
    hold, train = eps[:n_hold], eps[n_hold:]
    base = Trial(None, None, run_trial(mind, opt, settings, train, hold, budget, seed))
    trials = []
    for knob in TUNABLE:
        for v in _neighbours(knob, settings[knob]):
            s = dict(settings, **{knob: v})
            trials.append(Trial(knob, v, run_trial(mind, opt, s, train, hold, budget, seed)))
    if try_growth:
        n = mind.config["layers"] + 1
        trials.append(Trial("layers", n, run_trial(mind, opt, settings, train, hold, budget, seed,
                                                   grow=True)))
    best = min(trials, key=lambda t: t.surprise, default=None)
    if not best or best.surprise >= base.surprise - MARGIN:
        return base, trials, None
    # confirm on a different split before believing it
    random.Random(seed + 1).shuffle(eps)
    hold2, train2 = eps[:n_hold], eps[n_hold:]
    s2 = dict(settings) if best.knob == "layers" else dict(settings, **{best.knob: best.value})
    base2 = run_trial(mind, opt, settings, train2, hold2, budget, seed + 1)
    best2 = run_trial(mind, opt, s2, train2, hold2, budget, seed + 1, grow=best.knob == "layers")
    if best2 < base2 - MARGIN:
        return base, trials, best
    return base, trials, None
