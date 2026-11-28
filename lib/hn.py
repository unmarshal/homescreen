"""Pull Hacker News' front page into hn.jsonl: one row per story, role feed.

These rows are not from History: they are what the front page holds today, so the editor can offer the
stories that bear on the owner's goals. They never count towards the interest map. The file is keyed on
the normalised story URL, so a story that stays on the front page keeps one row whose points are
refreshed, and a link the owner also visited folds into the same item.
"""
import concurrent.futures as cf
import html
import json
import re
import sys
import time
import urllib.request
from urllib.parse import urlsplit

from common import HN, config, host_pattern, read_jsonl, stable_id, write_jsonl
from ingest import IP_HOST, norm

API = "https://hacker-news.firebaseio.com/v0"
UA = {"User-Agent": "homescreen/1.0 (a personal daily page; one request per story)"}
RETAIN_DAYS = 21  # a story last on the front page longer ago than this is dropped from the feed
TOP = "https://news.ycombinator.com/item?id={}"


def get(path):
    req = urllib.request.Request(API + path, headers=UA)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def plain(t):
    """An Ask HN body arrives as HTML; keep the words and drop the markup."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def public_host(host):
    """A link from HN is untrusted input: never point the fetcher at this box or a private network."""
    return bool(host) and "." in host and not host.startswith("[") and not IP_HOST.match(host)


def item(hn_id):
    try:
        return get(f"/item/{hn_id}.json")
    except (OSError, ValueError):
        return None


def main():
    conf = config()
    cfg = conf.get("hn", {})
    if not cfg.get("enabled", True):
        print("hn: disabled", file=sys.stderr)
        return
    min_points = int(cfg.get("min_points", 40))
    max_stories = int(cfg.get("max_stories", 40))
    private = host_pattern(conf["filter"]["private_hosts"])
    nav = host_pattern(conf["filter"]["nav_hosts"])
    now = time.time()

    try:
        ids = get("/topstories.json")
    except (OSError, ValueError) as e:
        sys.exit(f"hn: front page unavailable: {e}")
    # Look past the first max_stories ids: jobs, low scores and private links are filtered below.
    with cf.ThreadPoolExecutor(8) as ex:
        stories = list(ex.map(item, ids[: max_stories * 3]))

    old = {r["id"]: r for r in read_jsonl(HN)}
    rows, seen = {}, set()
    for it in stories:
        if len(rows) >= max_stories:
            break
        if not it or it.get("type") != "story" or it.get("dead") or it.get("deleted") or not it.get("title"):
            continue
        if int(it.get("score") or 0) < min_points:
            continue
        url = norm(it.get("url") or TOP.format(it["id"]))
        sp = urlsplit(url)
        host = sp.netloc.lower()
        if sp.scheme not in ("http", "https") or not public_host(host) or private.match(host) or nav.match(host):
            continue
        rid = stable_id("h", url)
        if rid in seen:
            continue
        seen.add(rid)
        prev = old.get(rid, {})
        t = int(it.get("time") or now)
        rows[rid] = {
            "id": rid, "role": "feed", "kind": "hn-story", "url": url, "host": host,
            "title": (it.get("title") or "")[:300], "first": min(prev.get("first", t), t),
            "last": now, "visits": 0, "days": 1, "fg_s": 0, "max_dur_s": 0, "eng": 0.0,
            "hn_id": it["id"], "hn_url": TOP.format(it["id"]), "by": it.get("by"),
            "points": int(it.get("score") or 0), "comments": int(it.get("descendants") or 0),
            "text": plain(it.get("text"))[:3000] or None,
        }
    for rid, r in old.items():  # stories that left the front page stay readable for a while
        if rid not in seen and now - r.get("last", 0) < RETAIN_DAYS * 86400:
            rows[rid] = r
    ordered = sorted(rows.values(), key=lambda r: (-r["points"], r["first"]))
    write_jsonl(HN, ordered)
    print(f"hn: {len(seen)} stories on the front page, {len(ordered)} kept", file=sys.stderr)


if __name__ == "__main__":
    main()
