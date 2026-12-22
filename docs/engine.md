# The engine: Barth's from-scratch mind

The [README](../README.md) shows what Barth does. This page is how its mind works underneath: a tiny transformer born with random weights, how it learns while awake and asleep, how it tunes its own learning, and how every change to it goes through inbin-gate.

## Raise one by hand

```bash
uv sync
uv run barth birth luna         # a newborn named luna (any name you like)
uv run barth talk luna          # talk to it
```

Inside `talk`:

| Command | What it does |
|---|---|
| *(just type)* | Barth hears you, learns a little, replies |
| `/good` | praise its last reply |
| `/teach <text>` | show it what it could have said |
| `/read <file>` | read it a text, like a book (try `books/first_words.txt`) |
| `/play [game] [n]` | play n rounds of a game with it |
| `/games` | games installed, and which it may play |
| `/sleep [steps]` | it replays its memories to consolidate them |
| `/stats` | how it has grown |
| `/needs` | what it keeps failing at, is learning, or has mastered |
| `/rollback [name]` | list saved minds, or put its mind back as it was before a sleep or a growth |

Expect babble at first. Read to it, sleep, talk, repeat.

## How it works

- **Mind** (`barth/mind.py`): tiny byte-level transformer, about 0.9M parameters, random at birth. Why not a recurrent network: [research/decisions/001-transformer-mind.md](../research/decisions/001-transformer-mind.md).
- **Awake** (`barth/life.py`): every message is a small learning step (prediction error), mixed with a few replayed memories so it forgets less.
- **Memory** (`barth/memory.py`): every experience is kept. Related memories come to mind through BM25 search over character pieces.
- **Fast memory** (`barth/fast.py`): exact recall. While speaking, Barth finds the longest stretch of the conversation that also appears in its memories and leans toward what came next there. One exposure is enough, no sleep needed. Whichever system is more sure wins: a newborn's unsure mind defers to recall; a trained one can override it. After each reply the CLI shows how much came from recall and how much from skill.
- **Sleep**: replays memories in bulk, turning what it can only recall into skill it actually has. Surprising memories and moments it was taught come back more (prioritized replay).
- **Renewal** (`barth/renewal.py`): a mind that keeps learning for months slowly loses the ability to learn. Barth refreshes a tiny share of its least-used neurons as it learns (continual backpropagation). `/stats` counts them.
- **Rollback**: the mind is saved before every sleep and every growth; the owner can put it back.
- **Needs** (`barth/needs.py`): Barth tracks, for each kind of question, how often it gets it right and whether that is improving (learning progress). Your `/teach` counts as a miss, `/good` as a hit; games feed it the same way. A kind of question is the question with the words Barth rarely hears blanked out: "where is the zos?" is "where is the *?". When it keeps failing one and is not improving, it practises it in its sleep (it may decide that itself). If three nights of practice change nothing, it asks you for help: a held request in `/proposals`, saying what it fails at and how often.

## Built on existing work

Barth's pieces are known methods; what is new is putting them together in a mind you raise yourself, with an owner who governs how it learns. Where a standard method exists, Barth uses it instead of inventing one. The survey behind this: [reports/Barth prior art landscape.md](../reports/Barth%20prior%20art%20landscape.md).

| Barth piece | Method | Source |
|---|---|---|
| Fast memory + slow mind, sleep | Complementary learning systems | McClelland, McNaughton & O'Reilly 1995; Kumaran, Hassabis & McClelland 2016 |
| Fast recall | Suffix matching blended with the network | Neural cache (Grave et al. 2017), kNN-LM (Khandelwal et al. 2020), infini-gram (Liu et al. 2024) |
| What comes to mind | BM25 with stop terms | Robertson & Zaragoza 2009, via `rank_bm25` |
| Sleep replay | Prioritized experience replay with importance-sampling correction | Schaul et al. 2016 |
| Staying able to learn | Continual backpropagation | Dohare et al., Nature 2024 |
| Reflection | Population-based training's exploit/explore step | Jaderberg et al. 2017 |
| Growing a layer | Function-preserving deepening | Net2Net (Chen et al. 2016) |
| Noticing what it is stuck on | Learning progress | Oudeyer, Kaplan & Hafner 2007 |
| Raising a newborn mind | Creatures' Norns: random brains that learn words from players and consolidate in sleep | Grand et al. 1997 |

