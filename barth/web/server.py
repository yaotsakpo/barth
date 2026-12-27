"""Barth in a browser: a screen for the child, and a screen for the parent behind a PIN.

Two ways to run it:

  barth serve pip              at home: one Barth, kept on this computer. Open it on a tablet on
                               the home network with --host 0.0.0.0.
  barth serve --sandbox        the public try-it site: each visitor gets a throwaway Barth with a
                               preset policy, deleted after 30 minutes idle. Not for real children.

The rule that carries over from the terminal: the child's screen can never approve anything.
Only the parent's endpoints, behind the PIN, sign through inbin-gate (barth.gate.owner_*).
Barth's own code never writes what it may learn.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import shutil
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..gate import owner_approves_once, owner_states
from ..interests import interests
from .. import voice as V
from .. import messages as M
from ..life import Barth, home
from ..sources import SOURCES

STATIC = Path(__file__).parent / "static"
MAX_MESSAGE = 300
SANDBOX_IDLE = 30 * 60
SANDBOX_MAX = 30
SANDBOX_PIN = "1234"
ANY_TOPIC_WARNING = ("With any topic, Barth may learn about anything your child brings up, including fire, "
                     "medicine, weapons or other things you may not want them to hear about. Naming topics is safer.")
SANDBOX_POLICY = {"sources": ["simple.wikipedia.org"], "topics": ["dinosaurs", "space"], "any_topic": False}
DURATIONS = {"1 day": "24h", "1 week": "168h", "30 days": "720h"}


def canonical(text: str) -> str | None:
    """The parent's word for a topic, in any language, as the name Barth's voice gives that
    topic ("dinosaures" -> "dinosaur"), so the signed policy and the child's words meet."""
    text = " ".join(str(text).split())[:60]
    if not text:
        return None
    return V.get().understand(text)["topic"]


def statement(policy: dict) -> str:
    """The owner's policy in the plain words inbin-gate signs."""
    about = "any topic" if policy.get("any_topic") else " and ".join(policy["topics"])
    return f"learn from {' and '.join(policy['sources'])} about {about}"


