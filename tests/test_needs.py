import pytest

from barth.life import Barth
from barth.needs import PRACTICE_NIGHTS, Needs, assess, shape, word_counts


@pytest.fixture(autouse=True)
def barth_home(tmp_path, monkeypatch):
    monkeypatch.setenv("BARTH_HOME", str(tmp_path))


def test_topic_blanks_rare_words():
    lines = [f"where is the {w}?" for w in "abcdefghij"] + ["where is the ball?"] * 3
    lines += [f"the {w} is here." for w in "klmnopq"]
    df = word_counts(lines)
    assert shape("where is the zos?", df, len(lines)) == "where is the *?"
    assert shape("where is the ball?", df, len(lines)) == "where is the ball?"


def test_learning_progress_statuses():
    assert assess([0, 1, 0])["status"] == "new"
    assert assess([0] * 20)["status"] == "stuck"
    assert assess([0] * 20, [3.0] * 10 + [2.0] * 10)["status"] == "learning"  # getting closer
    assert assess([0] * 20, [3.0] * 20)["status"] == "stuck"
    assert assess([0] * 10 + [1, 0] * 5)["status"] == "learning"   # 0% -> 50%
    assert assess([1] * 20)["status"] == "mastered"


def test_teach_and_praise_are_outcomes():
    b = Barth.birth("n", seed=1)
    for _ in range(3):
        b.hear("hello", reply=False)  # words become "common" once heard a few times
    for _ in range(3):
        b.hear("hello")
        b.teach("hi!")
    b.hear("hello")
    b.praise()
    t = b.needs.topics
    assert len(t) == 1
    topic = next(iter(t.values()))
    assert topic["outcomes"] == [0, 0, 0, 1]
    assert len(topic["surprise"]) == 4


TOPIC = "how many *?"


def _fail_often(b, n=20):
    """Misses with no sign of getting closer (flat surprise at the right answer)."""
    for _ in range(n):
        b.needs.record(TOPIC, hit=False, surprise=3.0)


def test_stuck_topic_is_practised_then_owner_is_asked():
    b = Barth.birth("s", seed=2)
    b.read("one two three. " * 10)  # it needs some memories to sleep on
    _fail_often(b)
    stuck = b.needs.stuck()
    assert stuck, b.needs.report()
    b.sleep(5)
    assert b.practising() == stuck  # Barth may decide this itself (CORROBORATING)
    assert any("practise" in e for e in b.last_need_events)
    for _ in range(PRACTICE_NIGHTS):
        _fail_often(b, 2)
        b.sleep(5)
    asks = [r for r in b.authority.pending() if r["predicate"] == "abilities.request"]
    assert len(asks) == 1  # asking for help is never Barth's to grant itself
    assert asks[0]["object"]["topic"] == stuck[0]


def test_practice_stops_when_it_works():
    b = Barth.birth("w", seed=3)
    b.read("one two three. " * 10)
    _fail_often(b)
    b.sleep(5)
    topic = b.practising()[0]
    for _ in range(10):
        b.needs.record(topic, hit=True, surprise=0.5)
    b.sleep(5)
    assert topic not in b.practising()
    assert any("stopped practising" in e for e in b.last_need_events)


def test_owner_can_stop_practice():
    b = Barth.birth("o", seed=4)
    b.read("one two three. " * 10)
    _fail_often(b)
    b.sleep(5)
    b.authority.mint("learning.practice", [], "owner", "owner.cli", why="no")
    assert b.practising() == []


def test_one_form_for_singular_and_plural():
    from barth.interests import _base
    assert [_base(w) for w in ["dinosaurs", "volcanoes", "stories", "horses", "glass", "virus"]] == \
        ["dinosaur", "volcano", "story", "horse", "glass", "virus"]
