"""The browser screens: the child's side can never approve; only the parent's, behind the PIN."""
import json
import threading
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer

import pytest

from barth import life
from barth.web import server as web


@pytest.fixture(autouse=True)
def barth_home(tmp_path, monkeypatch):
    monkeypatch.setenv("BARTH_HOME", str(tmp_path))
    monkeypatch.setattr(life, "fetch", lambda source, topic, *_: f"{topic.title()}s are things kids ask about.")


@pytest.fixture
def site():
    holder = web.Home("pip", pin="4321")
    handler = type("H", (web.Handler,), {"holder": holder})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}", holder.family
    httpd.shutdown()
    holder.family.close()


def client():
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def call(url, body=None):
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            with opener.open(req) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)
    return call


def wait_learning(family):
    for _ in range(100):
        if not family.learning:
            return
        threading.Event().wait(0.05)


def test_the_child_screen_cannot_reach_the_parent_side(site):
    url, _ = site
    kid = client()
    assert kid(url + "/api/hello")[1]["name"] == "pip"
    assert kid(url + "/api/parent/state")[0] == 401
    assert kid(url + "/api/parent/policy", {"sources": ["simple.wikipedia.org"], "any_topic": True})[0] == 401
    assert kid(url + "/api/parent/request", {"topic": "volcano", "action": "once"})[0] == 401
    assert kid(url + "/api/parent/login", {"pin": "0000"})[0] == 403


def test_parent_signs_a_policy_and_answers_a_request(site):
    url, family = site
    kid, parent = client(), client()
    for m in ["what are volcanoes?", "tell me about volcanoes", "volcanoes please"]:
        r = kid(url + "/api/talk", {"message": m})[1]
    assert r["asked_parent"]

    assert parent(url + "/api/parent/login", {"pin": "4321"})[0] == 200
    s = parent(url + "/api/parent/policy", {"sources": ["simple.wikipedia.org", "evil.example"],
                                            "topics": ["dinosaurs"], "duration": "1 day"})[1]
    assert s["statement"] == "learn from simple.wikipedia.org about dinosaur"   # unknown sources dropped; the topic as Barth names it
    assert [r["word"] for r in s["requests"]] == ["volcanoes"]
    wait_learning(family)
    assert not family.b.authority.may_learn("simple.wikipedia.org", "volcano")["allowed"]

    s = parent(url + "/api/parent/request", {"topic": "volcano", "action": "once"})[1]
    assert s["requests"] == []
    wait_learning(family)
    assert "volcano" in family.b.life["learned"]
    assert kid(url + "/api/talk", {"message": "what are volcanoes?"})[1]["sources"] == ["simple.wikipedia.org"]
    assert kid(url + "/api/news?since=0")[1]["events"][-1]["topic"] == "volcano"


def test_a_policy_needs_a_source_and_a_topic(site):
    url, _ = site
    parent = client()
    parent(url + "/api/parent/login", {"pin": "4321"})
    assert parent(url + "/api/parent/policy", {"sources": [], "topics": ["space"]})[0] == 400
    assert parent(url + "/api/parent/policy", {"sources": ["simple.wikipedia.org"], "topics": []})[0] == 400


def test_any_topic_needs_the_parent_to_confirm_the_warning(site):
    url, family = site
    parent = client()
    parent(url + "/api/parent/login", {"pin": "4321"})
    code, r = parent(url + "/api/parent/policy", {"sources": ["simple.wikipedia.org"], "any_topic": True})
    assert code == 400 and "fire" in r["error"]
    assert family.b.authority.intent() is None                     # nothing was signed
    code, r = parent(url + "/api/parent/policy", {"sources": ["simple.wikipedia.org"], "any_topic": True,
                                                  "confirm_any_topic": True})
    assert code == 200 and r["statement"] == "learn from simple.wikipedia.org about any topic"


def test_sandbox_visitors_each_get_their_own_barth(monkeypatch):
    sb = web.Sandbox()
    a, sid_a = sb.get(None, create=True)
    b, sid_b = sb.get(None, create=True)
    assert sid_a != sid_b and a.b.path != b.b.path
    assert a.b.authority.may_learn("simple.wikipedia.org", "dinosaur")["allowed"]   # preset policy
    a.b.hear("volcanoes"), a.b.hear("volcanoes!"), a.b.hear("volcanoes?")
    assert a.b.requests() and not b.b.requests()                                   # nothing shared
    for f in (a, b):
        f.close()


def test_the_child_is_not_kept_waiting_while_barth_reads(site):
    import time
    url, family = site
    family.lock.acquire()          # Barth is busy reading in the background
    try:
        t = time.time()
        r = client()(url + "/api/talk", {"message": "what are volcanoes?"})[1]
        assert r.get("busy") and time.time() - t < 5
    finally:
        family.lock.release()
