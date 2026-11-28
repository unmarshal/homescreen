"""Build or revise the theme taxonomy (taxonomy.json) from a sample of the owner's rows.

usage: bootstrap.py sample [--revise]          write work/sample.tsv for the bootstrap step
       bootstrap.py adopt PROPOSAL [--revise]  check a proposal and make it taxonomy.json

A new owner has no taxonomy, and labelling needs one. `sample` picks rows the way the owner's attention went:
their questions and searches first, then the pages they spent time on, at most a few rows per host so one site
cannot fill the sample, deduplicated by title. A model step proposes themes from it (prompts/bootstrap.md).

Revising keeps every existing theme and tag id, because labels.tsv holds them: the proposal may sharpen
descriptions, add tags and add themes, never rename or drop. The sample is then the rows labelled with low
confidence, which are the ones the taxonomy failed. `adopt` keeps the old file as taxonomy.<date>.json.
"""
import json
import random
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import UTC, date, datetime

from common import AREAS, DATA, read_jsonl, write_json

SAMPLE = 1500
PER_HOST = 0.04  # at most this share of the sample from one host (pages only)
QUOTA = (("question", 0.15), ("search", 0.25), ("work", 0.03), ("person", 0.03), ("item", None))  # None: the rest
REQUIRED = ("noise", "shopping", "household-finance", "health-habits", "family-home")
ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def day(t):
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d")


def low_confidence():
    latest = {}
    if (DATA / "labels.tsv").exists():
        for line in open(DATA / "labels.tsv", encoding="utf-8"):
            f = (line.rstrip("\n").split("\t") + ["", "", ""])[:4]
            latest[f[0]] = f[3]
    return {i for i, conf in latest.items() if conf == "low"}


def sample(revise):
    rows = read_jsonl(DATA / "corpus.jsonl")  # History only: Hacker News rows say nothing about the owner
    if revise:
        low = low_confidence()
        rows = [r for r in rows if r["id"] in low]
    cap = max(5, int(SAMPLE * PER_HOST))
    per_host, titles, picked = Counter(), set(), []
    # Questions and searches are the owner's own words and come first; engagement ranks within a role (searches
    # all score alike, so the latest come first). Pages fill the rest, a few per host.
    for role, share in QUOTA:
        pool = sorted((r for r in rows if r["role"] == role), key=lambda r: (-r["eng"], -r["last"]))
        room = int(SAMPLE * share) if share else SAMPLE - len(picked)
        taken = 0
        for r in pool:
            title = (r["title"] or "").strip()
            key = title.lower()
            if not title or key in titles:
                continue
            if role not in ("question", "search") and per_host[r["host"]] >= cap:
                continue
            titles.add(key)
            per_host[r["host"]] += 1
            picked.append(r)
            taken += 1
            if taken >= room:
                break
    random.Random(0).shuffle(picked)  # no ordering for the model to read meaning into
    lines = ["role\tkind\thost\tlast_seen\tengagement\ttitle"]
    for r in picked:
        t = r["title"].replace("\t", " ").replace("\n", " ")[:160]
        lines.append(f"{r['role']}\t{r['kind']}\t{r['host'] or ''}\t{day(r['last'])}\t{r['eng']}\t{t}")
    (DATA / "work").mkdir(parents=True, exist_ok=True)
    (DATA / "work" / "sample.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"bootstrap: {len(picked)} rows sampled from {len(rows)}", file=sys.stderr)


def problems(tax, old):
    errs = []
    themes = tax.get("themes")
    if not isinstance(themes, list) or not 15 <= len(themes) <= 40:
        return [f"want 15-40 themes, got {len(themes) if isinstance(themes, list) else themes!r}"]
    ids = [t.get("id") for t in themes if isinstance(t, dict)]
    if len(ids) != len(themes) or len(set(ids)) != len(ids):
        errs.append("theme ids missing or repeated")
    for t in themes:
        if not isinstance(t, dict):
            continue
        tid = t.get("id")
        if not isinstance(tid, str) or not ID.match(tid) or len(tid) > 30:
            errs.append(f"bad theme id {tid!r}")
        if not all(isinstance(t.get(k), str) and t[k].strip() for k in ("name", "description")):
            errs.append(f"{tid}: name or description missing")
        if t.get("area") not in AREAS:
            errs.append(f"{tid}: unknown area {t.get('area')!r}")
        tags = t.get("tags")
        if not isinstance(tags, list) or not 1 <= len(tags) <= 12:
            errs.append(f"{tid}: want 1-12 tags")
            continue
        tag_ids = [g.get("id") if isinstance(g, dict) else None for g in tags]
        if len(set(tag_ids)) != len(tag_ids) or not all(isinstance(g, str) and ID.match(g) for g in tag_ids):
            errs.append(f"{tid}: tag ids bad or repeated")
        if not all(isinstance(g, dict) and isinstance(g.get("name"), str) for g in tags):
            errs.append(f"{tid}: a tag has no name")
    for r in REQUIRED:
        if r not in ids:
            errs.append(f"required theme {r} missing")
    excl = tax.get("excluded_from_candidates")
    if not isinstance(excl, list) or not set(excl) <= set(ids):
        errs.append("excluded_from_candidates must list existing theme ids")
    if not isinstance(tax.get("observations"), list) or not all(isinstance(o, str) for o in tax["observations"]):
        errs.append("observations must be a list of strings")
    if old:
        new_tags = {t["id"]: {g["id"] for g in t["tags"]} for t in themes if isinstance(t, dict) and isinstance(t.get("tags"), list)}
        for t in old["themes"]:
            if t["id"] not in new_tags:
                errs.append(f"revision dropped theme {t['id']}")
            elif not {g["id"] for g in t["tags"]} <= new_tags[t["id"]]:
                errs.append(f"revision dropped tags of {t['id']}")
    return errs


def adopt(path, revise):
    try:
        tax = json.loads(open(path, encoding="utf-8").read())
    except (OSError, ValueError) as e:
        sys.exit(f"bootstrap: proposal unreadable: {e}")
    current = DATA / "taxonomy.json"
    old = json.loads(current.read_text()) if revise else None
    errs = problems(tax, old) if isinstance(tax, dict) else ["not a JSON object"]
    if errs:
        sys.exit("bootstrap: proposal rejected:\n  " + "\n  ".join(errs[:20]))
    if revise and old:
        # The proposal's excluded list replaces the old one only by adding: never un-hide a theme on a model's say-so.
        tax["excluded_from_candidates"] = sorted(set(old["excluded_from_candidates"]) | set(tax["excluded_from_candidates"]))
    if current.exists():
        shutil.copy(current, DATA / f"taxonomy.{date.today()}.json")
    write_json(current, tax)
    areas = defaultdict(list)
    for t in tax["themes"]:
        areas[t["area"]].append(t["id"])
    print(f"bootstrap: taxonomy.json has {len(tax['themes'])} themes", file=sys.stderr)
    for a, ids in sorted(areas.items()):
        print(f"  {a}: {', '.join(ids)}", file=sys.stderr)


if __name__ == "__main__":
    revise = "--revise" in sys.argv
    if sys.argv[1] == "sample":
        sample(revise)
    elif sys.argv[1] == "adopt":
        adopt(sys.argv[2], revise)
    else:
        sys.exit(__doc__)
