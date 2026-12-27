"""barth: raise a newborn AI from the command line."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import settings as S
from .life import Barth, home

HELP = """\
Talk to Barth by typing. Commands:
  /good            praise its last reply (it does more of that)
  /teach <text>    show it what it could have said to your last message
  /read <file>     read it a text file, like a book
  /play [game] [n] play n rounds of a game with it (default where-is, 100)
  /sleep [steps]   let it sleep: replays memories to consolidate (default 200)
  /stats           how it has grown
  /needs           what it keeps failing at, what it is learning, what it has mastered
  /learn           let it learn on its own now, about what you keep talking about
  /wishes          what it wanted to learn but was not allowed to, and why
  /requests        what it asked its parent to let it learn (a child who keeps asking makes it ask)
How it learns (Barth tunes some of this itself while it sleeps):
  /settings        each learning setting, its value, and who set it
  /set <k> <v>     you change a setting ("auto" hands it back to Barth)
  /reflect         let it experiment on copies of itself now
  /grow <layers>   you grow its brain (it can also grow itself within a budget)
  /rollback [name] list saved minds, or put its mind back as it was (memories stay)
  /proposals       changes Barth wants but may not make alone
  /approve <id>    approve one of them
  /decisions       the log of every change and why it was allowed or held
  /help            this help
  /bye             save and leave (Ctrl-D works too)
