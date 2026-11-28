"""Read the History file into corpus.jsonl: one row per page, question or search, with stable ids.

Private and navigation hosts are dropped here and never read again. Rerunning
on a newer History file updates existing rows and adds new ones.
"""
import math
import re
import sqlite3
import sys
from collections import defaultdict
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from common import CONTENT, DATA, EPOCH_1601, HISTORY, QUESTION_KINDS, config, host_pattern, read_jsonl, stable_id, write_jsonl

IP_HOST = re.compile(r"^\d+\.\d+\.\d+\.\d+(:\d+)?$")
TRACKING = re.compile(r"^(utm_|fbclid|gclid|ref_src|ref_url|s$|t$|si$|feature$|pp$|igshid)")


def norm(url):
    p = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not TRACKING.match(k)]
    host, path = p.netloc.lower(), p.path.rstrip("/") or "/"
    if host in ("www.youtube.com", "youtube.com", "m.youtube.com") and path == "/watch":
        q = [(k, v) for k, v in q if k == "v"]
    if host in ("x.com", "twitter.com", "mobile.twitter.com"):
        host, q = "x.com", []
        m = re.match(r"^/([^/]+)/status/(\d+)", path)
        if m:
            path = f"/{m.group(1)}/status/{m.group(2)}"
    if host in ("grok.com", "chatgpt.com", "claude.ai", "gemini.google.com"):
        q = []  # a chat is one row, whatever turn ('rid' and the like) was open
    if host == "github.com":
        m = re.match(r"^/([^/]+)/([^/]+)", path)
        if m and m.group(1) not in ("orgs", "settings", "notifications", "search", "topics", "marketplace"):
            path, q = f"/{m.group(1)}/{m.group(2)}", []
    return urlunsplit((p.scheme, host, path, urlencode(q), ""))


def kind(host, path):
    if host == "x.com":
        if re.match(r"^/[^/]+/status/\d+$", path):
            return "x-post"
        if path.startswith("/i/") or path in ("/home", "/notifications", "/explore", "/messages"):
            return "x-feed"
        return "x-profile"
    if host.endswith("youtube.com"):
        return "youtube-video" if path == "/watch" else "youtube-other"
    if host in ("grok.com", "chatgpt.com", "claude.ai", "gemini.google.com"):
        q = []  # a chat is one row, whatever turn ('rid' and the like) was open
    if host == "github.com":
        return "github-repo" if len([s for s in path.split("/") if s]) >= 2 else "github-other"
    if host == "grok.com":
        return "grok-chat" if path.startswith("/c/") else "grok-other"
    if host in ("chatgpt.com", "claude.ai", "gemini.google.com"):
        return "llm-chat"
    if host.endswith("wikipedia.org"):
        return "wikipedia"
    if host.endswith("reddit.com"):
        return "reddit"
    if host == "news.ycombinator.com":
        return "hn"
    if host.endswith("substack.com") or "/p/" in path:
        return "article"
    return "web"


def clean_title(t):
    t = re.sub(r"^\(\d+\)\s*", "", t or "")
    return re.sub(r"\s*[/|-]\s*(X|YouTube)$", "", t).strip()


def engagement(fg_s, max_dur_s, days, visits):
    # Foreground seconds when known; open-tab time capped and discounted; return visits count most.
    return round(math.log1p(fg_s) + 0.5 * math.log1p(min(max_dur_s, 900)) + 1.5 * (days - 1) + 0.3 * min(visits, 10), 2)