class Family:
    """One Barth, its parent's PIN, and what happened lately (for the child's screen)."""

    def __init__(self, barth: Barth, pin_hash: str, salt: str, display_name: str | None = None):
        self.b, self.pin_hash, self.salt = barth, pin_hash, salt
        self.name = display_name or barth.name
        self.lock = threading.RLock()
        self.parent_tokens: set[str] = set()
        self.news: list[dict] = []
        self.learning = False
        self.last_look = None  # what Barth's wishes and the policy looked like when it last tried
        self.touched = time.time()

    @property
    def web_file(self) -> Path:
        return self.b.path / "web.json"

    def web(self) -> dict:
        return json.loads(self.web_file.read_text()) if self.web_file.exists() else {}

    def check_pin(self, pin: str) -> bool:
        h = hashlib.sha256((self.salt + str(pin)).encode()).hexdigest()
        return secrets.compare_digest(h, self.pin_hash)

    # ---------- the child's side ----------

    def talk(self, message: str) -> dict:
        self.touched = time.time()
        # while Barth reads in the background, the child gets an answer at once, not a long wait
        if not self.lock.acquire(timeout=2):
            lang = self.b.life.get("last_language", "English")  # reading needs no voice: it is free to speak
            return {"reply": M.text("busy", lang, V.get()), "sources": [],
                    "asked_parent": False, "busy": True}
        try:
            before = len(self.b.requests())
            reply = self.b.hear(message)
            asked = len(self.b.requests()) > before
            out = {"reply": reply, "sources": self.b.last_sources or [], "asked_parent": asked}
            self.b.save()
        finally:
            self.lock.release()
        self.learn_in_background()
        return out

    def _look(self) -> tuple:
        """What would make trying again worthwhile: new things it wants, or a changed policy."""
        wants = sorted(t for t, _ in interests(self.b.life.get("heard_topics", [])))
        return (tuple(wants), tuple(self.b.life.get("asked_now", [])), (self.b.authority.intent() or {}).get("sig"))

    def learn_in_background(self, force: bool = False) -> None:
        """Barth decides by itself whether there is something new to learn; inbin-gate rules.
        It does not ask the gate again about the same things when nothing changed."""
        with self.lock:
            if self.learning:
                return
            look = self._look()
            if look == self.last_look and not force:
                return
            self.last_look = look
            self.learning = True

        def run():
            try:
                with self.lock:
                    events = self.b.self_learn()
                    for e in events:
                        if e["step"] == "learned":
                            self.news.append({"n": len(self.news) + 1, "kind": "learned", "topic": e["topic"],
                                              "source": e["source"], "t": time.time()})
                    self.b.save()
            finally:
                self.learning = False

        threading.Thread(target=run, daemon=True).start()

    def news_since(self, n: int) -> dict:
        return {"events": [e for e in self.news if e["n"] > n], "learning": self.learning}

    # ---------- the parent's side (only reached with a parent token) ----------

    def parent_state(self) -> dict:
        with self.lock:
            intent = self.b.authority.intent() or {}
            web = self.web()
            policy = web.get("policy")
            live = bool(intent.get("text")) and policy is not None and intent["text"] == statement(policy)
            log = self.b.path / "gate" / "decisions.jsonl"
            decisions = [json.loads(l) for l in log.read_text().splitlines()][-15:] if log.exists() else []
            return {
                "name": self.name,
                "policy": policy if live else None,
                "statement": intent.get("text") or "",
                "expires": intent.get("expiresAt") if intent.get("text") else None,
                "invalid": intent.get("invalid"),
                "sources": list(SOURCES),
                "durations": list(DURATIONS),
                "languages": self.b.life.get("languages") or [],
                "requests": [r for r in self.b.requests() if r["status"] == "open"],
                "answered": [r for r in self.b.requests() if r["status"] != "open"][-10:],
                "learned": [{"topic": t, **v} for t, v in self.b.life.get("learned", {}).items()],
                "decisions": [{"at": d["at"], "topic": d["topic"], "source": d["source"], "allowed": d["allowed"],
                               "approved_once": any(c.startswith("owner approval") for o in d["operands"]
                                                    for c in o["establishedBy"]),
                               "missing": [m for o in d["operands"] if not o["allowed"]
                                           for m in [f"{'source' if o['action'] == 'learn_from' else 'topic'} {o['value']}"]]}
                              for d in reversed(decisions)],
                "messages": self.b.life.get("messages", 0),
            }

    def set_policy(self, sources: list, topics: list, any_topic: bool, duration: str,
                   confirm_any_topic: bool = False) -> dict:
        sources = [s for s in sources if s in SOURCES]
        topics = sorted({c for c in (canonical(t) for t in topics) if c})
        if not sources:
            raise ValueError("choose at least one source")
        if not topics and not any_topic:
            raise ValueError("name at least one topic, or allow any topic")
        if any_topic and not confirm_any_topic:
            raise ValueError(ANY_TOPIC_WARNING + " Confirm to allow it anyway.")
        policy = {"sources": sources, "topics": topics, "any_topic": bool(any_topic)}
        with self.lock:
            owner_states(self.b.path, statement(policy), DURATIONS.get(duration, "720h"))
            web = self.web()
            web["policy"] = policy
            self.web_file.write_text(json.dumps(web, indent=1))
        self.learn_in_background(force=True)
        return self.parent_state()

    def set_languages(self, languages: list) -> dict:
        with self.lock:
            self.b.set_languages([str(l) for l in languages])
            self.b.save()
        return self.parent_state()

    def answer(self, topic: str, action: str) -> dict:
        topic = topic.strip().lower()
        with self.lock:
            req = next((r for r in self.b.requests("open") if r["topic"] == topic), None)
            if req is None:
                raise ValueError(f"no open request about {topic}")
            if action == "decline":
                self.b.decline(topic)
                self.b.save()
            elif action == "once":
                owner_approves_once(self.b.path, "learn_about", topic, by="parent (web)")
            elif action == "always":
                policy = self.web().get("policy")
                if not policy:
                    raise ValueError("set a policy first: which sources Barth may learn from")
                self.set_policy(policy["sources"], policy["topics"] + [req["topic"]], policy["any_topic"], "30 days",
                                confirm_any_topic=policy["any_topic"])  # the parent confirmed it when they set it
            else:
                raise ValueError("action must be once, always or decline")
        if action != "decline":
            self.learn_in_background(force=True)
        return self.parent_state()

    def close(self) -> None:
        self.b.authority.close()


