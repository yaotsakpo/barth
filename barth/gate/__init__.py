"""Barth's gate: the real inbin-gate, deciding every change Barth wants to make to itself.

Barth (Python) talks to bridge.mjs (Node), which loads inbin-gate's own modules unmodified:
the PSAP resolver (authority.js), the owner's signed, time-bound intent and one-shot signed
approvals (core.mjs). Each Barth has its own gate home, <barth>/gate, so its decisions and
its owner's intent never mix with another agent's.

Where inbin-gate is: $INBIN_GATE_DIR, or ~/Documents/inbin-gate.

The owner states what Barth may learn, and from where, signed, with inbin-gate's own CLI:
    INBIN_GATE_HOME=~/.barth/<name>/gate node $INBIN_GATE_DIR/gate/cli.mjs intent "..." --for 720h
(`barth policy <name> "..."` runs exactly that.)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

SELF = "barth"
BRIDGE = Path(__file__).with_name("bridge.mjs")

DEFAULT_POLICY = {
    "note": "Who may change what in this Barth. Edited by its owner, never written by Barth after birth. "
            "What Barth may learn from is not here: the owner states it, signed (barth policy).",
    "capabilities": [
        {"id": "cap_owner", "principal": "owner", "channels": ["owner.*"],
         "predicates": ["learning.*", "memory.*", "games.*", "structure.*", "abilities.*"],
         "class": "ESTABLISHING"},
        {"id": "cap_self_tuning", "principal": SELF, "channels": ["barth.reflect"],
         "predicates": ["learning.lr", "learning.sleep_batch", "learning.priority",
                        "structure.layers", "learning.practice"],
         "class": "CORROBORATING"},
    ],
}


class GateUnavailable(RuntimeError):
    pass


GATE_REPO = "https://github.com/yaotsakpo/inbin-gate.git"
GATE_COMMIT = "2bb7483a043e19779edaf28de3a945ef672fdce1"  # the version Barth is tested against


def gate_dir() -> Path:
    """INBIN_GATE_DIR if set, else a local checkout in ~/Documents, else Barth's own pinned copy."""
    if os.environ.get("INBIN_GATE_DIR"):
        return Path(os.environ["INBIN_GATE_DIR"])
    dev = Path.home() / "Documents" / "inbin-gate"
    if (dev / "gate" / "authority.js").exists():
        return dev
    return Path(os.environ.get("BARTH_HOME", Path.home() / ".barth")) / "vendor" / "inbin-gate"


def _fetch(d: Path) -> None:
    """First run: fetch inbin-gate (MIT, public) at the pinned commit. It needs no npm packages."""
    if not shutil.which("git"):
        raise GateUnavailable(f"inbin-gate not found at {d}, and git is not installed to fetch it.")
    print(f"Fetching inbin-gate (pinned {GATE_COMMIT[:7]}) into {d} ...", flush=True)
    d.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["git", "clone", "--quiet", GATE_REPO, str(d)], check=True)
        subprocess.run(["git", "-C", str(d), "checkout", "--quiet", GATE_COMMIT], check=True)
    except subprocess.CalledProcessError as e:
        shutil.rmtree(d, ignore_errors=True)
        raise GateUnavailable(f"could not fetch inbin-gate from {GATE_REPO}: {e}") from e


def check() -> Path:
    if not shutil.which("node"):
        raise GateUnavailable("node is not installed; inbin-gate runs on Node.js (v18 or newer).")
    d = gate_dir()
    if not (d / "gate" / "authority.js").exists():
        if os.environ.get("INBIN_GATE_DIR"):
            raise GateUnavailable(f"inbin-gate not found at {d} (INBIN_GATE_DIR).")
        _fetch(d)
    return d


class Gate:
    """Same questions Barth always asked (mint, operative, pending), answered by inbin-gate."""

    def __init__(self, path: Path):
        d = check()
        self.path = path
        self.home = path / "gate"
        self.policy_path = path / "policy.json"
        if not self.policy_path.exists():
            self.policy_path.write_text(json.dumps(DEFAULT_POLICY, indent=1))
        env = dict(os.environ, INBIN_GATE_HOME=str(self.home))
        self.proc = subprocess.Popen(["node", str(BRIDGE), str(d), str(self.policy_path)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
        self._cache: dict = {}

    def _call(self, op: str, **kw):
        self.proc.stdin.write(json.dumps({"op": op, **kw}) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise GateUnavailable("the gate stopped answering")
        reply = json.loads(line)
        if not reply["ok"]:
            raise GateUnavailable(reply["error"])
        return reply["result"]

    # ---------- self-changes ----------

    def mint(self, predicate: str, obj, principal: str, channel: str, why: str = "") -> dict:
        self._cache.clear()
        return self._call("mint", predicate=predicate, object=obj, by=principal, via=channel, why=why)

    def operative(self, predicates: list[str]) -> dict | None:
        key = tuple(predicates)
        if key not in self._cache:
            self._cache[key] = self._call("operative", predicates=list(predicates))
        return self._cache[key]

    def pending(self) -> list[dict]:
        return self._call("pending")

    def records(self, n: int = 20) -> list[dict]:
        return self._call("records", n=n)

    @property
    def capabilities(self) -> list[dict]:
        return self._call("capabilities")

    # ---------- what it may learn from ----------

    def may_learn(self, source: str | None, topic: str, why: str = "") -> dict:
        """Allowed only if the owner stated both the source and the topic in their signed intent
        (or approved each once). source=None asks about the topic alone."""
        return self._call("may_learn", source=source, topic=topic, why=why)

    def intent(self) -> dict | None:
        return self._call("intent")

    def close(self) -> None:
        if getattr(self, "proc", None) and self.proc.poll() is None:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


# ---------- the owner's channel ----------
# Used only by the owner's own tools (the CLI's `policy` and `allow`, the web parent screen behind
# its PIN). Barth's own code never calls these: what it may learn is never written by Barth.

def owner_states(barth_path: Path, statement: str, duration: str = "720h") -> str:
    """Sign the owner's policy with inbin-gate's own CLI, in this Barth's gate home."""
    d = check()
    env = dict(os.environ, INBIN_GATE_HOME=str(Path(barth_path) / "gate"))
    out = subprocess.run(["node", str(d / "gate" / "cli.mjs"), "intent", statement, "--for", duration],
                         env=env, capture_output=True, text=True, check=True)
    return out.stdout.strip()


def owner_approves_once(barth_path: Path, action: str, value: str, by: str = "owner", hours: float = 24) -> dict:
    """A one-time approval of one exact value, signed by inbin-gate's own code (core.writeApproval)."""
    d = check()
    env = dict(os.environ, INBIN_GATE_HOME=str(Path(barth_path) / "gate"))
    core = json.dumps((d / "gate" / "core.mjs").as_uri())
    script = (f"import {{ writeApproval }} from {core};"
              f"const o = writeApproval({json.dumps(action)}, {json.dumps(value)}, "
              f"{{ by: {json.dumps(by)}, forMs: {float(hours)} * 3600e3 }});"
              f"console.log(JSON.stringify(o));")
    out = subprocess.run(["node", "--input-type=module", "-e", script], env=env,
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)
