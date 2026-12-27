"""Where Barth can go to learn by itself. Each source is a site; whether Barth may use it is
never decided here: inbin-gate decides, from what the owner stated (see gate/).

Barth prefers sources with more to read, in the order below, and uses the first one the
gate allows.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "barth/0.0.1 (open-source learning agent)"
MAX_CHARS = 4000


class Page(str):
    """What Barth read: the text, plus the page's own title in other languages, as people wrote
    them on Wikipedia ({"pt": "Vulcão", "it": "Vulcano"}). Barth names a topic with these when
    the child has not yet given their own word for it."""
    names: dict[str, str]

    def __new__(cls, text: str, names: dict[str, str] | None = None):
        page = super().__new__(cls, text)
        page.names = names or {}
        return page


def _api(host: str, **params) -> dict:
    q = urllib.parse.urlencode({"format": "json", **params})
    req = urllib.request.Request(f"https://{host}/w/api.php?{q}", headers={"User-Agent": USER_AGENT})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt:
                raise
            time.sleep(min(float(e.headers.get("Retry-After") or 5), 30))  # Wikipedia asks us to slow down


def _page(host: str, title: str) -> tuple[str, bool, dict[str, str]]:
    """A page's plain text, whether it is a disambiguation page (a list of meanings), and its
    title in other languages (the links to the same article in other Wikipedias), all in
    the one request."""
    d = _api(host, action="query", prop="extracts|pageprops|langlinks", ppprop="disambiguation",
             explaintext=1, redirects=1, lllimit="max", titles=title)
    page = next(iter(d["query"]["pages"].values()))
    # "Spazio (astronomia)": the part in brackets tells encyclopedia pages apart; a child does not say it
    names = {l["lang"]: re.sub(r"\s*\(.*\)$", "", l["*"]).strip() for l in page.get("langlinks", [])}
    return page.get("extract", "") or "", "pageprops" in page, {k: v for k, v in names.items() if v}


def _meaning(topic: str, listing: str, context: set[str]) -> str | None:
    """Pick one meaning from a disambiguation page: lines look like "Outer space, the area beyond...".
    Only meanings whose title contains the topic count (it is still the topic the owner allowed).
    The one sharing most words with what the child said wins; otherwise the first listed."""
    words = lambda t: set(re.findall(r"[a-z]{4,}", t.lower()))
    best, best_score = None, -1
    for line in listing.splitlines():
        m = re.match(r"^([^,\n:]{2,60}),\s+(.+)", line.strip())
        if not m or topic.lower() not in m.group(1).lower():
            continue
        score = len(words(line) & context)
        if score > best_score:
            best, best_score = m.group(1).strip(), score
    return best


def _wikipedia(host: str, topic: str, context: set[str] = frozenset()) -> Page:
    text, ambiguous, names = _page(host, topic)
    if ambiguous:  # the names must be those of the page Barth actually reads
        title = _meaning(topic, text, set(context))
        text, _, names = _page(host, title) if title else ("", False, {})
    text = re.split(r"\n=+ (Related pages|References|Other websites|See also) =+", text)[0]
    text = re.sub(r"\n=+ [^=]+ =+\n", "\n", text)
    return Page(text.strip()[:MAX_CHARS], names)


# preferred first: the bigger encyclopedia has more to read
SOURCES = {
    "en.wikipedia.org": lambda topic, context: _wikipedia("en.wikipedia.org", topic, context),
    "simple.wikipedia.org": lambda topic, context: _wikipedia("simple.wikipedia.org", topic, context),
}


def fetch(source: str, topic: str, context: set[str] = frozenset()) -> Page:
    """Plain text about the topic. context: words from what the child said, to pick the right
    meaning when a word has several (Mercury the planet, not the element)."""
    return SOURCES[source](topic, context)
