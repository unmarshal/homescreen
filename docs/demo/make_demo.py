"""Build the README screenshot's page from invented data: no real person's history is involved.

usage: python3 docs/demo/make_demo.py DIR    writes a fake data directory in DIR and DIR/home.html

The persona (a programmer learning Rust and storage engines, who bakes and plays chess) and every title, note,
question and number here are made up for the picture. Links point at real public pages so the hosts look right.
"""
import json
import os
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
TODAY = "2026-11-24"
START = "2026-08-25"


def theme(tid, name, area, tags=()):
    return {"id": tid, "name": name, "area": area, "description": name,
            "tags": [{"id": f"{tid}-{t}", "name": t} for t in tags] or [{"id": f"{tid}-general", "name": "general"}]}


THEMES = [
    theme("rust-systems", "Rust & systems programming", "learning", ("unsafe", "async")),
    theme("storage-engines", "Databases & storage engines", "learning", ("lsm", "btree", "sqlite")),
    theme("local-llms", "Running models locally", "learning", ("quantization", "inference")),
    theme("home-network", "Home networking", "hobby", ("vpn", "wifi")),
    theme("sourdough", "Sourdough & baking", "hobby", ("starter", "crumb")),
    theme("chess", "Chess", "hobby", ("endgames", "openings")),
    theme("retro-computing", "Retro computing", "hobby", ("6502",)),
    theme("astronomy", "Astronomy & telescopes", "learning", ("astrophotography",)),
    theme("tech-news", "Tech industry news", "news-culture", ("launches",)),
    theme("own-projects", "My own projects", "work", ("repos",)),
    theme("noise", "Noise", "noise"),
    theme("shopping", "Shopping", "shopping"),
    theme("household-finance", "Household finance", "life-admin"),
    theme("health-habits", "Health & habits", "life-admin"),
    theme("family-home", "Family & home", "life-admin"),
]

# 13 weeks, oldest first: rising themes climb at the end, fading ones peaked weeks ago.
WEEKLY = {
    "rust-systems": [4, 6, 5, 8, 7, 9, 10, 9, 12, 14, 13, 24, 31],
    "storage-engines": [0, 0, 1, 2, 1, 3, 2, 4, 5, 6, 8, 17, 22],
    "local-llms": [11, 13, 12, 15, 14, 12, 16, 13, 15, 14, 12, 15, 14],
    "home-network": [6, 4, 7, 5, 6, 8, 5, 6, 7, 5, 6, 7, 6],
    "sourdough": [0, 1, 0, 2, 1, 1, 2, 3, 2, 4, 3, 9, 12],
    "chess": [8, 9, 7, 10, 8, 9, 8, 11, 9, 8, 10, 9, 8],
    "retro-computing": [3, 6, 14, 19, 16, 11, 8, 5, 4, 3, 2, 1, 1],
    "astronomy": [12, 15, 13, 10, 9, 7, 6, 5, 4, 3, 3, 2, 2],
    "tech-news": [9, 10, 8, 11, 12, 9, 10, 11, 9, 10, 12, 10, 11],
}


def stats():
    out = {}
    by_id = {t["id"]: t for t in THEMES}
    sys.path.insert(0, str(REPO / "lib"))
    from common import trend_label
    for tid, w in WEEKLY.items():
        recent, prior = sum(w[-2:]) / 2, sum(w[:-2]) / 11
        s = {"name": by_id[tid]["name"], "area": by_id[tid]["area"], "items": sum(w), "questions": 0, "searches": 0,
             "weekly": [float(x) for x in w], "recent": round(recent, 1), "prior": round(prior, 1),
             "trend": round((recent + 1) / (prior + 1), 2), "trend_label": None,
             "last_seen": TODAY if w[-1] > 3 else "2026-11-09"}
        s["trend_label"] = trend_label(s)
        out[tid] = s
    return {"start": START, "end": TODAY, "themes": out}


