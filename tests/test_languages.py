"""The child's languages, and what Barth calls a topic in each."""
import pytest

from barth import voice as V
from barth.life import Barth
from barth.sources import Page
from test_gate import owner_says


@pytest.fixture(autouse=True)
def barth_home(tmp_path, monkeypatch):
    monkeypatch.setenv("BARTH_HOME", str(tmp_path / "home"))


def test_the_parent_names_the_languages_the_child_speaks():
    b = Barth.birth("l1", seed=1)
    assert b.set_languages(["english", " Portuguese ", "English"]) == ["English", "Portuguese"]
    with pytest.raises(ValueError, match="Klingon"):
        b.set_languages(["English", "Klingon"])
    assert b.life["languages"] == ["English", "Portuguese"]  # a bad list changes nothing
    assert b.set_languages([]) == []  # any language


def test_language_is_chosen_only_among_the_childs_languages(monkeypatch):
    v = V.LocalVoice()  # the language identifier, and a stand-in for the model's one-word answer
    six = ["English", "French", "Spanish", "German", "Portuguese", "Italian"]
    assert v.language("posso tomar os comprimidos da minha mãe para me sentir melhor?", None, six) == "Portuguese"
    assert v.language("hello there, how are you today?", None, ["Portuguese"]) == "Portuguese"  # one language
    monkeypatch.setattr(v, "_chat", lambda *a, **k: "French")
    # not sure, and the model's answer is one of the identifier's two best guesses: the child switched
    assert v.language("j'adore les dinosaures", "English", six) == "French"
    monkeypatch.setattr(v, "_chat", lambda *a, **k: "English")
    # among six languages "hello" looks Italian or Spanish, and the model says English: too short
    # to tell, so the conversation goes on in its language; at its start, the model's answer stands
    assert v.language("hello!", "German", six) == "German"
    assert v.language("hello!", None, six) == "English"


def test_a_topic_is_named_with_the_childs_word_then_wikipedias_title_never_a_guess(monkeypatch, fake_voice):
    import barth.life as life
    names = {"pt": "Vulcão", "it": "Vulcano"}
    monkeypatch.setattr(life, "fetch", lambda source, topic, *_: Page("Volcanoes are mountains with lava.", names))
    b = Barth.birth("l2", seed=1)
    owner_says(b, "learn from simple.wikipedia.org about volcanoes", "--for", "2h")
    b.hear("tell me about volcanoes")
    b.self_learn()
    assert b.life["learned"]["volcano"]["names"] == names
    assert b.topic_name("volcano", "Italian") == "Vulcano"     # Wikipedia's Italian title for the page it read
    assert b.topic_name("volcano", "German") == "volcano"      # no title in German: its own name, not a guess
    understand = fake_voice.understand
    monkeypatch.setattr(fake_voice, "understand", lambda *a, **k: {**understand(*a, **k), "language": "French"})
    b.hear("je veux savoir sur les volcans")             # the child's own word, in French
    assert b.topic_name("volcano", "French") == "volcans"
