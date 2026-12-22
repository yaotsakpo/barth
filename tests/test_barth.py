from pathlib import Path

import pytest
import torch

from barth.life import Barth, _b


@pytest.fixture(autouse=True)
def barth_home(tmp_path, monkeypatch):
    monkeypatch.setenv("BARTH_HOME", str(tmp_path))


def test_genesis_knows_nothing():
    b = Barth.birth("a", seed=1)
    # A random byte-level mind is ~8 bits/char surprised by English.
    assert b.mind.surprise(b"hello there, how are you?\n") > 7.0


def test_hearing_reduces_surprise():
    b = Barth.birth("a", seed=1)
    phrase = "hello barth"
    first = b.mind.surprise((phrase + "\n").encode())
    for _ in range(15):
        b.hear(phrase)
    assert b.mind.surprise((phrase + "\n").encode()) < first - 3.0


def test_teaching_shapes_replies():
    b = Barth.birth("a", seed=2)
    for _ in range(25):
        b.hear("hi")
        b.teach("hello")
    replies = [b.answer("hi", recall=False, temperature=0.3) for _ in range(5)]
    assert sum(r == "hello" for r in replies) >= 3, replies


def test_sleep_consolidates():
    b = Barth.birth("a", seed=3)
    b.read("the cat sat on the mat. the dog sat on the log. " * 20)
    before, after = b.sleep(steps=60)
    assert after < before


def test_individual_persists_across_restart():
    b = Barth.birth("a", seed=4)
    b.hear("remember me")
    b.save()
    b2 = Barth.load("a")
    for p, q in zip(b.mind.parameters(), b2.mind.parameters()):
        assert torch.equal(p, q)
    assert len(b2.memory) == len(b.memory) and b2.life["messages"] == 1


def test_same_birth_different_lives_diverge():
    a, c = Barth.birth("a", seed=5), Barth.birth("c", seed=5)
    assert all(torch.equal(p, q) for p, q in zip(a.mind.parameters(), c.mind.parameters()))
    for _ in range(10):
        a.hear("the sky is blue")
        c.hear("numbers one two three")
    assert a.mind.surprise(b"the sky is blue\n") < c.mind.surprise(b"the sky is blue\n")
    assert c.mind.surprise(b"numbers one two three\n") < a.mind.surprise(b"numbers one two three\n")


def test_cannot_birth_twice():
    Barth.birth("a", seed=1)
    with pytest.raises(FileExistsError):
        Barth.birth("a")


def test_fast_memory_learns_in_one_shot_without_sleep():
    b = Barth.birth("f", seed=6)
    b.hear("where is the ball?")
    b.teach("the ball is here.")
    replies = [b.answer("where is the ball?") for _ in range(10)]
    assert sum(r == "the ball is here." for r in replies) >= 8, replies
    assert all(rec for _, rec, _ in b.last_trace)


def test_fast_memory_only_recalls_what_it_lived():
    b = Barth.birth("g", seed=6)
    b.hear("hi")
    # it never heard "giraffe": recall cannot produce it from nothing
    assert all("giraffe" not in b.answer("tell me an animal") for _ in range(10))


def test_sleep_favours_lessons():
    import random
    from barth.memory import Episode
    b = Barth.birth("l", seed=1)
    for i in range(90):
        b.memory.add(Episode(f"fact {i}", "heard", 1.0))
    for i in range(10):
        b.memory.add(Episode(f"lesson {i}", "taught", 1.0, weight=2.0))
    picks = b.memory.sample(2000, random.Random(0), 1.0, lesson_focus=4.0)
    share = sum(e.kind == "taught" for e in picks) / len(picks)
    assert 0.40 < share < 0.53  # 10 lessons x 2 x 4 = 80 vs 90 facts


def test_recall_uses_bm25_and_ignores_common_pieces():
    from barth.memory import relevant_lines
    lines = [f"where is the {w}?" for w in ["zab", "kip", "lom", "ruv", "tez"] * 5]
    lines += ["the zos is under the bed.", "the cat is on the mat."]
    got = relevant_lines(lines, "where is the zos?")
    assert "the zos is under the bed." in got
    assert not any(l.startswith("where is") for l in got)


def test_prioritized_replay_correction_weights():
    import random
    from barth.memory import Episode, Memory
    m = Memory(Path("/nonexistent/none.jsonl"))
    for s in (0.1, 4.0):
        m.add(Episode("x\n", "heard", s))
    eps, w = m.sample_corrected(200, random.Random(0), priority=1.0, correction=1.0)
    hard = [wi for e, wi in zip(eps, w) if e.surprise == 4.0]
    easy = [wi for e, wi in zip(eps, w) if e.surprise == 0.1]
    assert len(hard) > len(easy)            # surprising memories come back more often...
    assert max(hard) < max(easy) == 1.0     # ...but each counts less, as in PER


def test_renewal_refreshes_neurons_with_little_change_in_behaviour():
    import copy
    import torch
    from barth.mind import Mind
    from barth.renewal import Renewal
    torch.manual_seed(0)
    m = Mind()
    opt = torch.optim.Adam(m.parameters(), lr=1e-3)
    r = Renewal(decay=0.0, maturity=0)  # decay 0: the mean is this batch's, so the check is exact-ish
    x = torch.randint(0, 256, (2, 16))
    r.watch(m)
    m(x)[0].sum().backward()
    opt.step()
    with torch.no_grad():
        before = m(x)[0]
    plain = copy.deepcopy(m)
    n = r.after_step(m, opt, rate=0.05)
    assert n > 0 and r.renewed == n
    blk = m.blocks[0]
    renewed = (blk.linear2.weight.abs().sum(0) == 0).nonzero().flatten()
    assert len(renewed) > 0  # fresh units start with zero outgoing weights
    for pb, b in zip(plain.blocks, m.blocks):  # same renewal without the bias correction
        idx = (b.linear2.weight.abs().sum(0) == 0).nonzero().flatten()
        with torch.no_grad():
            pb.linear2.weight[:, idx] = 0.0
    with torch.no_grad():
        corrected = (m(x)[0] - before).abs().mean()
        uncorrected = (plain(x)[0] - before).abs().mean()
    assert corrected < uncorrected


def test_rollback_restores_the_mind_and_is_owner_only(barth_home):
    b = Barth.birth("roll", seed=3)
    b.read("hello there. " * 40)
    b.sleep(20)
    snap = b.snapshots()[0]
    probe = _b("hello there.\n")
    s_after = b.mind.surprise(probe)
    b.rollback(snap)
    assert b.mind.surprise(probe) > s_after  # back to before that sleep
    rec = b.authority.mint("structure.rollback", snap, "barth", "barth.reflect", why="test")
    assert rec["class"] == "PROPOSING"  # Barth cannot roll itself back