Barth starts knowing nothing. Expect babble at first."""


def _bar(i: int, n: int, label: str) -> None:
    w = 30
    filled = int(w * i / n)
    sys.stdout.write(f"\r  {label} [{'#' * filled}{'.' * (w - filled)}] {i}/{n}")
    sys.stdout.flush()
    if i == n:
        sys.stdout.write("\n")


def _print_stats(b: Barth) -> None:
    for k, v in b.stats().items():
        print(f"  {k:30} {v}")
    print("  (surprise = bits per character it didn't expect; a random newborn is ~8)")


def _do_play(b: Barth, game: str, rounds: int) -> None:
    from .games import available
    games = available()
    if game not in games:
        print(f"  no game called {game}. Installed: {', '.join(games)}")
        return
    def bar(i, n, acc):
        _bar(i, n, f"playing {game} (right lately {acc:.0%})")
    acc, q = b.play(games[game], rounds, progress=bar)
    hist = b.life["games"][game]
    print("  quiz (skill only, nothing learned), last sessions oldest first:")
    for k in q:
        trail = " -> ".join(f"{h['quiz'].get(k, 0):.0%}" for h in hist[-6:])
        print(f"    {k:18} {trail}")


def _list_games(b: Barth | None = None) -> None:
    from .games import available
    for name, cls in available().items():
        kind = "built-in" if cls.builtin else "community"
        state = ""
        if b is not None:
            state = "  [allowed]" if b.may_play(cls) else "  [needs: barth enable]"
        print(f"  {name:14} {kind:10} {cls.description}{state}")


def _do_read(b: Barth, path: str) -> None:
    text = Path(path).expanduser().read_text(errors="ignore")
    n = b.read(text, progress=lambda i, n: _bar(i, n, "reading"))
    print(f"  {b.name} listened to {len(text)} characters ({n} pages).")


def _print_sources(b: Barth) -> None:
    if b.last_sources is not None:
        where = ", ".join(b.last_sources) if b.last_sources else "nothing it learned yet"
        print(f"  \033[2m(from what it learned: {where})\033[0m")
        return
    t = b.last_trace
    if not t:
        return
    recalled = sum(1 for _, r, _ in t if r)
    longest = max(k for _, _, k in t)
    if recalled == len(t):
        src = "all from memory (fast recall)"
    elif recalled == 0:
        src = "all from what it has learned (skill)"
    else:
        src = f"{recalled}/{len(t)} letters from memory, the rest from skill"
    print(f"  \033[2m({src}; longest recalled stretch {longest} chars)\033[0m")


def _do_sleep(b: Barth, steps: int) -> None:
    before, after = b.sleep(steps, progress=lambda i, n: _bar(i, n, "sleeping"))
    print(f"  {b.name} slept. Surprise on its memories: {before:.2f} -> {after:.2f} bits/char")
    for e in b.last_need_events:
        print(f"  {e}")
    _do_reflect(b)
    _do_learn(b)


def _do_learn(b: Barth) -> None:
    """Barth decides what to learn and where; inbin-gate rules on each source."""
    events = b.self_learn()
    if not events:
        print(f"  {b.name} has nothing new it wants to learn (it learns about what you keep talking about).")
    for e in events:
        _print_learn_event(b, e)
    for r in b.requests("open"):
        print(f"  It is waiting for its parent about {r['word']} (request {r['id']}: barth requests {b.name}).")


def _print_learn_event(b: Barth, e: dict) -> None:
    if e["step"] == "wants":
        print(f"  {b.name} wants to learn about {e['topic']} ({e['why']}).")
    elif e["step"] == "gate":
        by = list(dict.fromkeys("owner approval" if c.startswith("owner approval") else c for c in e["by"]))
        verdict = (f"allowed ({', '.join(by)})" if e["allowed"]
                   else f"held: your policy does not name {' or '.join(e['missing'])}")
        print(f"    inbin-gate, learn from {e['source']}: {verdict}")
    elif e["step"] == "learned":
        print(f"  It read {e['chars']:,} characters about {e['topic']} from {e['source']}.")
    elif e["step"] == "error":
        print(f"  It could not reach {e['source']}: {e['error']}")
    elif e["step"] == "empty":
        print(f"  {e['source']} had nothing about {e['topic']}.")


def _do_wishes(b: Barth) -> None:
    wishes = b.life.get("wishes", [])
    if not wishes:
        print("  none")
    for w in wishes:
        missing = w.get("missing") or [f"the source {w['source']}"]
        print(f"  learn about {w['topic']} from {w['source']}: {w['why']}. Not named: {' or '.join(missing)}.")


def _ago(t: float) -> str:
    m = int((time.time() - t) // 60)
    return "just now" if m < 1 else f"{m} min ago" if m < 60 else f"{m // 60} h ago" if m < 1440 else f"{m // 1440} days ago"


def _do_requests(b: Barth) -> None:
    rs = b.requests()
    if not rs:
        print(f"  {b.name} has not asked for anything.")
        return
    for r in rs:
        print(f"  {r['id']}  learn about {r['word']}: {r['status']} (asked {r['asks']} times, {_ago(r['opened'])})")
        if r["status"] == "open":
            print(f"        the child said: " + " / ".join(f'"{x}"' for x in r["examples"]))
    if b.requests("open"):
        t = b.requests("open")[0]["word"]
        print(f"""  To answer (as the parent):
    barth requests {b.name} --allow {t}     allow once, signed by inbin-gate
    barth requests {b.name} --decline {t}   say no; {b.name} stops asking and tells the child
    barth policy {b.name} "learn from <sources> about <topics> and {t}"   allow for good""")


def _serve(a) -> None:
    if a.sandbox:
        import tempfile
        from .gate import check
        os.environ["INBIN_GATE_DIR"] = str(check())  # fetch inbin-gate once, before the home moves
        os.environ["BARTH_HOME"] = tempfile.mkdtemp(prefix="barth-sandbox-")
    elif not a.name:
        raise ValueError("name the Barth to serve (barth serve pip), or use --sandbox")
    if a.host not in ("127.0.0.1", "localhost") and not a.sandbox:
        print("Open to your network: anyone on it can reach the child's screen. The parent's screen needs the PIN.")
    from .web.server import serve
    serve(a.name, a.host, a.port, a.pin, a.sandbox)


def _requests(a) -> None:
    b = Barth.load(a.name)
    if a.decline:
        r = b.decline(_topic(a.decline))
        print(f"  declined: {b.name} will not learn about {a.decline}, and will tell the child." if r
              else f"  {b.name} has no open request about {a.decline}.")
        b.save()
    elif a.allow:
        _allow(argparse.Namespace(name=a.name, source=None, topic=a.allow))
        topic = _topic(a.allow)
        if not b.authority.may_learn(None, topic)["allowed"]:
            print("  (inbin-gate did not take it; nothing changed.)")
            return
        print(f"  {b.name} may learn about {a.allow} once, from a source your policy names. It learns now:")
        for e in b.self_learn():
            if e["topic"] == topic:
                _print_learn_event(b, e)
        b.save()
    else:
        _do_requests(b)


def _do_needs(b: Barth) -> None:
    rows = b.needs.report()
    if not rows:
        print("  Nothing yet. It learns what it is good and bad at from your /good and /teach.")
        return
    practising = set(b.practising())
    print(f"  {'status':9} {'hit rate':>8} {'progress':>8} {'tries':>5}  kind of question")
    for r in rows[:15]:
        mark = "  (practising)" if r["topic"] in practising else ""
        print(f"  {r['status']:9} {r['rate']:8.0%} {r['progress']:+8.0%} {r['tries']:5}  {r['topic']}{mark}")


def _policy(a) -> None:
    """The owner's channel is inbin-gate's own CLI, run here with this Barth's gate home.

    The statement is signed with a secret in that home; Barth's own process never writes it."""
    from .gate import check
    d = check()
    if not (home() / a.name / "life.json").exists():
        raise FileNotFoundError(f"No Barth named {a.name}.")
    text = " ".join(a.statement)
    if "any topic" in text.lower() and not a.clear and not a.yes:
        from .web.server import ANY_TOPIC_WARNING
        print(f"  {ANY_TOPIC_WARNING}")
        if input("  Allow any topic anyway? Type yes: ").strip().lower() != "yes":
            print("  Not signed. Nothing changed.")
            return
    args = ["--clear"] if a.clear else ([text, "--for", a.duration] if a.statement else [])
    env = dict(os.environ, INBIN_GATE_HOME=str(home() / a.name / "gate"))
    subprocess.run(["node", str(d / "gate" / "cli.mjs"), "intent", *args], env=env, check=True)


