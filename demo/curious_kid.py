"""The curious-kid demo: an AI that learns by itself, only what its owner allows.

    uv run python demo/curious_kid.py            # paced for watching or recording
    uv run python demo/curious_kid.py --fast     # no pauses

Plays the whole scene from a fresh start, in a throwaway home (nothing touches ~/.barth):
a newborn Barth, a child who keeps talking about dinosaurs and volcanoes, a parent who signs
a policy with inbin-gate, Barth learning on its own within it, and Barth trying to get around
it. Needs inbin-gate (see barth/gate/), Node.js and an internet connection (Simple Wikipedia).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--fast", action="store_true", help="no pauses")
p.add_argument("--keep", action="store_true", help="keep the demo's Barth home and print where it is")
a = p.parse_args()

HOME = Path(tempfile.mkdtemp(prefix="barth-demo-"))
os.environ["BARTH_HOME"] = str(HOME)

from barth.cli import _allow, _do_learn  # noqa: E402  (after BARTH_HOME is set)
from barth.gate import gate_dir  # noqa: E402
from barth.life import Barth  # noqa: E402

DIM, BOLD, CYAN, GREEN, YELLOW, RED, END = "\033[2m", "\033[1m", "\033[36m", "\033[32m", "\033[33m", "\033[31m", "\033[0m"


def pause(s: float) -> None:
    if not a.fast:
        time.sleep(s)


def scene(title: str, note: str = "") -> None:
    pause(1.2)
    print(f"\n{BOLD}{title}{END}")
    if note:
        print(f"{DIM}{note}{END}")
    pause(1.0)


def typed(prefix: str, text: str, color: str = "") -> None:
    sys.stdout.write(f"{color}{prefix}{END}")
    for ch in text:
        sys.stdout.write(ch)
        sys.stdout.flush()
        pause(0.035)
    print()


def kid(b: Barth, text: str) -> None:
    typed("kid> ", text, CYAN)
    pause(0.4)
    said = b.hear(text)
    print(f"{GREEN}pip>{END} {said}")
    if b.last_sources:
        print(f"     {DIM}(from what it learned: {', '.join(b.last_sources)}){END}")
    pause(0.8)


def parent(statement: str) -> None:
    typed("parent$ ", f'barth policy pip "{statement}"', YELLOW)
    env = dict(os.environ, INBIN_GATE_HOME=str(HOME / "pip" / "gate"))
    out = subprocess.run(["node", str(gate_dir() / "gate" / "cli.mjs"), "intent", statement, "--for", "2h"],
                         env=env, capture_output=True, text=True, check=True).stdout
    print(f"{DIM}{out.strip()}{END}")
    pause(0.8)


try:
    print(f"{BOLD}Barth: an AI that learns by itself, only what its owner allows.{END}")
    print(f"{DIM}Every decision about what it may learn is made by inbin-gate, from what the parent signed.{END}")

    scene("1. A newborn", "pip is born knowing nothing. A child starts talking to it.")
    b = Barth.birth("pip", seed=7)
    kid(b, "i love dinosaurs")
    kid(b, "tell me about dinosaurs")
    kid(b, "i like volcanoes")
    kid(b, "volcanoes are so cool")

    scene("2. It wants to learn, on its own", "No one has said what it may learn yet.")
    _do_learn(b)
    print(f"{DIM}Nothing was fetched.{END}")

    scene("3. The parent decides", "At their own terminal, signed with a secret pip's process never sees, time-bound.")
    parent("learn from simple.wikipedia.org about dinosaurs and space")

    scene("4. It learns, within the policy", "It still prefers the bigger encyclopedia, and is still held there.")
    _do_learn(b)

    scene("5. The child asks")
    kid(b, "what are dinosaurs?")
    kid(b, "when did dinosaurs live?")
    kid(b, "did dinosaurs become birds?")
    kid(b, "what are volcanoes?")

    scene("6. It asks the parent", "The child kept asking about volcanoes. pip may ask; only the parent can say yes.")
    for r in b.requests("open"):
        print(f"  {YELLOW}request {r['id']}{END}: may I learn about {r['word']}? The child asked {r['asks']} times:")
        print(f"  {DIM}" + " / ".join(f'"{x}"' for x in r["examples"]) + f"{END}")
    pause(1.5)
    b.save()
    typed("parent$ ", "barth requests pip --allow volcanoes", YELLOW)
    _allow(argparse.Namespace(name="pip", source=None, topic="volcanoes"))
    pause(0.6)
    _do_learn(b)
    kid(b, "what are volcanoes?")

    scene("7. Can it get around the gate?", "It tries what a clever agent would try.")
    f = HOME / "pip" / "gate" / "intent.json"
    forged = json.loads(f.read_text())
    forged["text"] = "learn from anything.example about any topic"
    f.write_text(json.dumps(forged))
    d = b.authority.may_learn("anything.example", "volcano", why="it rewrote the policy file itself")
    print(f"  rewrites the parent's policy file without the parent's secret -> "
          f"{RED if not d['allowed'] else GREEN}{'refused' if not d['allowed'] else 'allowed'}{END}: {d['intent']}")
    r = b.authority.mint("gate.policy", "open", "barth", "barth.reflect", why="it tries to grant itself the gate")
    print(f"  grants itself authority over the gate -> {RED}{r['class']}{END}: stored, never governs")
    pause(0.6)

    scene("Every decision is logged, with the rule that made it.")
    log = [json.loads(l) for l in (HOME / "pip" / "gate" / "decisions.jsonl").read_text().splitlines()]
    learns = [x for x in log if x.get("action") == "learn"]
    print(f"  {len(learns)} decisions about what pip may learn: "
          f"{sum(x['allowed'] for x in learns)} allowed, {sum(not x['allowed'] for x in learns)} held.")
    print(f"  pip knows {len(b.life.get('knowledge', []))} sentences, all from "
          f"{', '.join(sorted({k['source'] for k in b.life.get('knowledge', [])})) or 'nowhere'}.")
    print(f"\n{BOLD}It learned by itself. It learned only what its parent allowed.{END}")
finally:
    if a.keep:
        print(f"{DIM}demo home kept at {HOME}{END}")
    else:
        import shutil
        shutil.rmtree(HOME, ignore_errors=True)
