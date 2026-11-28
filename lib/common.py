"""Paths, configuration and small helpers shared by every step."""
import hashlib
import json
import os
import pathlib
import re
import sys
import tomllib

DATA = pathlib.Path(os.environ.get("HOMESCREEN_DATA", pathlib.Path.home() / ".local/share/homescreen"))
REPO = pathlib.Path(__file__).resolve().parent.parent
EPOCH_1601 = 11644473600
HISTORY = DATA / "history" / "History"  # where the Mac's push lands (mac/push.sh)
HN = DATA / "hn.jsonl"  # Hacker News front page, one row per story (role feed); not from History

# What each kind of row becomes. Adding a kind in ingest.kind() means deciding its place in these three sets.
CONTENT = {"x-post", "web", "article", "wikipedia", "youtube-video", "github-repo", "reddit", "hn", "hn-story"}
FETCHABLE = {"web", "article", "wikipedia", "github-repo", "reddit", "hn", "hn-story", "youtube-video"}  # text fetched
QUESTION_KINDS = {"grok-chat", "llm-chat"}  # the owner's own questions

# Every theme has one of these areas. They are fixed here, not by the model that proposes themes, so config.toml can
# hide a whole area (page.excluded_areas) before any taxonomy exists.
AREAS = ("work", "learning", "hobby", "faith", "politics-civic", "news-culture", "life-admin", "shopping", "noise")


def config():
    path = DATA / "config.toml"
    if not path.exists():
        path = REPO / "config.example.toml"
    with open(path, "rb") as f:
        return tomllib.load(f)


def hidden_themes(tax, cfg=None):
    """Theme ids kept off the page: every theme in an area of page.excluded_areas, plus page.excluded_themes.
    A name that matches nothing hides nothing, so it is reported rather than ignored."""
    page = (cfg or config()).get("page", {})
    areas = set(page.get("excluded_areas", []))
    named = set(page.get("excluded_themes", []))
    ids = {t["id"] for t in tax["themes"]}
    for a in sorted(areas - set(AREAS)):
        print(f"config: page.excluded_areas has {a!r}, which is not an area ({', '.join(AREAS)})", file=sys.stderr)
    for t in sorted(named - ids):
        print(f"config: page.excluded_themes has {t!r}, which taxonomy.json does not have (homescreen themes lists them)",
              file=sys.stderr)
    return {t["id"] for t in tax["themes"] if t.get("area") in areas} | (named & ids)


def host_pattern(hosts):
    """One anchored regex from a list of host globs such as '*.example.com'."""
    parts = [re.escape(h).replace(r"\*", ".*") for h in hosts]
    return re.compile("^(" + "|".join(parts) + ")$") if parts else re.compile("(?!)")


def stable_id(prefix, *parts):
    h = hashlib.blake2b("\x1f".join(parts).encode(), digest_size=6).hexdigest()
    return f"{prefix}{h}"


def item_key(row):
    """Searches and questions with the same words are one item; a page is its own item, keyed on its URL."""
    if row["role"] in ("search", "question"):
        return stable_id("i", row["role"], row["host"] or "", row["title"].lower().strip())
    return stable_id("i", "page", row["url"])


def read_jsonl(path):
    """Rows of a JSON-lines file. A line that does not parse (a torn append) is skipped and reported."""
    path = pathlib.Path(path)
    if not path.exists():
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    print(f"{path.name}:{n}: skipped a line that does not parse", file=sys.stderr)
    return rows


def read_corpus():
    """Rows from History plus the Hacker News feed rows, which live in their own file and are never purged by ingest."""
    return read_jsonl(DATA / "corpus.jsonl") + read_jsonl(HN)


def latest_by_id(rows):
    """Later rows supersede earlier ones with the same id (appended re-scores, re-fetches)."""
    return {r["id"]: r for r in rows if "id" in r}


def goals_hash():
    goals = json.loads((DATA / "goals.json").read_text())["goals"]
    text = json.dumps(sorted((g["id"], g["statement"]) for g in goals))
    return hashlib.blake2b(text.encode(), digest_size=4).hexdigest()


def trend_label(stat):
    """Rising: the last two weeks average at least 1.5x the weeks before. Fading: under two-thirds of them,
    or under a third of a peak at least three weeks back. Steady otherwise."""
    w = stat["weekly"]
    peak = max(w)
    if stat["trend"] <= 0.67:
        return "fading"
    if peak > 0 and stat["recent"] < peak / 3 and w.index(peak) <= len(w) - 4:
        return "fading"
    if stat["trend"] >= 1.5:
        return "rising"
    return "steady"


def write_jsonl(path, rows):
    tmp = pathlib.Path(str(path) + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(path)


def write_json(path, obj):
    tmp = pathlib.Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)
