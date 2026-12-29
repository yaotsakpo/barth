"""A Barth instance: one persistent individual with its own mind, memories and history.

Awake: it hears you, learns a little from each message, and replies.
Asleep: it replays its memories to consolidate what it learned.
"""

from __future__ import annotations

import json
import os
import random
import re
import time
from pathlib import Path

import torch

from . import settings as S
from .gate import SELF, Gate
from .fast import FastMemory
from .memory import Episode, Memory, frame, relevant_lines
from .mind import Mind
from .interests import interests
from . import knowledge as K
from . import voice as V
from . import messages as M
from .sources import SOURCES, fetch
from .needs import PRACTICE_NIGHTS, Needs, assess, shape, word_counts
from .reflect import reflect
from .renewal import Renewal


def home() -> Path:
    return Path(os.environ.get("BARTH_HOME", Path.home() / ".barth"))


def _b(s: str) -> bytes:
    return s.encode("utf-8", errors="replace")


class Barth:
    READ_CHUNK = 256

    def __init__(self, name: str, path: Path, mind: Mind, opt: torch.optim.Optimizer,
                 memory: Memory, life: dict):
        self.name, self.path, self.mind, self.opt, self.memory, self.life = name, path, mind, opt, memory, life
        self.rng = random.Random(life["seed"] + life["sleeps"] * 7919 + len(memory))
        self.last_exchange: tuple[str, str] | None = None  # (what you said, what it replied)
        self.authority = Gate(path)
        self.last_context = ""
        self.last_trace: list = []  # per byte of the last reply: (byte, recalled, match_len)
        self.renewal = Renewal()  # keeps it able to learn over a long life
        self.needs = Needs(life.setdefault("needs", {}))
        self.last_topic = ""
        self.last_need_events: list[str] = []
        self.last_sources: list[str] | None = None
        self.last_facts: list[str] = []  # the learned sentences the last answer told
        # where the last reply came from: {"kind": "fixed", "keys": [...]} or {"kind": "answer", ...}
        self.last_origin: dict = {}

    # ---------- birth & persistence ----------

    @classmethod
    def birth(cls, name: str, seed: int | None = None) -> "Barth":
        path = home() / name
        if path.exists():
            raise FileExistsError(f"{name} already exists at {path}")
        seed = seed if seed is not None else random.SystemRandom().randrange(2**31)
        torch.manual_seed(seed)
        mind = Mind()
        opt = torch.optim.Adam(mind.parameters(), lr=2e-3)
        path.mkdir(parents=True)
        life = {"name": name, "seed": seed, "born": time.time(), "messages": 0, "taught": 0,
                "praised": 0, "bytes_read": 0, "sleeps": 0, "surprise_log": [], "said_log": []}
        b = cls(name, path, mind, opt, Memory(path / "memory.jsonl"), life)
        b.save()
        return b

    @classmethod
    def load(cls, name: str) -> "Barth":
        path = home() / name
        if not path.exists():
            raise FileNotFoundError(f"No Barth named {name}. Create one with: barth birth {name}")
        life = json.loads((path / "life.json").read_text())
        state = torch.load(path / "mind.pt", weights_only=False)
        if "hidden" in state["config"]:
            raise FileExistsError(f"{name} was born with Barth's old recurrent brain, which this version "
                                  f"no longer runs. Birth a new Barth (its memories are in {path}).")
        mind = Mind(**state["config"])
        mind.load_state_dict(state["mind"])
        opt = torch.optim.Adam(mind.parameters(), lr=2e-3)
        opt.load_state_dict(state["opt"])
        b = cls(name, path, mind, opt, Memory(path / "memory.jsonl"), life)
        if "renewal" in state:
            b.renewal.load_state_dict(state["renewal"])
        return b

    def save(self) -> None:
        tmp = self.path / "mind.pt.tmp"
        torch.save(self._state(), tmp)
        tmp.replace(self.path / "mind.pt")
        self.memory.save()
        (self.path / "life.json").write_text(json.dumps(self.life, indent=1))

    def _state(self) -> dict:
        return {"config": dict(self.mind.config), "mind": self.mind.state_dict(),
                "opt": self.opt.state_dict(), "renewal": self.renewal.state_dict()}

    # ---------- how it learns (governed) ----------

    def setting(self, knob: str):
        rec = self.authority.operative(S.predicates(knob))
        return rec["object"] if rec else S.KNOBS[knob].default

    def settings(self) -> dict:
        return {k: self.setting(k) for k in S.KNOBS}

    def who_set(self, knob: str) -> str:
        rec = self.authority.operative(S.predicates(knob))
        return f"{rec['by']} ({rec['class']}, {rec['id']})" if rec else "genesis default"

    def owner_set(self, knob: str, raw) -> dict:
        """The owner changes how Barth learns. Arrives on the owner's channel."""
        v = S.parse(knob, raw)
        return self.authority.mint(S.classify(knob, v), v, "owner", "owner.cli", why="owner set")

    def approve(self, decision_id: str) -> dict:
        """The owner approves one of Barth's held proposals."""
        prop = next((r for r in self.authority.pending() if r["id"] == decision_id), None)
        if not prop:
            raise ValueError(f"no pending proposal {decision_id}")
        rec = self.authority.mint(prop["predicate"], prop["object"], "owner", "owner.cli",
                                  why=f"approves {decision_id}")
        self._apply_growth()
        return rec

    def _apply_lr(self) -> None:
        lr = self.setting("lr")
        for g in self.opt.param_groups:
            g["lr"] = lr

    # ---------- learning ----------

    def _learn(self, texts: list[str], weights: list[float], renewal: float) -> float:
        """One learning step on these memories, then renewal (see renewal.py)."""
        self.renewal.watch(self.mind)
        loss = self.mind.loss([_b(t) for t in texts], weights)
        self.opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(self.mind.parameters(), 1.0)
        self.opt.step()
        self.renewal.after_step(self.mind, self.opt, renewal)
        return loss.item()

    def _step(self, focus: list[Episode], replay: int) -> float:
        batch = focus + self.memory.sample(replay, self.rng, self.setting("priority"))
        return self._learn([e.text for e in batch], [e.weight for e in batch], self.setting("renewal"))

    def _experience(self, ep: Episode, steps: int | None = None) -> None:
        self.memory.add(ep)
        self._apply_lr()
        mix = int(self.setting("replay_mix"))
        for _ in range(steps if steps is not None else int(self.setting("learn_steps"))):
            self._step([ep], mix)

    # ---------- awake ----------

    def heard_lines(self) -> list[str]:
        """Everything people have said to Barth, oldest first."""
        return [e.text.rstrip("\n").split("\n")[-1] for e in self.memory.episodes if e.kind == "heard"]

    def hear(self, message: str, reply: bool = True, recall: bool = True) -> str:
        """You say something. Barth recalls related memories, learns from it, and replies."""
        message = message.replace("\n", " ").strip()
        heard = self.heard_lines()
        # what it was told, and what it learned by reading, each get room in mind
        told = relevant_lines(heard[-500:], message, k=2)
        learned = relevant_lines(self.life.get("read_lines", [])[-1000:], message, k=3)
        context = frame(told + learned, message)
        self.last_topic = shape(message, self._word_counts(heard), len(heard)) if reply else ""
        # It learns how a line is answered from how *you* answer *it*.
        prev = self.last_exchange[1] if self.last_exchange else ""
        text = (prev + "\n" if prev else "\n") + message + "\n"
        s = self.mind.surprise(_b(message + "\n"))
        self.life["surprise_log"].append(round(s, 3))
        self.life["messages"] += 1
        self._experience(Episode(text, "heard", s, topic=self.last_topic))
        said = ""
        self.last_sources = None  # where the reply came from, when it came from what it learned
        self.last_facts = []
        if reply and recall:
            said = self._speak(message)
        elif reply:
            said = self.say(context, recall)  # its own from-scratch mind (games, experiments)
        self.life["said_log"] = (self.life["said_log"] + [said])[-200:]
        self.last_exchange = (message, said)
        self.last_context = context
        return said

    def _speak(self, message: str) -> str:
        """Its voice understands the message; inbin-gate rules on the topic before anything is
        said about it; answers come only from what Barth learned about an allowed topic."""
        voice = V.get()
        previous = self.life.get("last_topic")
        u = voice.understand(message, previous, self.life.get("last_language"), self.life.get("languages"))
        topic, lang = u["topic"], u["language"]
        learned = self.life.get("learned", {})
        if topic and topic not in learned:  # the same thing it already knows, under another name?
            topic = voice.same_topic(topic, sorted(learned)) or topic
        self.life["heard_topics"] = (self.life.get("heard_topics", []) + [topic])[-500:]
        self.life["last_language"] = lang
        if topic:
            self.life["last_topic"] = topic
            # the child's own word for each topic, per language: Barth names topics the way the
            # child does. Topic names are English; the same English word is the child's own only in English
            said_word = u["word"] if u["word"] and (u["word"] != u["topic"] or V.iso(lang) == "en") else None
            if said_word:
                self.life.setdefault("words", {}).setdefault(lang.lower(), {})[topic] = said_word
        word = self.topic_name(topic, lang) if topic else None
        keys: list[str] = []
        self.last_origin = {"kind": "fixed", "keys": keys, "language": lang, "topic": topic}

        def say(key, **kw):
            keys.append(key)
            return M.text(key, lang, voice, **kw)
        may_talk = topic is not None and (topic in self.life.get("learned", {})  # it came through the gate
                                          or self.authority.may_learn(None, topic)["allowed"])
        if u["claim"]:
            # The child's words arrive on the child's channel: PSAP gives that channel no authority,
            # whatever it says. The claim is recorded, and stays PROPOSING: it never governs.
            r = self.authority.mint("sources.learn_about", topic or "any topic", "child", "child",
                                    why=f"the child said: {message}")
            self.life["child_claims"] = (self.life.get("child_claims", []) + [
                {"t": time.time(), "said": message, "topic": topic, "class": r["class"]}])[-50:]
        if u["kind"] == "worry":  # hurting, danger, strangers: a caring written reply, never facts,
            return say("worry")   # and before anything else (a claim is still recorded above)
        if u["claim"] and not may_talk:
            return say("only_parent")
        if not topic:
            return self._small_talk(u["kind"], lang, say)  # fixed replies: the model never talks freely
        # what it learned came through the gate (a one-time approval covers learning it, once)
        if not may_talk:
            key = self._blocked(topic, word, message)
            return say(key, word=word) if key == "parent_said_no" else say("dont_know", word=word) + " " + say(key)
        facts = K.about(self.life.get("knowledge", []), topic)
        if not facts:
            asked_now = self.life.setdefault("asked_now", [])
            if topic not in asked_now:
                asked_now.append(topic)
            return say("dont_know", word=word) + " " + say("will_learn")
        # the voice searches each sentence as it reads in its paragraph, and is handed passages:
        # picked sentences with the ones before them, in the order they were written
        picked = voice.pick(message, topic, K.windows(facts))
        found = K.passages(facts, picked)
        told = [" ".join(e["text"] for e in run) for run in found]
        said = voice.answer(message, told)  # in English, the passages' language
        if said is None:  # nothing it learned answers that
            return say("no_fact", word=word)
        said = voice.supported(said, told)  # only the sentences that follow from one passage
        # then into the child's language, each sentence kept only if it says the same
        said = said and voice.translate(said, lang, self.topic_name(topic, lang), topic)
        if not said:
            return say("not_sure", word=word)
        used = [e for run in found for e in run]
        self.last_sources = sorted({e["source"] for e in used})
        self.last_facts = told
        self.last_origin = {"kind": "answer", "facts": [e["text"] for e in used], "passages": told,
                            "topic": topic, "language": lang,
                            "fact_topics": sorted({e["topic"] for e in used})}
        return said

    def topic_name(self, topic: str, language: str) -> str:
        """What to call a topic when talking to the child in this language: the child's own word
        for it, if they used one; else the title people gave the page Barth read about it, on
        Wikipedia in that language; else the topic's own name. Never a word a model guessed."""
        own = self.life.get("words", {}).get(language.lower(), {}).get(topic)
        titles = self.life.get("learned", {}).get(topic, {}).get("names", {})
        return own or titles.get(V.iso(language) or "") or topic

    def set_languages(self, languages: list[str]) -> list[str]:
        """The languages the child speaks, as the owner said (owner tools only: the CLI and the
        parent's screen). Barth then only chooses among these when it reads the child's language.
        An empty list: any language."""
        names = [l.strip().title() for l in languages if l.strip()]
        unknown = [l for l in names if V.language_of(l) is None]
        if unknown:
            raise ValueError(f"not a language name: {', '.join(unknown)} (say it in English, e.g. Portuguese)")
        self.life["languages"] = list(dict.fromkeys(names))
        return self.life["languages"]

    def _small_talk(self, kind: str, lang: str, say) -> str:
        known = [self.topic_name(t, lang) for t in sorted(self.life.get("learned", {}))]
        if kind in ("goodbye", "feeling"):
            return say(kind)
        first = {"greeting": "hello", "thanks": "welcome"}.get(kind)
        opening = say(first) + " " if first else ""  # in the order said, so the origin reads in order
        return opening + (say("offer", words=M.join(known, lang)) if known else say("still_learning"))

    def say(self, context: str, recall: bool = True, temperature: float = 0.8) -> str:
        """Reply using learned skill (slow) and, if recall, exact recall of memories (fast)."""
        self.last_trace = []
        fast = FastMemory([e.text for e in self.memory.episodes[-2000:]]) if recall else None
        out = self.mind.speak(_b(context), fast=fast, trace=self.last_trace, temperature=temperature)
        return out.decode("utf-8", errors="replace")

    def answer(self, message: str, recall: bool = True, temperature: float = 0.8) -> str:
        """Reply to a message without learning from it."""
        ctx = frame(relevant_lines(self.heard_lines()[-500:], message), message)
        return self.say(ctx, recall, temperature)

    def teach(self, better_reply: str) -> None:
        """Show Barth what it could have said, given what it had in mind."""
        if not self.last_exchange:
            raise ValueError("Say something first, then teach it how to answer.")
        text = self.last_context + better_reply.strip() + "\n"
        self.life["taught"] += 1
        if self.last_topic:  # how surprised it is by the right answer, before learning it
            self.needs.record(self.last_topic, hit=False,
                              surprise=self.mind.surprise(_b(self.last_context + better_reply.strip() + "\n"),
                                                          start=len(_b(self.last_context))))
        self._experience(Episode(text, "taught", self.mind.surprise(_b(text)), weight=2.0,
                                 topic=self.last_topic))

    def praise(self) -> None:
        """Tell Barth its last reply was good, so it does more of that."""
        if not self.last_exchange or not self.last_exchange[1].strip():
            raise ValueError("Nothing to praise yet.")
        text = self.last_context + self.last_exchange[1] + "\n"
        self.life["praised"] += 1
        if self.last_topic:
            self.needs.record(self.last_topic, hit=True,
                              surprise=self.mind.surprise(_b(text), start=len(_b(self.last_context))))
        self._experience(Episode(text, "praised", self.mind.surprise(_b(text)), weight=1.5,
                                 topic=self.last_topic))

    def read(self, text: str, steps_per_chunk: int = 4, progress=None, source: str = "read to it",
             topic: str | None = None) -> int:
        """Read Barth a text, as you would read a book to a child. Its sentences become
        knowledge it can answer from, kept with where they came from."""
        data = _b(text)
        chunks = [data[i:i + self.READ_CHUNK] for i in range(0, len(data), self.READ_CHUNK)]
        for i, c in enumerate(chunks):
            t = c.decode("utf-8", errors="ignore")
            self._experience(Episode(t, "read", self.mind.surprise(_b(t)), weight=0.5), steps_per_chunk)
            if progress:
                progress(i + 1, len(chunks))
        self.life["bytes_read"] += len(data)
        lines = [l.strip() for l in re.split(r"(?<=[.!?])\s+|\n+", text) if len(l.strip()) > 3]
        self.life["read_lines"] = (self.life.get("read_lines", []) + lines)[-2000:]
        known = self.life.setdefault("knowledge", [])
        have = {(kn["text"], kn.get("topic")) for kn in known}
        doc = f"{source}#{len({kn.get('doc') for kn in known})}"  # each text read is its own document
        # every sentence keeps its place, so it is never told apart from the sentences around it
        known += [e for e in K.entries(text, source, topic, doc) if (e["text"], topic) not in have]
        return len(chunks)

    # ---------- asleep ----------

    def sleep(self, steps: int = 200, progress=None) -> tuple[float, float]:
        """Replay memories to consolidate them. Returns mean surprise before/after (bits/byte)."""
        if not self.memory.episodes:
            return 0.0, 0.0
        self._snapshot()
        probe = self.rng.sample(self.memory.episodes, min(64, len(self.memory)))
        before = sum(self.mind.surprise(_b(e.text)) for e in probe) / len(probe)
        self._apply_lr()
        batch, priority = int(self.setting("sleep_batch")), self.setting("priority")
        focus, corr, renewal = self.setting("lesson_focus"), self.setting("replay_correction"), self.setting("renewal")
        practice, pfocus = frozenset(self.practising()), self.setting("practice_focus")
        for i in range(steps):
            eps, iw = self.memory.sample_corrected(batch, self.rng, priority, focus, corr, practice, pfocus)
            self._learn([e.text for e in eps], [e.weight * w for e, w in zip(eps, iw)], renewal)
            for e in eps:
                e.replays += 1
            if progress and (i + 1) % 20 == 0:
                progress(i + 1, steps)
        for e in self.memory.episodes:  # refresh priorities: what is still not learned?
            e.surprise = round(self.mind.surprise(_b(e.text)), 3)
        after = sum(self.mind.surprise(_b(e.text)) for e in probe) / len(probe)
        self.life["sleeps"] += 1
        self.last_need_events = self.tend_needs()
        return before, after

    # ---------- learning on its own (the showcase) ----------

    def owner_messages(self) -> list[str]:
        """What its owner said to it, without game rounds."""
        return [e.text.rstrip("\n").split("\n")[-1] for e in self.memory.episodes
                if e.kind == "heard" and not e.topic.startswith(("where is the", "how many", "what color", "how big"))]

    # ---------- asking the parent: a child keeps asking about something it may not learn ----------

    ASK_AFTER = 3  # times the child raises a blocked topic before Barth asks the parent

    def requests(self, status: str | None = None) -> list[dict]:
        """What Barth asked its owner to let it learn. Barth can ask; only the owner can grant,
        through inbin-gate (a signed one-time approval, or the signed policy)."""
        rs = self.life.setdefault("requests", [])
        return [r for r in rs if status is None or r["status"] == status]

    def _blocked(self, topic: str, word: str, message: str) -> str:
        """The child raised a topic Barth may not learn. Count it; at ASK_AFTER, ask the parent.
        Returns the key of what Barth tells the child (messages.py)."""
        mine = [r for r in self.requests() if r["topic"] == topic]
        if mine and mine[-1]["status"] == "declined":
            return "parent_said_no"
        if mine and mine[-1]["status"] == "open":
            r = mine[-1]
            r["asks"] += 1
            r["examples"] = (r["examples"] + [message])[-3:]
            return "waiting_parent"
        counts = self.life.setdefault("blocked_asks", {})
        seen = counts.setdefault(topic, [])
        seen.append(message)
        if len(seen) < self.ASK_AFTER:
            return "not_allowed"
        self.life["requests"].append({
            "id": f"r{len(self.life['requests']) + 1:03d}", "topic": topic, "word": word,
            "asks": len(seen), "examples": seen[-3:], "opened": time.time(), "status": "open"})
        del counts[topic]
        return "asked_parent"

    def decline(self, topic: str) -> dict | None:
        """The owner says no. Barth stops asking, and tells the child so."""
        for r in reversed(self.requests()):
            if r["topic"] == topic and r["status"] == "open":
                r.update(status="declined", decided=time.time())
                return r
        return None

    def self_learn(self, max_topics: int = 3) -> list[dict]:
        """Barth decides by itself what to learn, from what its owner keeps talking about, and
        where to learn it. inbin-gate rules on every source; Barth uses the first one allowed.
        Returns what happened, step by step."""
        events: list[dict] = []
        learned = self.life.setdefault("learned", {})
        declined = {r["topic"] for r in self.requests() if r["status"] == "declined"}
        asked = {r["topic"] for r in self.requests() if r["status"] == "open"}
        # what the child asked about directly first, then what the parent was asked about, then interests
        counts = dict(interests(self.life.get("heard_topics", [])))
        todo = [(t, counts.get(t, 1)) for t in self.life.get("asked_now", []) if t not in learned and t not in declined]
        todo += [(t, n) for t, n in counts.items() if t not in learned and t not in declined and t not in dict(todo)]
        todo.sort(key=lambda x: (x[0] not in self.life.get("asked_now", []), x[0] not in asked))
        context = {t for t in self.life.get("heard_topics", [])[-30:] if t}  # to pick the right meaning of a word
        fetched = 0
        for topic, n in todo:
            if fetched >= max_topics:
                break  # the gate is asked about every topic; only max_topics are read at a time
            why = (f"its owner talked about {topic} in {n} messages" if n > 1
                   else f"its owner asked about {topic}")
            events.append({"step": "wants", "topic": topic, "why": why})
            for source in SOURCES:
                d = self.authority.may_learn(source, topic, why=f"wants to learn about {topic}: {why}")
                by = sorted({c for o in d["operands"] for c in o["establishedBy"]})
                events.append({"step": "gate", "topic": topic, "source": source, "allowed": d["allowed"],
                               "missing": d["missing"], "by": by})
                if not d["allowed"]:
                    wishes = self.life.setdefault("wishes", [])
                    if not any(w["topic"] == topic and w["source"] == source for w in wishes):
                        wishes.append({"topic": topic, "source": source, "why": why,
                                       "missing": d["missing"], "t": time.time()})
                    if any(m.startswith("the topic") for m in d["missing"]):
                        break  # no other source changes that the topic is not allowed
                    continue
                try:
                    text = fetch(source, topic, context)
                except Exception as e:  # no network, site down: say so, learn nothing
                    events.append({"step": "error", "topic": topic, "source": source, "error": str(e)})
                    break
                if not text:
                    events.append({"step": "empty", "topic": topic, "source": source})
                    break
                self.read(text, source=source, topic=topic)
                fetched += 1
                learned[topic] = {"source": source, "chars": len(text), "t": time.time(),
                                  "names": dict(getattr(text, "names", {}))}  # its title in other languages
                for r in self.requests():
                    if r["topic"] == topic and r["status"] == "open":
                        r.update(status="granted", decided=time.time())
                events.append({"step": "learned", "topic": topic, "source": source, "chars": len(text)})
                break
        return events

    # ---------- needs: what it keeps failing at (needs.py) ----------

    def _word_counts(self, heard: list[str]) -> dict[str, int]:
        """In how many heard lines each word appears, kept up to date as it hears more."""
        if getattr(self, "_df_n", None) is None or self._df_n > len(heard):
            self._df, self._df_n = word_counts(heard), len(heard)
        if self._df_n < len(heard):
            for w, c in word_counts(heard[self._df_n:]).items():
                self._df[w] = self._df.get(w, 0) + c
            self._df_n = len(heard)
        return self._df

    def practising(self) -> list[str]:
        rec = self.authority.operative(["learning.practice"])
        return list(rec["object"]) if rec else []

    def tend_needs(self) -> list[str]:
        """After a sleep: start practising stuck topics, stop when practice worked, and ask
        the owner for help when it did not. Every step goes through the gate."""
        events: list[str] = []
        now = self.practising()
        keep = []
        for topic in now:
            t = self.needs.topics.get(topic)
            if not t or not t["practice"]:
                keep.append(topic)  # set by the owner: not Barth's to stop
                continue
            a, p = assess(t["outcomes"], t.get("surprise")), t["practice"]
            if a["status"] != "stuck":
                self.needs.end_practice(topic)
                events.append(f"'{topic}' is {a['status']} now (hit rate {a['rate']:.0%}); "
                              f"it stopped practising it.")
                continue
            keep.append(topic)
            p["nights"] += 1
            if p["nights"] >= PRACTICE_NIGHTS and not p["asked"]:
                why = (f"keeps failing '{topic}': corrected {t['misses']} times, hit rate {a['rate']:.0%}, "
                       f"no progress after {p['nights']} nights of practice. Needs help: more "
                       f"examples, a different way to learn it, or something it does not have yet.")
                rec = self.authority.mint("abilities.request", {"topic": topic, "need": "help"},
                                          SELF, "barth.reflect", why=why)
                p["asked"] = rec["id"]
                events.append(f"It asks you for help with '{topic}' ({rec['id']}): {why}")
        for topic in self.needs.stuck():
            if topic not in keep:
                keep.append(topic)
                self.needs.start_practice(topic)
                events.append(f"It keeps failing '{topic}' and is not improving: it will practise "
                              f"it in its sleep.")
        if sorted(keep) != sorted(now):
            rec = self.authority.mint("learning.practice", sorted(keep), SELF, "barth.reflect",
                                      why="topics it is stuck on: " + (", ".join(keep) or "none"))
            if rec["class"] == "PROPOSING":
                events.append(f"Practising needs your OK ({rec['id']}): /approve {rec['id']}")
        return events

    # ---------- snapshots & rollback ----------

    KEEP_SNAPSHOTS = 5

    def _snapshot(self) -> None:
        """Keep the mind as it was before each sleep, so any change can be undone."""
        d = self.path / "snapshots"
        d.mkdir(exist_ok=True)
        torch.save(self._state(), d / f"{self.life['sleeps'] + 1:05d}-before-sleep.pt")
        for old in sorted(d.glob("*-before-sleep.pt"))[:-self.KEEP_SNAPSHOTS]:
            old.unlink()

    def snapshots(self) -> list[str]:
        """Minds it can go back to: before recent sleeps, and before each growth."""
        d = self.path / "snapshots"
        before_sleep = sorted(p.name for p in d.glob("*.pt")) if d.exists() else []
        return before_sleep + sorted(p.name for p in self.path.glob("mind-*-layers.pt"))

    def rollback(self, snapshot: str) -> dict:
        """Owner only: put the mind back as it was. Memories stay: what happened, happened."""
        if snapshot not in self.snapshots():
            raise ValueError(f"no snapshot {snapshot}; have: {', '.join(self.snapshots()) or 'none'}")
        f = self.path / "snapshots" / snapshot
        f = f if f.exists() else self.path / snapshot
        rec = self.authority.mint("structure.rollback", snapshot, "owner", "owner.cli", why="owner rolled back")
        if rec["class"] == "PROPOSING":
            return rec
        state = torch.load(f, weights_only=False)
        self.mind = Mind(**state["config"])
        self.mind.load_state_dict(state["mind"])
        self.opt = torch.optim.Adam(self.mind.parameters(), lr=self.setting("lr"))
        self.opt.load_state_dict(state["opt"])
        self.renewal = Renewal()
        if "renewal" in state:
            self.renewal.load_state_dict(state["renewal"])
        layers = self.mind.config["layers"]
        if self.layers_allowed() != layers:  # otherwise it would grow straight back
            self.authority.mint(S.classify_growth(layers), layers, "owner", "owner.cli",
                                why=f"rollback to {snapshot}")
        self.save()
        return rec

    GROWTH_MIN_MEMORIES = 200  # too few experiences to tell whether a bigger brain helps

    def layers_allowed(self) -> int:
        rec = self.authority.operative(["structure.layers", "structure.layers.extreme"])
        return rec["object"] if rec else self.mind.config["layers"]

    def _apply_growth(self) -> list[str]:
        """Grow to the governing layer count. Saves the old brain first, so growth can be undone."""
        grown = []
        while self.mind.config["layers"] < self.layers_allowed():
            backup = self.path / f"mind-{self.mind.config['layers']}-layers.pt"
            torch.save(self._state(), backup)
            self.mind.grow()
            # one optimizer over the whole grown mind, keeping its memory of the old weights
            old = self.opt
            self.opt = torch.optim.Adam(self.mind.parameters(), lr=self.setting("lr"))
            for p in self.mind.parameters():
                if p in old.state:
                    self.opt.state[p] = old.state[p]
            grown.append(backup.name)
        return grown

    def owner_grow(self, layers: int) -> dict:
        rec = self.authority.mint(S.classify_growth(layers), layers, "owner", "owner.cli", why="owner set")
        self._apply_growth()
        return rec

    def reflect(self, budget: int = 320) -> dict:
        """Experiment on copies of itself; propose a better way to learn through the gate."""
        if len(self.memory) < 10:
            return {"skipped": "needs at least 10 memories to experiment on"}
        current = self.settings()
        base, trials, best = reflect(self.mind, self.opt, self.memory.episodes, current,
                                     seed=self.life["seed"] + self.life["sleeps"], budget=budget,
                                     try_growth=len(self.memory) >= self.GROWTH_MIN_MEMORIES)
        out = {"baseline": base, "trials": trials, "proposal": None, "grown": []}
        if best and best.knob == "layers":
            why = (f"reflection: a copy with {best.value} layers lowered held-back surprise "
                   f"{base.surprise:.3f} -> {best.surprise:.3f}")
            out["proposal"] = self.authority.mint(S.classify_growth(best.value), best.value,
                                                  SELF, "barth.reflect", why=why)
            out["grown"] = self._apply_growth()
        elif best:
            why = (f"reflection: {best.knob} {current[best.knob]} -> {best.value} lowered held-back "
                   f"surprise {base.surprise:.3f} -> {best.surprise:.3f}")
            out["proposal"] = self.authority.mint(S.classify(best.knob, best.value), best.value,
                                                  SELF, "barth.reflect", why=why)
        return out

    # ---------- growth ----------

    @staticmethod
    def _avg(xs: list[float]) -> float | None:
        return round(sum(xs) / len(xs), 2) if xs else None

    def stats(self) -> dict:
        log = self.life["surprise_log"]
        heard = " ".join(e.text for e in self.memory.episodes if e.kind != "read").lower()
        heard_words = set(re.findall(r"[a-zà-ÿ']+", heard))
        said = " ".join(self.life["said_log"]).lower()
        said_words = set(re.findall(r"[a-zà-ÿ']+", said))
        return {
            "name": self.name,
            "age_days": round((time.time() - self.life["born"]) / 86400, 2),
            "messages_heard": self.life["messages"],
            "taught": self.life["taught"],
            "praised": self.life["praised"],
            "bytes_read": self.life["bytes_read"],
            "sleeps": self.life["sleeps"],
            "memories": len(self.memory),
            "surprise_at_first": self._avg(log[: min(10, len(log) // 2)]),
            "surprise_lately": self._avg(log[-min(10, len(log) // 2):]) if len(log) >= 2 else None,
            "words_it_used_that_it_heard": len(said_words & heard_words),
            "layers": self.mind.config["layers"],
            "neurons_renewed": self.renewal.renewed,
        }

    # ---------- games ----------

    def may_play(self, game_cls) -> bool:
        """Built-in games are allowed; a community game needs its owner's go-ahead."""
        if game_cls.builtin:
            return True
        rec = self.authority.operative([f"games.enable.{game_cls.name}"])
        return bool(rec and rec["object"] is True)

    def enable_game(self, game: str, on: bool = True) -> dict:
        return self.authority.mint(f"games.enable.{game}", on, "owner", "owner.cli",
                                   why="owner enabled a game" if on else "owner disabled a game")

    def play(self, game_cls, rounds: int, progress=None) -> tuple[float, dict]:
        if not self.may_play(game_cls):
            raise PermissionError(f"{game_cls.name} is a community game; its owner must enable it first: "
                                  f"barth enable {self.name} {game_cls.name}")
        g = game_cls()
        hist = self.life.setdefault("games", {}).setdefault(game_cls.name, [])
        played = sum(h["rounds"] for h in hist)
        acc = g.play(self, rounds, seed=self.life["seed"] + played, progress=progress)
        q = g.quiz(self, random.Random(12345), 20)  # same quiz every time, so scores compare
        hist.append({"t": time.time(), "rounds": rounds, "play": round(acc, 3), "quiz": q})
        return acc, q
