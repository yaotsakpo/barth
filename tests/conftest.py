"""Every test talks to Barth through FakeVoice: the real voice is a language model, too big
to load in tests. FakeVoice names topics from a fixed list and answers with the first fact."""
import pytest

from barth import voice

TOPICS = {w: t for t, words in {
    "dinosaur": ["dinosaur", "dinosaurs", "dinosaures"],
    "volcano": ["volcano", "volcanoes", "volcans"],
    "space": ["space", "espace"],
    "giraffe": ["giraffe", "giraffes"],
}.items() for w in words}


@pytest.fixture(autouse=True)
def fake_voice():
    v = voice.FakeVoice(TOPICS)
    voice.use(v)
    yield v
    voice.use(None)