GOALS = [
    {"id": "storage-engine", "title": "Build a storage engine", "statement":
     "I want to write a small LSM-tree key-value store in Rust, to understand how real databases hold data.",
     "themes": ["storage-engines", "rust-systems"], "confidence": "high", "source": "user",
     "evidence": ["Asked an assistant 6 times this month about compaction and write amplification",
                  "Searches for 'lsm tree vs b-tree' and 'sstable format' in the last two weeks"]},
    {"id": "rust-fluency", "title": "Get fluent in Rust", "statement":
     "I want to be comfortable with ownership, async and unsafe Rust, not just copying patterns.",
     "themes": ["rust-systems"], "confidence": "high", "source": "user",
     "evidence": ["Rust signal up 2.4x over the last two weeks", "Returned to the Rustonomicon on 5 days"]},
    {"id": "local-models", "title": "Run models at home", "statement":
     "I want a capable model running on my own hardware for private work.",
     "themes": ["local-llms", "home-network"], "confidence": "moderate", "source": "inferred",
     "evidence": ["Steady reading on quantization and inference servers for 13 weeks"]},
]

TODAY_PICKS = [
    {"id": "i1", "title": "Let's Build a Simple Database", "url": "https://cstack.github.io/db_tutorial/",
     "kind": "article", "theme": "storage-engines", "goal": "storage-engine", "return": "read", "minutes": 45,
     "why_now": "You stopped at part 7, the B-tree split, which is exactly where your engine's design question sits."},
    {"id": "i2", "title": "The Rustonomicon", "url": "https://doc.rust-lang.org/nomicon/", "kind": "web",
     "theme": "rust-systems", "goal": "rust-fluency", "return": "read", "minutes": 40,
     "why_now": "Your last three questions were about aliasing and raw pointers; the chapter on them answers all three."},
    {"id": "i3", "title": "Use The Index, Luke", "url": "https://use-the-index-luke.com/", "kind": "web",
     "theme": "storage-engines", "goal": "storage-engine", "return": "reference", "minutes": 20,
     "why_now": "Read the B-tree anatomy section before choosing your SSTable index layout this week."},
    {"id": "i4", "title": "How NAT traversal works", "url": "https://tailscale.com/blog/how-nat-traversal-works",
     "kind": "article", "theme": "home-network", "goal": "local-models", "return": "read", "minutes": 35,
     "why_now": "You searched for reaching your home inference box from outside; this is the clearest explanation."},
    {"id": "i5", "title": "Learn Rust With Entirely Too Many Linked Lists",
     "url": "https://rust-unofficial.github.io/too-many-lists/", "kind": "web", "theme": "rust-systems",
     "goal": "rust-fluency", "return": "try", "minutes": 60,
     "why_now": "Half done in October; the unsafe queue chapter is the practice your aliasing questions point to."},
]

HN = [
    {"id": "h1", "title": "Writing a B-tree from scratch in Rust", "url": "https://github.com/", "kind": "hn-story",
     "goal": "storage-engine", "return": "read", "minutes": 25, "points": 412, "comments": 138, "hn_url": None,
     "hook": "A worked node-split implementation, with the trade-offs you are weighing for your own engine."},
    {"id": "h2", "title": "What I learned running a 70B model on a home server", "url": "https://github.com/",
     "kind": "hn-story", "goal": "local-models", "return": "read", "minutes": 15, "points": 296, "comments": 211,
     "hn_url": None, "hook": "Real throughput numbers and the quantization choices behind them; the thread adds more."},
    {"id": "h3", "title": "Sourdough hydration, measured", "url": "https://github.com/", "kind": "hn-story",
     "goal": None, "return": "read", "minutes": 10, "points": 188, "comments": 97, "hn_url": None,
     "hook": "Your baking reading tripled this fortnight; this one is data, not anecdote."},
]

