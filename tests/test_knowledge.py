"""A sentence is never handed over without the sentences that give it its meaning."""

from barth import knowledge as K

ARTICLE = """Dinosaurs are a group of reptiles. Dinosaurs evolved about 230 million years ago.
== Birds ==
From the fossil record, it is known that birds are living feathered dinosaurs. They evolved from earlier theropods. They were the only line of dinosaurs to survive to the present day.
Dinosaurs are now major attractions at museums."""


def facts():
    return K.entries(ARTICLE, "simple.wikipedia.org", "dinosaur", "simple.wikipedia.org#0")


def test_every_sentence_keeps_its_place_and_headings_are_not_sentences():
    f = facts()
    assert [(e["p"], e["i"]) for e in f] == [(0, 0), (0, 1), (1, 0), (1, 1), (1, 2), (2, 0)]
    assert not any("==" in e["text"] for e in f)


def test_they_survived_comes_with_the_sentence_that_says_who_they_are():
    f = facts()
    survive = next(n for n, e in enumerate(f) if "only line" in e["text"])
    told = [" ".join(e["text"] for e in run) for run in K.passages(f, [0, survive])]
    # the bug this guards against: "They ... survive to the present day" told right after
    # "Dinosaurs are a group of reptiles" reads as "dinosaurs are alive today"
    assert told == ["Dinosaurs are a group of reptiles.",
                    "From the fossil record, it is known that birds are living feathered dinosaurs. "
                    "They evolved from earlier theropods. They were the only line of dinosaurs to survive "
                    "to the present day."]


def test_context_never_crosses_a_paragraph_or_another_text():
    f = facts() + K.entries("They are big. Volcanoes are hot.", "simple.wikipedia.org", "dinosaur", "other#1")
    first_of_para = next(n for n, e in enumerate(f) if e["text"].startswith("From the fossil"))
    assert [e["text"] for run in K.passages(f, [first_of_para]) for e in run] == [f[first_of_para]["text"]]
    other = next(n for n, e in enumerate(f) if e["text"] == "They are big.")
    assert [e["text"] for run in K.passages(f, [other]) for e in run] == ["They are big."]


def test_a_sentence_is_searched_as_it_reads_in_its_paragraph():
    f = facts()
    survive = next(n for n, e in enumerate(f) if "only line" in e["text"])
    assert K.windows(f)[survive].startswith("From the fossil record, it is known that birds")


def test_sentences_learned_before_places_were_kept_still_stand_alone():
    old = [{"text": "Dinosaurs are reptiles.", "source": "s", "topic": "dinosaur"},
           {"text": "They survived.", "source": "s", "topic": "dinosaur"}]
    assert [[e["text"] for e in run] for run in K.passages(old, [1, 0])] == [["Dinosaurs are reptiles."], ["They survived."]]


def test_a_question_is_never_passed_on_as_a_fact():
    from barth.voice import LocalVoice
    v = LocalVoice.__new__(LocalVoice)  # no models: only statements reach the check at all
    v.load = lambda: None
    assert v.supported("Los dinosaurios hacían fuego?", ["Dinosaurs are reptiles."]) == ""
