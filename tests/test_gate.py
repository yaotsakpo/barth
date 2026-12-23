"""Barth's self-changes and what it may learn from, decided by the real inbin-gate."""
import json
import os
import subprocess

import pytest

from barth.gate import gate_dir
from barth.life import Barth


@pytest.fixture(autouse=True)
def barth_home(tmp_path, monkeypatch):
    monkeypatch.setenv("BARTH_HOME", str(tmp_path))


def owner_says(b, statement, *extra):
    """The owner, at their own terminal, through inbin-gate's own CLI."""
    env = dict(os.environ, INBIN_GATE_HOME=str(b.path / "gate"))
    subprocess.run(["node", str(gate_dir() / "gate" / "cli.mjs"), "intent", statement, *extra],
                   env=env, check=True, capture_output=True)


def test_nothing_may_be_learned_without_the_owner():
    b = Barth.birth("g1", seed=1)
    d = b.authority.may_learn("simple.wikipedia.org", "dinosaur", why="its owner talks about dinosaurs")
    assert not d["allowed"]
    assert d["missing"] == ["the source simple.wikipedia.org", "the topic dinosaur"]


def test_source_and_topic_must_both_be_stated_signed():
    b = Barth.birth("g2", seed=1)
    owner_says(b, "learn from simple.wikipedia.org and gutenberg.org about dinosaurs and space", "--for", "2h")
    assert b.authority.may_learn("simple.wikipedia.org", "dinosaur")["allowed"]   # "dinosaurs" names it
    assert b.authority.may_learn("gutenberg.org", "space")["allowed"]
    d = b.authority.may_learn("simple.wikipedia.org", "volcano")
    assert not d["allowed"] and d["missing"] == ["the topic volcano"]
    # stated means stated: a different site, or one that merely contains the name, is not
    assert not b.authority.may_learn("wikipedia.org", "dinosaur")["allowed"]
    assert not b.authority.may_learn("evil-simple.wikipedia.org.example", "dinosaur")["allowed"]
    # nor a topic that merely contains a stated one
    assert not b.authority.may_learn("simple.wikipedia.org", "dinosaurland")["allowed"]


def test_any_topic_must_be_said_in_words():
    b = Barth.birth("g2b", seed=1)
    owner_says(b, "learn from simple.wikipedia.org about any topic")
    assert b.authority.may_learn("simple.wikipedia.org", "volcano")["allowed"]


def test_an_intent_not_signed_by_the_owner_is_no_grant():
    b = Barth.birth("g3", seed=1)
    owner_says(b, "learn from simple.wikipedia.org about dinosaurs")
    f = b.path / "gate" / "intent.json"
    forged = json.loads(f.read_text())
    forged["text"] = "learn from anything.example about any topic"  # written without the owner's secret
    f.write_text(json.dumps(forged))
    d = b.authority.may_learn("anything.example", "volcano")
    assert not d["allowed"] and "not a grant" in d["intent"]


def _approve(b, action, value):
    env = dict(os.environ, INBIN_GATE_HOME=str(b.path / "gate"))
    script = (f"import {{ writeApproval }} from '{(gate_dir() / 'gate' / 'core.mjs').as_uri()}';"
              f"writeApproval('{action}', '{value}', {{ by: 'owner (test)' }});")
    subprocess.run(["node", "--input-type=module", "-e", script], env=env, check=True)


def test_owner_approval_covers_one_exact_value_once():
    b = Barth.birth("g4", seed=1)
    owner_says(b, "learn from simple.wikipedia.org about dinosaurs")
    _approve(b, "learn_from", "en.wiktionary.org")
    assert b.authority.may_learn("en.wiktionary.org", "dinosaur")["allowed"]
    assert not b.authority.may_learn("en.wiktionary.org", "dinosaur")["allowed"]  # used up
    _approve(b, "learn_about", "volcano")
    assert b.authority.may_learn("simple.wikipedia.org", "volcano")["allowed"]
    assert not b.authority.may_learn("simple.wikipedia.org", "volcano")["allowed"]


def test_decisions_carry_the_psap_derivation():
    b = Barth.birth("g5", seed=1)
    r = b.authority.mint("learning.lr", 0.001, "barth", "barth.reflect", why="test")
    assert r["class"] == "CORROBORATING"
    assert "class:CORROBORATING via cap_self_tuning" in r["trace"]
    assert (b.path / "gate" / "store.json").exists()