def main():
    cfg = config()
    private = host_pattern(cfg["filter"]["private_hosts"])
    nav = host_pattern(cfg["filter"]["nav_hosts"])
    own = re.compile(cfg["filter"]["own_url_pattern"])
    con = sqlite3.connect(f"file:{HISTORY}?immutable=1", uri=True)
    rows = con.execute("""
        select u.url, u.title, v.visit_time, v.visit_duration, c.total_foreground_duration
        from visits v join urls u on u.id = v.url left join context_annotations c on c.visit_id = v.id""").fetchall()

    pages = defaultdict(lambda: {"t": [], "fg": 0.0, "dur": 0.0, "titles": set()})
    dropped = defaultdict(int)
    for url, title, vt, vd, fg in rows:
        p = urlsplit(url)
        host = p.netloc.lower()
        if p.scheme not in ("http", "https"):
            dropped["non-http"] += 1
            continue
        if private.match(host) or IP_HOST.match(host):
            dropped["private"] += 1
            continue
        if nav.match(host):
            dropped["nav"] += 1
            continue
        key = norm(url)
        pg = pages[key]
        pg["t"].append(vt / 1e6 - EPOCH_1601)
        pg["fg"] += max(fg or 0, 0) / 1e6  # -1 s means unknown
        pg["dur"] = max(pg["dur"], vd / 1e6)
        if title:
            # A collapsed page (a GitHub repo's subpages) takes the title of its own URL when that was visited.
            pg["titles"].add((key == url.rstrip("/"), title))

    corpus = []
    for url, pg in pages.items():
        sp = urlsplit(url)
        k = kind(sp.netloc, sp.path)
        # Deterministic: the page's own title first, then the longest, ties broken by the text.
        title = clean_title(max(pg["titles"], key=lambda t: (t[0], len(t[1]), t[1]))[1] if pg["titles"] else "")
        if not title or title in ("X", "YouTube", "Grok", "Home"):
            continue
        if k in CONTENT:
            role = "work" if own.search(url) else "item"
        elif k in QUESTION_KINDS:
            role = "question"
        elif k == "x-profile":
            role = "person"
        else:
            continue
        days = len({int(t // 86400) for t in pg["t"]})
        corpus.append({"id": stable_id("p", url), "role": role, "kind": k, "url": url, "host": sp.netloc,
                       "title": title[:300], "first": min(pg["t"]), "last": max(pg["t"]), "visits": len(pg["t"]),
                       "days": days, "fg_s": round(pg["fg"]), "max_dur_s": round(pg["dur"]),
                       "eng": engagement(pg["fg"], pg["dur"], days, len(pg["t"]))})

    searches, private_terms = {}, set()
    for term, t, url in con.execute("""select k.term, u.last_visit_time, u.url from keyword_search_terms k
                                       join urls u on u.id = k.url_id"""):
        host = urlsplit(url).netloc.lower()
        if private.match(host) or IP_HOST.match(host):
            private_terms.add(stable_id("s", term.lower().strip()))
            continue
        key = term.lower().strip()
        if key not in searches or t > searches[key][1]:
            searches[key] = (term, t)
    for term, t in searches.values():
        corpus.append({"id": stable_id("s", term.lower().strip()), "role": "search", "kind": "search", "url": None,
                       "host": None, "title": term[:300], "first": t / 1e6 - EPOCH_1601, "last": t / 1e6 - EPOCH_1601,
                       "visits": 1, "days": 1, "fg_s": 0, "eng": 1.0})

    # Chromium keeps ~90 days. Rows that aged out are kept; rows partly aged out never lose what was counted.
    stored = {r["id"]: r for r in read_jsonl(DATA / "corpus.jsonl")}
    for c in corpus:
        old = stored.pop(c["id"], None)
        if old:
            c["first"] = min(c["first"], old["first"])
            for k in ("visits", "days", "fg_s", "max_dur_s"):
                c[k] = max(c.get(k, 0), old.get(k, 0))
            if c["role"] != "search":
                c["eng"] = engagement(c["fg_s"], c["max_dur_s"], c["days"], c["visits"])
    # A host made private later is purged from what was stored too (pages by host, searches typed on it).
    kept = [r for r in stored.values()
            if r["id"] not in private_terms and not (r["host"] and (private.match(r["host"]) or IP_HOST.match(r["host"])))]
    dropped["purged"] = len(stored) - len(kept)
    write_jsonl(DATA / "corpus.jsonl", kept + corpus)
    print(f"ingest: {len(corpus)} rows from history, {len(kept)} older rows kept, dropped {dict(dropped)}", file=sys.stderr)


if __name__ == "__main__":
    main()
