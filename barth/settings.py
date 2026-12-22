"""How Barth learns: the settings it lives by, and which changes count as extreme.

classify() is the consequence step (like inbin-gate's consequences.mjs): it reads the
value to decide *which predicate* a change falls under. The authority decision that
follows never reads the value.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Knob:
    name: str
    default: float
    safe: tuple[float, float]  # inside: ordinary change. outside: extreme, needs the owner
    integer: bool
    meaning: str


KNOBS = {k.name: k for k in [
    Knob("lr", 2e-3, (2.5e-4, 8e-3), False, "how big each learning step is"),
    Knob("sleep_batch", 8, (2, 32), True, "memories replayed together per sleep step"),
    Knob("priority", 1.0, (0.0, 2.0), False, "how much replay favours surprising memories (0 = evenly)"),
    Knob("learn_steps", 10, (1, 20), True, "learning steps after each thing it hears"),
    Knob("replay_mix", 3, (0, 10), True, "old memories mixed into each awake step (less forgetting)"),
    Knob("lesson_focus", 4.0, (1.0, 16.0), False, "how much more replay goes to moments it was taught or praised"),
    Knob("replay_correction", 0.5, (0.0, 1.0), False, "how much sleep corrects for favouring surprising memories (PER)"),
    Knob("practice_focus", 4.0, (1.0, 16.0), False, "how much more sleep replays topics it decided to practise"),
    Knob("renewal", 1e-4, (0.0, 1e-3), False, "share of its least-used neurons refreshed per step, to stay able to learn"),
]}

MAX_LAYERS = 8  # growing beyond this many layers needs the owner

TUNABLE = ["lr", "sleep_batch", "priority"]  # the ones Barth can test on itself during sleep


def parse(knob: str, raw) -> float | int | str:
    if knob not in KNOBS:
        raise ValueError(f"unknown setting {knob}; known: {', '.join(KNOBS)}")
    if raw == "auto":
        return "auto"
    v = float(raw)
    if v < 0 or (knob == "lr" and v <= 0):
        raise ValueError(f"{knob} must be positive")
    return int(round(v)) if KNOBS[knob].integer else v


def classify(knob: str, value) -> str:
    """The predicate a change falls under: learning.<knob> or learning.<knob>.extreme."""
    if value == "auto":
        return f"learning.{knob}"
    lo, hi = KNOBS[knob].safe
    return f"learning.{knob}" if lo <= value <= hi else f"learning.{knob}.extreme"


def predicates(knob: str) -> list[str]:
    return [f"learning.{knob}", f"learning.{knob}.extreme"]


def classify_growth(layers: int) -> str:
    return "structure.layers" if layers <= MAX_LAYERS else "structure.layers.extreme"
