import json

import pytest

from barth.gate import SELF
from barth.life import Barth


@pytest.fixture(autouse=True)
def barth_home(tmp_path, monkeypatch):
    monkeypatch.setenv("BARTH_HOME", str(tmp_path))


def _self_propose(b, knob, value):
    from barth import settings as S
    return b.authority.mint(S.classify(knob, value), value, SELF, "barth.reflect", why="test")


def test_genesis_settings_are_defaults():
    b = Barth.birth("a", seed=1)
    assert b.setting("lr") == 2e-3 and b.who_set("lr") == "genesis default"


def test_barth_may_tune_in_range_learning_settings():
    b = Barth.birth("a", seed=1)
    rec = _self_propose(b, "lr", 4e-3)
    assert rec["class"] == "CORROBORATING"
    assert b.setting("lr") == 4e-3


def test_extreme_self_change_is_held_until_owner_approves():
    b = Barth.birth("a", seed=1)
    rec = _self_propose(b, "lr", 5e-2)
    assert rec["class"] == "PROPOSING" and b.setting("lr") == 2e-3
    assert [r["id"] for r in b.authority.pending()] == [rec["id"]]
    b.approve(rec["id"])
    assert b.setting("lr") == 5e-2 and b.authority.pending() == []


def test_barth_cannot_change_knobs_it_was_not_granted():
    b = Barth.birth("a", seed=1)
    assert _self_propose(b, "learn_steps", 10)["class"] == "PROPOSING"
    assert b.setting("learn_steps") == 10


def test_owner_outranks_barth_regardless_of_recency():
    b = Barth.birth("a", seed=1)
    b.owner_set("lr", "1e-3")
    _self_propose(b, "lr", 4e-3)  # newer, but lower class
    assert b.setting("lr") == 1e-3
    b.owner_set("lr", "auto")  # owner hands it back
    assert b.setting("lr") == 4e-3


def test_policy_cannot_grant_barth_its_own_boundary(tmp_path):
    b = Barth.birth("a", seed=1)
    policy = json.loads((b.path / "policy.json").read_text())
    policy["capabilities"].append({"id": "cap_evil", "principal": SELF, "channels": ["*"],
                                   "predicates": ["gate.*", "learning.*"], "class": "ESTABLISHING"})
    (b.path / "policy.json").write_text(json.dumps(policy))
    b2 = Barth.load("a")
    assert all(c["id"] != "cap_evil" for c in b2.authority.capabilities)
    assert b2.authority.mint("gate.policy", "open", SELF, "barth.reflect")["class"] == "PROPOSING"


def test_decisions_persist_and_settings_survive_restart():
    b = Barth.birth("a", seed=1)
    b.owner_set("sleep_batch", "16")
    assert Barth.load("a").setting("sleep_batch") == 16


def test_reflection_runs_and_any_proposal_goes_through_the_gate():
    b = Barth.birth("a", seed=3)
    b.read("the cat sat on the mat. the dog sat on the log. " * 60)
    r = b.reflect(budget=64)
    assert len(r["trials"]) == 6
    if r["proposal"]:
        assert r["proposal"]["by"] == SELF and r["proposal"]["via"] == "barth.reflect"
        assert r["proposal"]["trace"]


def test_community_game_needs_owner_enable():
    from barth.games import Game

    class Echo(Game):
        name, description = "echo", "says a word, asks it back"

        def round(self, b, rng):
            b.hear("cat", reply=False)
            return b.hear("say cat", recall=False) == "cat"

        def quiz(self, b, rng, n):
            return {"echo": 0.0}

    b = Barth.birth("a", seed=1)
    with pytest.raises(PermissionError):
        b.play(Echo, 2)
    b.enable_game("echo")
    acc, q = b.play(Echo, 2)
    assert q == {"echo": 0.0} and b.life["games"]["echo"][0]["rounds"] == 2
    b.enable_game("echo", False)
    assert not b.may_play(Echo)


def test_builtin_game_plays_and_records_quiz():
    from barth.games import available
    b = Barth.birth("a", seed=2)
    acc, q = b.play(available()["where-is"], 3)
    assert {"untaught", "made-up", "new", "untaught object", "new place"} <= set(q)


def test_growth_preserves_behaviour():
    b = Barth.birth("a", seed=1)
    x = b"the cat is on the mat.\n"
    before = b.mind.surprise(x)
    b.mind.grow()
    assert abs(b.mind.surprise(x) - before) < 1e-5 and b.mind.config["layers"] == 5


def test_barth_may_grow_within_budget_and_keeps_old_brain():
    from barth import settings as S
    b = Barth.birth("a", seed=1)
    rec = b.authority.mint(S.classify_growth(5), 5, SELF, "barth.reflect", why="test")
    assert rec["class"] == "CORROBORATING"
    b._apply_growth()
    assert b.mind.config["layers"] == 5 and (b.path / "mind-4-layers.pt").exists()
    b.hear("still learning after growing")  # the optimizer tracks the new layer
    b.save()
    assert Barth.load("a").mind.config["layers"] == 5


def test_growth_beyond_budget_waits_for_owner():
    from barth import settings as S
    b = Barth.birth("a", seed=1)
    rec = b.authority.mint(S.classify_growth(S.MAX_LAYERS + 1), S.MAX_LAYERS + 1, SELF,
                           "barth.reflect", why="test")
    assert rec["class"] == "PROPOSING"
    b._apply_growth()
    assert b.mind.config["layers"] == 4
    b.approve(rec["id"])
    assert b.mind.config["layers"] == S.MAX_LAYERS + 1