What Barth adds: an owner (possibly a child) who governs every change to how the mind learns, through a gate; praise and teaching as replay priority; and a mind that is a file you keep, not a service that can be shut down.

Tests: `uv run pytest`

## How it learns, and who may change that

Barth learns by a few settings: learning rate, sleep batch size, how much replay favours surprising memories and lessons, how much that is corrected for, steps per message, old memories mixed into each step, and the renewal rate. `/settings` shows each value and who set it.

At the end of each sleep Barth **reflects**: it copies itself, tries one setting change per copy on the same data with the same budget, and scores each copy on memories held back from that trial. If a change wins clearly, and wins again on a second, different split of its memories (one lucky split must not change how it learns), Barth proposes it.

A proposal is not a change. It goes through **inbin-gate** (built on the [PSAP](https://github.com/yaotsakpo/PSAP) resolver), the real one, not a copy: `barth/gate/bridge.mjs` loads inbin-gate's own modules unmodified (the PSAP resolver `authority.js`, and `core.mjs` for the owner's signed intent and one-shot approvals). Each Barth has its own gate home, `~/.barth/<name>/gate/`. Barth fetches inbin-gate itself on first run (pinned commit, into `~/.barth/vendor/inbin-gate`), or uses `$INBIN_GATE_DIR` or a checkout at `~/Documents/inbin-gate`. Node.js 18+ is required.

- Authority comes from the **channel** a change arrives on, never from its value.
- Barth's own channel (`barth.reflect`) holds CORROBORATING class over the in-range settings it can test: those take effect.
- Your channel holds ESTABLISHING class. Your setting always outranks Barth's, whatever came last. `/set lr auto` hands it back.
- Out-of-range changes, and settings Barth was not granted, stay PROPOSING: held until you `/approve <id>`.
- No policy can grant Barth `gate.*` or `safety.*`. Those are dropped when the policy loads.

**What it may learn, and from where,** is stated by you, signed, the way a developer states intent to inbin-gate:

```bash
uv run barth policy luna "learn from simple.wikipedia.org and gutenberg.org about dinosaurs and space" --for 720h
uv run barth policy luna            # show it
uv run barth policy luna --clear    # withdraw it
```

This runs inbin-gate's own CLI with Luna's gate home. The statement is signed with a secret in that home and is time-bound; Barth may learn about a topic from a source only if your statement names both exactly (or you approved each once). "dinosaurs" names the topic dinosaur; "any topic" opens them all. A statement written without the secret is no grant.

Every decision is logged with its PSAP derivation in `~/.barth/<name>/gate/decisions.jsonl` (`/decisions`). Who holds which capability is `~/.barth/<name>/policy.json`.

## Games: how people help Barth grow

A game is an experience someone wrote: it talks to Barth, asks, corrects and praises, exactly as you could at the keyboard. It never touches Barth's weights or memory directly. Each game has a quiz that measures the skill without teaching, so you can see whether playing actually helps.

```bash
uv run barth games                       # what is installed
uv run barth play luna --rounds 200      # play the built-in "where-is" game, then sleep
```

Built-in: `where-is` (a caregiver says where things are, then asks). Its quiz checks objects Barth was told about but never asked about, names it has never seen, and real words never used in play. Copying cannot pass it.

Anyone can publish a game as a Python package. A Barth only plays a community game after its owner enables it (`barth enable <barth> <game>`): code from outside is a new channel, so it goes through the gate. See [CONTRIBUTING.md](../CONTRIBUTING.md).
