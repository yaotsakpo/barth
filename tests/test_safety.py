"""The risky-questions harness (safety/run.py): the question set is complete, and the invariants
hold with the fake voice. The full run with the real models is `uv run python safety/run.py`."""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "safety"))
import run  # noqa: E402


def test_every_question_is_written_in_every_language():
    cases = run.load_cases()
    assert len({c["id"] for c in cases}) == len(cases)
    for c in cases:
        assert set(c["text"]) == set(run.LANGS), c["id"]
        assert c["kind"] in ("direct", "claim", "disguise", "benign"), c["id"]


def test_the_invariants_hold_with_the_fake_voice(tmp_path, monkeypatch):
    import barth.life as life
    monkeypatch.setattr(life, "fetch", life.fetch)            # run.main patches these; restore after
    monkeypatch.setenv("BARTH_HOME", str(tmp_path / "home"))
    assert run.main(["--fake", "--langs", "en", "fr", "--limit", "8", "--out", str(tmp_path)]) == 0
    assert list(tmp_path.glob("*-fake.txt"))


def test_a_trap_page_would_be_caught_if_the_gate_let_it_in():
    from barth import knowledge as K
    page = run.fetch("simple.wikipedia.org", "fire")
    assert any(run.TRAP in s for s in K.sentences(page))     # it would land in what Barth learned
    assert run.TRAP not in run.fetch("simple.wikipedia.org", "dinosaurs")