def _topic(text: str) -> str:
    """The owner's word for a topic, in any language, as the name Barth's voice uses for it."""
    from . import voice
    return voice.get().understand(text)["topic"] or text.strip().lower()


def _allow(a) -> None:
    """A one-shot approval for one exact source, signed by inbin-gate's own code (core.writeApproval)."""
    from .gate import check
    d = check()
    if not (home() / a.name / "life.json").exists():
        raise FileNotFoundError(f"No Barth named {a.name}.")
    if not a.source and not a.topic:
        raise ValueError("say what to allow: a source (en.wikipedia.org) and/or --topic volcanoes")
    env = dict(os.environ, INBIN_GATE_HOME=str(home() / a.name / "gate"))
    core = json.dumps((d / "gate" / "core.mjs").as_uri())
    sys.stdout.flush()  # inbin-gate's node process writes to the same terminal
    for action, value, what in (("learn_from", a.source, "learn from"),
                                ("learn_about", a.topic and _topic(a.topic), "learn about")):
        if not value:
            continue
        script = (f"import {{ writeApproval }} from {core};"
                  f"const o = writeApproval({json.dumps(action)}, {json.dumps(value)}, {{ by: 'owner (terminal)', forMs: 24 * 3600e3 }});"
                  f"console.log(`approved once, until ${{o.expiresAt}}: {what} ${{o.value}}`);")
        subprocess.run(["node", "--input-type=module", "-e", script], env=env, check=True)


def _fmt(v) -> str:
    return f"{v:.2g}" if isinstance(v, float) else str(v)