def make_pin(pin: str) -> tuple[str, str]:
    salt = secrets.token_hex(8)
    return hashlib.sha256((salt + pin).encode()).hexdigest(), salt


# ---------- the families this server holds ----------

class Home:
    """At home: one Barth, kept."""
    sandbox = False

    def __init__(self, name: str, pin: str | None):
        b = Barth.load(name) if (home() / name / "life.json").exists() else Barth.birth(name)
        web = json.loads((b.path / "web.json").read_text()) if (b.path / "web.json").exists() else {}
        if pin:
            web["pin_hash"], web["salt"] = make_pin(pin)
            (b.path / "web.json").write_text(json.dumps(web, indent=1))
        if "pin_hash" not in web:
            raise ValueError("set a parent PIN the first time: barth serve <name> --pin 1234")
        self.family = Family(b, web["pin_hash"], web["salt"])

    def get(self, sid: str | None, create: bool = False) -> tuple[Family | None, str | None]:
        return self.family, sid


class Sandbox:
    """The public try-it site: a throwaway Barth per visitor, with a preset policy."""
    sandbox = True

    def __init__(self):
        self.families: dict[str, Family] = {}
        self.lock = threading.Lock()
        threading.Thread(target=self._sweep, daemon=True).start()

    def get(self, sid: str | None, create: bool = False) -> tuple[Family | None, str | None]:
        with self.lock:
            if sid in self.families:
                return self.families[sid], sid
            if not create:
                return None, None
            if len(self.families) >= SANDBOX_MAX:
                raise OverflowError("the sandbox is full right now; try again in a few minutes")
            sid = secrets.token_hex(12)
            b = Barth.birth(f"s{sid}")
            h, salt = make_pin(SANDBOX_PIN)
            f = Family(b, h, salt, display_name="pip")
            f.web_file.write_text(json.dumps({"policy": SANDBOX_POLICY}))
            owner_states(b.path, statement(SANDBOX_POLICY), "2h")
            self.families[sid] = f
            return f, sid

    def _sweep(self) -> None:
        while True:
            time.sleep(60)
            with self.lock:
                old = [s for s, f in self.families.items() if time.time() - f.touched > SANDBOX_IDLE]
                for s in old:
                    f = self.families.pop(s)
                    f.close()
                    shutil.rmtree(f.b.path, ignore_errors=True)


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    server_version = "Barth"
    holder: Home | Sandbox

    def log_message(self, fmt, *args):  # quiet: no children's messages in server logs
        pass

    def _cookies(self) -> SimpleCookie:
        return SimpleCookie(self.headers.get("Cookie", ""))

    def _cookie(self, key: str) -> str | None:
        c = self._cookies().get(key)
        return c.value if c else None

    def _send(self, code: int, body: bytes, ctype: str, cookies: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (cookies or {}).items():
            self.send_header("Set-Cookie", f"{k}={v}; Path=/; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200, cookies: dict | None = None) -> None:
        self._send(code, json.dumps(obj).encode(), "application/json", cookies)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > 10_000:
            raise ValueError("request too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        path = self.path.split("?")[0]
        pages = {"/": "child.html", "/parent": "parent.html"}
        if path in pages or path.startswith("/static/"):
            name = pages.get(path) or path.removeprefix("/static/")
            f = (STATIC / name).resolve()
            if STATIC.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"not found", "text/plain")
            ctype = {"html": "text/html; charset=utf-8", "css": "text/css", "js": "text/javascript",
                     "svg": "image/svg+xml"}.get(f.suffix[1:], "application/octet-stream")
            return self._send(200, f.read_bytes(), ctype)
        try:
            self._api("GET", path)
        except Exception as e:  # noqa: BLE001
            self._json({"error": str(e)}, 400)

    def do_POST(self):
        try:
            self._api("POST", self.path.split("?")[0])
        except OverflowError as e:
            self._json({"error": str(e)}, 503)
        except Exception as e:  # noqa: BLE001
            self._json({"error": str(e)}, 400)

    def _api(self, method: str, path: str) -> None:
        h = self.holder
        sid = self._cookie("barth_sid")
        child = path in ("/api/hello", "/api/talk", "/api/news")
        old = sid
        f, sid = h.get(sid, create=child)  # the child's screen may start a sandbox session; nothing else can
        if f is None:
            return self._json({"error": "this demo session ended; reload the page"}, 410)
        new_cookie = {"barth_sid": sid} if h.sandbox and sid != old else None
        if path == "/api/hello":
            return self._json({"name": f.name, "sandbox": h.sandbox, "pin": SANDBOX_PIN if h.sandbox else None},
                              cookies=new_cookie)

        # the child's side
        if path == "/api/talk" and method == "POST":
            msg = str(self._body().get("message", "")).strip()[:MAX_MESSAGE]
            if not msg:
                raise ValueError("say something")
            return self._json(f.talk(msg), cookies=new_cookie)
        if path == "/api/news":
            n = int((self.path.split("since=") + ["0"])[1].split("&")[0] or 0)
            return self._json(f.news_since(n))

        # the parent's side
        if path == "/api/parent/login" and method == "POST":
            if not f.check_pin(str(self._body().get("pin", ""))):
                time.sleep(1)
                return self._json({"error": "wrong PIN"}, 403)
            token = secrets.token_hex(16)
            f.parent_tokens.add(token)
            return self._json({"ok": True}, cookies={"barth_parent": token})
        if not path.startswith("/api/parent/"):
            return self._json({"error": "not found"}, 404)
        if self._cookie("barth_parent") not in f.parent_tokens:
            return self._json({"error": "parent PIN needed"}, 401)
        f.touched = time.time()
        if path == "/api/parent/state":
            return self._json(f.parent_state())
        if path == "/api/parent/policy" and method == "POST":
            d = self._body()
            return self._json(f.set_policy(list(d.get("sources", [])), list(d.get("topics", [])),
                                           bool(d.get("any_topic")), str(d.get("duration", "30 days")),
                                           bool(d.get("confirm_any_topic"))))
        if path == "/api/parent/languages" and method == "POST":
            try:
                return self._json(f.set_languages(list(self._body().get("languages", []))))
            except ValueError as e:
                return self._json({"error": str(e)}, 400)
        if path == "/api/parent/request" and method == "POST":
            d = self._body()
            return self._json(f.answer(str(d.get("topic", "")), str(d.get("action", ""))))
        if path == "/api/parent/logout" and method == "POST":
            f.parent_tokens.discard(self._cookie("barth_parent"))
            return self._json({"ok": True})
        return self._json({"error": "not found"}, 404)


def serve(name: str | None, host: str = "127.0.0.1", port: int = 8000, pin: str | None = None,
          sandbox: bool = False) -> None:
    print("Loading Barth's voice (small open language models, on this computer)...", flush=True)
    V.get().load()  # before the first child speaks, not during
    holder = Sandbox() if sandbox else Home(name, pin)
    handler = type("BarthHandler", (Handler,), {"holder": holder})
    httpd = ThreadingHTTPServer((host, port), handler)
    who = "sandbox (throwaway Barths, preset policy)" if sandbox else name
    print(f"Barth web: {who}")
    print(f"  child:  http://{host}:{port}/")
    print(f"  parent: http://{host}:{port}/parent")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        httpd.server_close()
        if isinstance(holder, Home):
            holder.family.b.save()
            holder.family.close()