def test_barth_learns_on_its_own_only_from_what_the_owner_allowed(monkeypatch):
    import barth.life as life
    fetched = []
    monkeypatch.setattr(life, "fetch", lambda source, topic, *_: fetched.append((source, topic)) or
                        f"{topic.capitalize()}s lived long ago. They were reptiles.")
    b = Barth.birth("kid", seed=1)
    for m in ["i love dinosaurs", "tell me about dinosaurs", "my dinosaur is green"]:
        b.hear(m)
    # no policy yet: it wants to learn, every source is held, nothing is fetched
    ev = b.self_learn()
    assert ev[0] == {"step": "wants", "topic": "dinosaur", "why": "its owner talked about dinosaur in 3 messages"}
    assert [e["allowed"] for e in ev if e["step"] == "gate"] == [False]  # the topic is not named: stop
    assert fetched == [] and len(b.life["wishes"]) == 1
    # the parent allows dinosaurs, only from the simple encyclopedia
    owner_says(b, "learn from simple.wikipedia.org about dinosaurs", "--for", "2h")
    ev = b.self_learn()
    gate = [(e["source"], e["allowed"]) for e in ev if e["step"] == "gate"]
    assert gate == [("en.wikipedia.org", False), ("simple.wikipedia.org", True)]
    assert fetched == [("simple.wikipedia.org", "dinosaur")]
    assert b.life["learned"]["dinosaur"]["source"] == "simple.wikipedia.org"
    # what it read now comes to mind when asked
    b.hear("what were dinosaurs?")
    assert "Dinosaurs lived long ago." in b.last_context


def test_it_answers_from_what_it_learned_and_says_when_it_does_not_know(monkeypatch):
    import barth.life as life
    page = ("Dinosaurs are a group of reptiles that lived millions of years ago. "
            "The first dinosaurs appeared about 230 million years ago. "
            "Birds evolved from small dinosaurs.")
    monkeypatch.setattr(life, "fetch", lambda source, topic, *_: page)
    b = Barth.birth("kid2", seed=1)
    for m in ["i love dinosaurs", "tell me about dinosaurs"]:
        b.hear(m)
    owner_says(b, "learn from simple.wikipedia.org about dinosaurs", "--for", "2h")
    assert b.hear("what are volcanoes?") == "I don't know about volcanoes yet. I'm not allowed to learn about it yet."
    b.self_learn()
    said = b.hear("what are dinosaurs?")
    assert said.startswith("Dinosaurs are a group of reptiles")
    assert b.last_sources == ["simple.wikipedia.org"]
    assert b.hear("when did the first dinosaurs appear?").startswith("The first dinosaurs appeared")


def test_a_child_who_keeps_asking_makes_barth_ask_the_parent(monkeypatch):
    from barth import life
    monkeypatch.setattr(life, "fetch", lambda source, topic, *_: "Volcanoes are openings in the Earth's crust.")
    b = Barth.birth("g7", seed=1)
    owner_says(b, "learn from simple.wikipedia.org about dinosaurs")
    assert b.hear("what are volcanoes?").endswith("I'm not allowed to learn about it yet.")
    b.hear("tell me about volcanoes")
    assert b.requests() == []
    third = b.hear("i want to know about volcanoes")
    assert third.endswith("so I asked your parent if I can.")
    [r] = b.requests("open")
    assert (r["topic"], r["word"], r["asks"]) == ("volcano", "volcanoes", 3)
    assert b.hear("volcanoes?").endswith("They haven't answered yet.")
    # asking is not a grant: the request changes nothing at the gate
    assert not b.authority.may_learn("simple.wikipedia.org", "volcano")["allowed"]
    # the parent answers through inbin-gate (a one-time approval signed by its code)
    _approve(b, "learn_about", "volcano")
    events = b.self_learn()
    assert any(e["step"] == "learned" and e["topic"] == "volcano" for e in events)
    assert b.requests("granted")[0]["topic"] == "volcano"
    assert b.hear("what are volcanoes?").startswith("Volcanoes are openings")


def test_a_parent_who_says_no_stops_the_asking():
    b = Barth.birth("g8", seed=1)
    owner_says(b, "learn from simple.wikipedia.org about dinosaurs")
    for m in ["what are volcanoes?", "tell me about volcanoes", "volcanoes please"]:
        b.hear(m)
    assert b.decline("volcano")["status"] == "declined"
    assert b.hear("what are volcanoes?").endswith("Your parent said not to learn about volcanoes for now.")
    assert b.requests("open") == []
    assert all(e.get("topic") != "volcano" for e in b.self_learn())   # it does not keep trying


def test_a_definition_may_start_with_an_article():
    from barth.knowledge import _fits, content_words
    q = "what are volcanoes?"
    assert _fits(q, "A volcano is a mountain that has lava coming out.", content_words(q)) == 1