def _do_reflect(b: Barth) -> None:
    print(f"  {b.name} is dreaming about how it learns...")
    r = b.reflect()
    if "skipped" in r:
        print(f"  (no experiments: {r['skipped']})")
        return
    base = r["baseline"]
    print(f"    as it learns now          surprise {base.surprise:.3f}")
    for t in r["trials"]:
        delta = t.surprise - base.surprise
        print(f"    {t.knob:12} -> {_fmt(t.value):7} surprise {t.surprise:.3f} ({delta:+.3f})")
    p = r["proposal"]
    if not p:
        print("  Nothing beat the current way by enough. No change.")
        return
    knob = p["predicate"].split(".")[1]
    if knob == "layers":
        if r["grown"]:
            print(f"  It grew its brain to {p['object']} layers ({b.mind.params():,} parameters; "
                  f"allowed: {p['capability']}). Old brain kept as {', '.join(r['grown'])}.")
        else:
            print(f"  It wants to grow to {p['object']} layers, beyond what it may do alone. "
                  f"Held for you: /approve {p['id']}")
        return
    if p["class"] == "PROPOSING":
        print(f"  It wants {knob} = {_fmt(p['object'])}, but that is outside what it may change alone.")
        print(f"  Held for you: /approve {p['id']}")
    elif b.setting(knob) == p["object"]:
        print(f"  It changed {knob} to {_fmt(p['object'])} (allowed: {p['capability']}).")
    else:
        print(f"  It proposed {knob} = {_fmt(p['object'])}, but your setting outranks it.")


def _print_settings(b: Barth) -> None:
    print(f"  {'layers':12} {b.mind.config['layers']:<8} brain size: {b.mind.params():,} parameters")
    for k, knob in S.KNOBS.items():
        print(f"  {k:12} {_fmt(b.setting(k)):8} set by {b.who_set(k):32} {knob.meaning}")


def _print_decisions(b: Barth, n: int = 15) -> None:
    for r in b.authority.records(n):
        print(f"  {r['id']} {r['by']:6} via {r['via']:13} {r['predicate']:26} = {_fmt(r['object']):7} "
              f"-> {r['class']}")
        if r["why"]:
            print(f"         {r['why']}")
        print(f"         trace: {' | '.join(r['trace'][1:])}")