SHELVES = [
    {"goal": "storage-engine", "items": [
        {"id": "s1", "title": "SQLite: The Next-Generation Query Planner", "url": "https://www.sqlite.org/queryplanner-ng.html",
         "kind": "web", "return": "read", "minutes": 30, "hook": "How a real planner picks indexes, for after your engine has one."},
        {"id": "s2", "title": "How does a relational database work", "url": "http://coding-geek.com/how-databases-work/",
         "kind": "article", "return": "read", "minutes": 90, "hook": "The long overview that ties storage, buffers and transactions together."}]},
    {"goal": "rust-fluency", "items": [
        {"id": "s3", "title": "Asynchronous Programming in Rust", "url": "https://rust-lang.github.io/async-book/",
         "kind": "web", "return": "read", "minutes": 50, "hook": "Pinning finally explained; you asked about it twice."}]},
    {"goal": "local-models", "items": [
        {"id": "s4", "title": "llama.cpp", "url": "https://github.com/ggml-org/llama.cpp", "kind": "github-repo",
         "return": "try", "minutes": 30, "hook": "The server mode is what your home setup needs next."}]},
]

DIGEST = {
    "date": TODAY, "today": TODAY_PICKS, "hn": HN, "shelves": SHELVES,
    "unfinished": [
        {"id": "u1", "title": "Learn Rust With Entirely Too Many Linked Lists",
         "url": "https://rust-unofficial.github.io/too-many-lists/", "kind": "web", "minutes_left": 35,
         "hook": "Chapters 5 and 6 left: the unsafe queue."},
        {"id": "u2", "title": "Lichess practice: endgames", "url": "https://lichess.org/practice", "kind": "web",
         "minutes_left": 20, "hook": "Rook endings, the set you started on Sunday."}],
    "from_saved": [
        {"page": "notes/lsm-trees.md", "title": "LSM trees: notes from the paper", "saved": "2026-06-12",
         "goal": "storage-engine", "url": None,
         "why_now": "Your own summary of compaction strategies, written months before you started building one."},
        {"page": "clippings/write-amplification.md", "title": "Write amplification, explained",
         "saved": "2026-03-02", "goal": "storage-engine", "url": "https://www.sqlite.org/",
         "why_now": "The numbers you will need when you tune your engine's compaction."}],
    "open_questions": [
        {"question": "Should my storage engine use an LSM tree or a B-tree?", "source_ids": [], "last": "2026-11-22",
         "theme": "storage-engines", "next_step":
         "Write both write paths on paper for your workload: mostly appends, few reads. That answer usually settles it."},
        {"question": "When is unsafe Rust actually justified?", "source_ids": [], "last": "2026-11-20",
         "theme": "rust-systems", "next_step": "Read the Rustonomicon's 'Meet Safe and Unsafe', then the unsafe queue chapter."},
        {"question": "Why does my starter peak earlier in winter?", "source_ids": [], "last": "2026-11-18",
         "theme": "sourdough", "next_step": "Track kitchen temperature for a week; a degree or two moves the peak by hours."}],
    "watch": [
        {"topic": "Rust 2027 edition", "why": "Changes to async closures you have been reading about.", "source_ids": []},
        {"topic": "New open-weight model releases", "why": "Your home setup can take a model a size up.", "source_ids": []}],
    "fading": ["Retro computing peaked in mid-September (the 6502 build) and has been quiet since early November.",
               "Astronomy has faded steadily since August."],
}

ITEMS = [{"id": f"x{n}", "role": "item", "host": h} for n, h in enumerate(
    ["cstack.github.io", "doc.rust-lang.org", "www.sqlite.org", "tailscale.com", "lichess.org"])]


def main():
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    tax = {"themes": THEMES, "observations": [], "excluded_from_candidates": ["own-projects"]}
    (out / "taxonomy.json").write_text(json.dumps(tax), encoding="utf-8")
    (out / "theme_stats.json").write_text(json.dumps(stats()), encoding="utf-8")
    (out / "goals.json").write_text(json.dumps({"goals": GOALS}), encoding="utf-8")
    (out / "digest.json").write_text(json.dumps(DIGEST), encoding="utf-8")
    (out / "items.jsonl").write_text("".join(json.dumps(i) + "\n" for i in ITEMS), encoding="utf-8")
    env = {**os.environ, "HOMESCREEN_DATA": str(out)}  # no config.toml: the example config's defaults apply
    subprocess.run([sys.executable, str(REPO / "lib" / "build_home.py")], env=env, check=True)


if __name__ == "__main__":
    main()
