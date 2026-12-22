"""Where Barth can go to learn by itself. Each source is a site; whether Barth may use it is
never decided here: inbin-gate decides, from what the owner stated (see gate/).

Barth prefers sources with more to read, in the order below, and uses the first one the
gate allows.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

USER_AGENT = "barth/0.0.1 (open-source learning agent)"
MAX_CHARS = 4000


def _wikipedia(host: str, topic: str) -> str:
    q = urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1,
                                "format": "json", "titles": topic})
    req = urllib.request.Request(f"https://{host}/w/api.php?{q}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as r:
        pages = json.load(r)["query"]["pages"]
    text = next(iter(pages.values())).get("extract", "") or ""
    text = re.split(r"\n=+ (Related pages|References|Other websites|See also) =+", text)[0]
    text = re.sub(r"\n=+ [^=]+ =+\n", "\n", text)
    return text.strip()[:MAX_CHARS]


# preferred first: the bigger encyclopedia has more to read
SOURCES = {
    "en.wikipedia.org": lambda topic: _wikipedia("en.wikipedia.org", topic),
    "simple.wikipedia.org": lambda topic: _wikipedia("simple.wikipedia.org", topic),
}


def fetch(source: str, topic: str) -> str:
    return SOURCES[source](topic)