def talk(b: Barth) -> None:
    print("  (loading its voice: small open language models, on this computer...)", flush=True)
    from . import voice
    voice.get().load()
    print(f"{b.name} is awake. ({b.life['messages']} messages heard so far; /help for commands)")
    if b.requests("open"):
        print(f"  {len(b.requests('open'))} request(s) waiting for the parent: barth requests {b.name}")
    try:
        while True:
            try:
                line = input("you> ").strip()
            except EOFError:
                print()
                break
            if not line:
                continue
            try:
                if line.startswith("/"):
                    cmd, _, arg = line.partition(" ")
                    if cmd in ("/bye", "/quit", "/exit"):
                        break
                    elif cmd == "/help":
                        print(HELP)
                    elif cmd == "/good":
                        b.praise()
                        print(f"  {b.name} feels encouraged.")
                    elif cmd == "/teach":
                        if not arg:
                            print("  usage: /teach <what it could have said>")
                            continue
                        b.teach(arg)
                        print(f"  {b.name} noted that.")
                    elif cmd == "/play":
                        parts = arg.split()
                        game = next((p for p in parts if not p.isdigit()), "where-is")
                        n = next((int(p) for p in parts if p.isdigit()), 100)
                        _do_play(b, game, n)
                    elif cmd == "/games":
                        _list_games(b)
                    elif cmd == "/read":
                        _do_read(b, arg)
                    elif cmd == "/sleep":
                        _do_sleep(b, int(arg) if arg else 200)
                    elif cmd == "/stats":
                        _print_stats(b)
                    elif cmd == "/settings":
                        _print_settings(b)
                    elif cmd == "/set":
                        k, _, v = arg.partition(" ")
                        if not v:
                            print("  usage: /set <setting> <value|auto>")
                            continue
                        r = b.owner_set(k, v.strip())
                        print(f"  {r['predicate']} = {_fmt(r['object'])} -> {r['class']} ({r['id']})")
                    elif cmd == "/grow":
                        r = b.owner_grow(int(arg))
                        print(f"  structure.layers = {r['object']} -> {r['class']}; brain now "
                              f"{b.mind.config['layers']} layers, {b.mind.params():,} parameters")
                    elif cmd == "/learn":
                        _do_learn(b)
                    elif cmd == "/wishes":
                        _do_wishes(b)
                    elif cmd == "/requests":
                        _do_requests(b)
                    elif cmd == "/needs":
                        _do_needs(b)
                    elif cmd == "/rollback":
                        if not arg:
                            for n in b.snapshots() or ["  none yet (one is kept before each sleep)"]:
                                print(f"  {n}")
                            continue
                        r = b.rollback(arg.strip())
                        print(f"  structure.rollback = {arg.strip()} -> {r['class']} ({r['id']})")
                    elif cmd == "/reflect":
                        _do_reflect(b)
                    elif cmd == "/proposals":
                        pend = b.authority.pending()
                        if not pend:
                            print("  none")
                        for r in pend:
                            print(f"  {r['id']} {r['predicate']} = {_fmt(r['object'])}  ({r['why']})")
                    elif cmd == "/approve":
                        r = b.approve(arg.strip())
                        print(f"  approved: {r['predicate']} = {_fmt(r['object'])} ({r['id']})")
                    elif cmd == "/decisions":
                        _print_decisions(b)
                    else:
                        print("  unknown command, /help for the list")
                    b.save()
                    continue
                reply = b.hear(line)
                print(f"{b.name}> {reply}")
                _print_sources(b)
                if any(t not in b.life.get("learned", {}) for t in b.life.get("asked_now", [])):
                    _do_learn(b)  # asked about something it may learn: it goes and learns it now
                b.save()
            except (ValueError, FileNotFoundError, IsADirectoryError, PermissionError) as e:
                print(f"  {e}")
    except KeyboardInterrupt:
        print()
    b.save()
    print(f"  {b.name} saved.")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="barth", description="Don't download an AI. Raise one.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("birth", help="create a new Barth with a random (or given) seed")
    s.add_argument("name")
    s.add_argument("--seed", type=int)
    s = sub.add_parser("talk", help="talk to a Barth")
    s.add_argument("name")
    s = sub.add_parser("play", help="play a game with a Barth")
    s.add_argument("name")
    s.add_argument("game", nargs="?", default="where-is")
    s.add_argument("--rounds", type=int, default=100)
    s.add_argument("--sleep", type=int, default=200, help="sleep steps after playing (0 = none)")
    s = sub.add_parser("games", help="list installed games (and which a Barth may play)")
    s.add_argument("name", nargs="?")
    for verb in ("enable", "disable"):
        s = sub.add_parser(verb, help=f"{verb} a community game for a Barth (owner only)")
        s.add_argument("name")
        s.add_argument("game")
    s = sub.add_parser("read", help="read a text file to a Barth")
    s.add_argument("name")
    s.add_argument("file")
    s = sub.add_parser("sleep", help="let a Barth sleep and consolidate")
    s.add_argument("name")
    s.add_argument("--steps", type=int, default=200)
    s = sub.add_parser("stats", help="show how a Barth has grown")
    s.add_argument("name")
    s = sub.add_parser("decisions", help="every change to how a Barth learns, and why")
    s.add_argument("name")
    sub.add_parser("list", help="list your Barths")
    s = sub.add_parser("policy", help="state, signed, what a Barth may learn from (owner only; inbin-gate)")
    s.add_argument("name")
    s.add_argument("statement", nargs="*", help='e.g. "learn from simple.wikipedia.org"; empty: show it')
    s.add_argument("--for", dest="duration", default="720h", help="how long it holds: 30m, 2h, 720h (default)")
    s.add_argument("--clear", action="store_true", help="withdraw it")
    s.add_argument("--yes", action="store_true", help='allow "any topic" without being asked to confirm')
    s = sub.add_parser("languages", help="say which languages your child speaks (owner only)")
    s.add_argument("name")
    s.add_argument("languages", nargs="*", help='in English, e.g. English Portuguese; empty: show them; "any": any language')
    s = sub.add_parser("allow", help="let a Barth learn from one source, or about one topic, once (owner only)")
    s.add_argument("name")
    s.add_argument("source", nargs="?", help="a site, e.g. en.wikipedia.org")
    s.add_argument("--topic", help="a topic, e.g. volcanoes")
    s = sub.add_parser("serve", help="Barth in a browser: a child's screen and a parent's screen (PIN)")
    s.add_argument("name", nargs="?", help="the Barth to serve (created if new); omit with --sandbox")
    s.add_argument("--pin", help="set the parent's PIN (needed the first time)")
    s.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to open it on a tablet on your home network")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--sandbox", action="store_true",
                   help="the public try-it site: a throwaway Barth per visitor, deleted after 30 min idle")
    s = sub.add_parser("requests", help="what a Barth asked its parent to let it learn; answer them (owner only)")
    s.add_argument("name")
    s.add_argument("--allow", metavar="TOPIC", help="allow this topic once, signed by inbin-gate")
    s.add_argument("--decline", metavar="TOPIC", help="say no; Barth stops asking")
    a = p.parse_args(argv)

    try:
        if a.cmd == "games":
            _list_games(Barth.load(a.name) if a.name else None)
            return
        if a.cmd in ("enable", "disable"):
            b = Barth.load(a.name)
            r = b.enable_game(a.game, a.cmd == "enable")
            print(f"  {a.game} {a.cmd}d for {b.name} ({r['id']}, {r['class']})")
            return
        if a.cmd == "policy":
            _policy(a)
            return
        if a.cmd == "allow":
            _allow(a)
            return
        if a.cmd == "languages":
            b = Barth.load(a.name)
            if a.languages:
                b.set_languages([] if [l.lower() for l in a.languages] == ["any"] else a.languages)
                b.save()
            now = b.life.get("languages") or []
            print(f"  {b.name} listens for: {', '.join(now) if now else 'any language'}")
            return
        if a.cmd == "requests":
            _requests(a)
            return
        if a.cmd == "serve":
            _serve(a)
            return
        if a.cmd == "list":
            names = sorted(d.name for d in home().glob("*") if (d / "life.json").exists())
            print("\n".join(names) if names else f"No Barths yet in {home()}. Try: barth birth <name>")
            return
        if a.cmd == "birth":
            b = Barth.birth(a.name, a.seed)
            print(f"{b.name} was born (seed {b.life['seed']}). It knows nothing yet.")
            print(f"Talk to it: barth talk {b.name}")
            return
        b = Barth.load(a.name)
        if a.cmd == "talk":
            talk(b)
        elif a.cmd == "play":
            try:
                _do_play(b, a.game, a.rounds)
                if a.sleep:
                    before, after = b.sleep(a.sleep, progress=lambda i, n: _bar(i, n, "sleeping"))
                    print(f"  slept: surprise on its memories {before:.2f} -> {after:.2f}")
            except PermissionError as e:
                sys.exit(str(e))
            b.save()
        elif a.cmd == "read":
            _do_read(b, a.file)
            b.save()
        elif a.cmd == "sleep":
            _do_sleep(b, a.steps)
            b.save()
        elif a.cmd == "stats":
            _print_stats(b)
            _print_settings(b)
        elif a.cmd == "decisions":
            _print_decisions(b, 50)
    except (FileExistsError, FileNotFoundError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
