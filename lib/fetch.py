"""Fetch readable text for engaged pages not fetched before. Page text is untrusted and stored as data only.

Skips anything that looks like an invite, login, unsubscribe or token link, so a GET never acts for you.
Run with: uv run --no-project --with trafilatura --with requests python -I lib/fetch.py
"""
import concurrent.futures as cf
import json
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import requests  # noqa: E402
import trafilatura  # noqa: E402

from common import DATA, FETCHABLE, latest_by_id, read_corpus, read_jsonl  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"}
UNSAFE = re.compile(r"(unsubscribe|confirm|verify|token|invite|lure|login|signin|sign-in|signup|auth|oauth|callback|reset|"
                    r"checkout|cart|/pay|password|session|magic|app\.link|ashbyhq|greenhouse|lever\.co)", re.I)
OPAQUE = re.compile(r"[A-Za-z0-9_\-\.]{28,}")
MIN_ENGAGEMENT = 4.0
MAX_FEED = 50  # Hacker News stories fetched per run; a story whose fetch failed is retried, capped


def one(row):
    url, rec = row["url"], {"id": row["id"], "url": row["url"]}
    sp = urlsplit(url)
    video = row["kind"] == "youtube-video" or (
        row["kind"] == "hn-story" and sp.netloc.endswith("youtube.com") and sp.path == "/watch")
    try:
        if video:
            r = requests.get("https://www.youtube.com/oembed", params={"url": url, "format": "json"}, headers=UA, timeout=15)
            if r.ok:
                rec["author"] = r.json().get("author_name")
            meta = trafilatura.extract_metadata(requests.get(url, headers=UA, timeout=15).text)
            rec["text"] = (meta.description if meta and meta.description else "")[:3000]
            return rec
        r = requests.get(url, headers=UA, timeout=15, allow_redirects=True, stream=True)
        if "html" not in r.headers.get("content-type", ""):
            rec["error"] = "not html"
            return rec
        body = r.raw.read(3_000_000, decode_content=True).decode(r.encoding or "utf-8", "replace")
        text = trafilatura.extract(body, include_comments=False, include_tables=False) or ""
        meta = trafilatura.extract_metadata(body)
        rec.update(text=text[:6000], words=len(text.split()), author=meta.author if meta else None,
                   date=meta.date if meta else None)
    except (requests.ConnectionError, requests.Timeout):
        return None  # transient: not recorded, so the next run tries again
    except Exception as e:  # anything else is recorded and not retried
        rec["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    return rec


def main():
    done = set(latest_by_id(read_jsonl(DATA / "fetched.jsonl")))
    todo, inline, feed = [], [], []
    for c in read_corpus():
        if c["id"] in done or c["kind"] not in FETCHABLE:
            continue
        if c["role"] == "feed":
            sp = urlsplit(c["url"])
            if UNSAFE.search(c["url"]) or OPAQUE.search(sp.path + sp.query):
                continue
            if c.get("text"):  # an Ask HN or Show HN body is already the text
                inline.append({"id": c["id"], "url": c["url"], "text": c["text"][:6000],
                               "words": len(c["text"].split())})
            elif len(feed) < MAX_FEED:
                feed.append(c)
            continue
        if c["role"] != "item" or c["eng"] < MIN_ENGAGEMENT:
            continue
        sp = urlsplit(c["url"])
        if UNSAFE.search(c["url"]) or OPAQUE.search(sp.path + sp.query):
            continue
        todo.append(c)
    n = ok = 0
    with cf.ThreadPoolExecutor(16) as ex, open(DATA / "fetched.jsonl", "a", encoding="utf-8") as f:
        for rec in inline + list(ex.map(one, todo + feed)):
            if rec is None:
                continue
            n += 1
            ok += bool(rec.get("text"))
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
    print(f"fetch: {n} new pages, {ok} with text", file=sys.stderr)


if __name__ == "__main__":
    main()
