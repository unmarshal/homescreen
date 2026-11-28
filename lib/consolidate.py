"""Fold labelled rows into items (one per thing a reader would call the same) and weekly theme trends.

Writes items.jsonl and theme_stats.json. Deterministic; rerun freely.
"""
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime

from common import DATA, item_key, read_corpus, trend_label, write_json, write_jsonl

# Login, account and order pages are noise whatever the service.
UTILITY = re.compile(r"\b(log ?in|sign ?in|sign ?up|verify|verification|2fa|two-factor|account|checkout|cart|"
                     r"order (details|confirmation|status)|settings|password|authenticat|session|billing|invoice|subscription)\b", re.I)
# Deliberate signals outweigh passive ones. Feed rows are not the owner's signal at all: weight 0.
WEIGHT = {"question": 3.0, "search": 2.0, "item": 1.0, "person": 0.5, "work": 1.0, "feed": 0.0}
WEEKS = 13


def main():
    tax = json.loads((DATA / "taxonomy.json").read_text())
    names = {t["id"]: t for t in tax["themes"]}
    C = {c["id"]: c for c in read_corpus()}
    L = {}
    for line in open(DATA / "labels.tsv", encoding="utf-8"):
        i, th, tags, conf = (line.rstrip("\n").split("\t") + ["", "", ""])[:4]
        L[i] = (th, [t for t in tags.split(",") if t], conf)
    rows = [c for c in C.values() if c["id"] in L]

    groups = defaultdict(list)
    for c in rows:
        groups[item_key(c)].append(c)

    items = []
    for key, cs in groups.items():
        theme = Counter(L[c["id"]][0] for c in cs).most_common(1)[0][0]
        tags = Counter(t for c in cs if L[c["id"]][0] == theme for t in L[c["id"]][1])
        base = max(cs, key=lambda c: c["eng"])
        if base["role"] == "item" and UTILITY.search(base["title"]):
            theme = "noise"
        it = {"id": key, "ids": [c["id"] for c in cs], "role": base["role"], "kind": base["kind"],
              "url": base["url"], "host": base["host"], "title": base["title"], "theme": theme,
              "tags": [t for t, _ in tags.most_common(3)], "first": min(c["first"] for c in cs),
              "last": max(c["last"] for c in cs), "visits": sum(c["visits"] for c in cs),
              "days": max(c["days"] for c in cs), "fg_s": sum(c["fg_s"] for c in cs),
              "eng": round(min(base["eng"], 14) + math.log1p(len(cs) - 1), 2)}
        if base["role"] == "feed":  # what the front page said about it, for the page and the editor
            it.update(points=base.get("points", 0), comments=base.get("comments", 0), hn_url=base.get("hn_url"))
        items.append(it)

    # A profile takes the theme of that handle's posts he read; a bare profile says nothing.
    post_theme = defaultdict(Counter)
    for it in items:
        m = it["kind"] == "x-post" and re.match(r"https://x\.com/([^/]+)/status/", it["url"] or "")
        if m:
            post_theme[m.group(1).lower()][it["theme"]] += 1
    for it in items:
        if it["role"] == "person":
            m = re.match(r"https://x\.com/([^/?]+)", it["url"] or "")
            h = m.group(1).lower() if m else None
            it["theme"] = post_theme[h].most_common(1)[0][0] if h and post_theme[h] else "noise"

    write_jsonl(DATA / "items.jsonl", items)

    end = max(c["last"] for c in rows)
    start = end - WEEKS * 7 * 86400
    stats = {}
    for tid, t in names.items():
        # The interest map is the owner's own signal: stories only seen on Hacker News never count.
        its = [it for it in items if it["theme"] == tid and it["role"] != "feed"]
        if not its:
            continue
        series = [0.0] * WEEKS
        for it in its:
            for i in it["ids"]:
                c = C[i]
                wk = int((end - c["last"]) // (7 * 86400))
                if wk < WEEKS:
                    series[WEEKS - 1 - wk] += WEIGHT[c["role"]] * (1 + 0.15 * min(c["eng"], 10))
        recent, prior = sum(series[-2:]) / 2, sum(series[:-2]) / (WEEKS - 2)
        stats[tid] = {"name": t["name"], "area": t["area"], "items": len(its),
                      "questions": sum(it["role"] == "question" for it in its),
                      "searches": sum(it["role"] == "search" for it in its),
                      "weekly": [round(x, 1) for x in series], "recent": round(recent, 1), "prior": round(prior, 1),
                      "trend": round((recent + 1) / (prior + 1), 2),
                      "trend_label": None,
                      "last_seen": datetime.fromtimestamp(max((it["last"] for it in its), default=0), UTC).strftime("%Y-%m-%d")}
    for s in stats.values():
        s["trend_label"] = trend_label(s)
    write_json(DATA / "theme_stats.json", {"start": datetime.fromtimestamp(start, UTC).strftime("%Y-%m-%d"),
                                           "end": datetime.fromtimestamp(end, UTC).strftime("%Y-%m-%d"), "themes": stats})
    print(f"consolidate: {len(items)} items from {len(rows)} labelled rows", file=sys.stderr)


if __name__ == "__main__":
    main()
