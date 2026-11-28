"""Check a model step's output against its batch and fold it into the store. Exits non-zero on a bad output.

usage: merge.py label <batch.tsv> <out.tsv> | score <batch.jsonl> <out.jsonl>

parse_label and parse_score do the checking alone, for revisions that compare models without touching the store.
"""
import json
import sys
from datetime import date

from common import DATA, goals_hash, read_jsonl

RETURN = {"read", "watch", "try", "reference", "follow", "none"}
SUBSTANCE = {"deep", "solid", "thin", "ephemeral"}


class Rejected(Exception):
    pass


def label_ids(batch):
    return [line.split("\t", 1)[0] for line in open(batch, encoding="utf-8").read().splitlines()[1:]]


def parse_label(batch, out):
    """{row id: (theme, tags, confidence)} for the batch's rows, or Rejected if too many are missing."""
    tax = json.loads((DATA / "taxonomy.json").read_text())
    tags = {t["id"]: {g["id"] for g in t["tags"]} for t in tax["themes"]}
    want = label_ids(batch)
    wanted = set(want)
    got = {}
    for line in open(out, encoding="utf-8").read().splitlines():
        f = (line.split("\t") + ["", "", ""])[:4]
        if f[0] not in wanted or f[0] in got or f[1] not in tags:
            continue
        got[f[0]] = (f[1], ",".join(t for t in f[2].split(",") if t in tags[f[1]]), "low" if f[3] == "low" else "high")
    missing = len(want) - len(got)
    if missing > max(5, len(want) // 50):
        raise Rejected(f"{out}: {missing} of {len(want)} rows missing or with unknown themes")
    return got


def parse_score(batch, out):
    """{item id: score row} for the batch's items, or Rejected if under 90% came back well formed."""
    goals = {g["id"] for g in json.loads((DATA / "goals.json").read_text())["goals"]}
    want = {r["id"]: [n["page"] for n in r.get("note_matches", [])] for r in read_jsonl(batch)}
    gh = goals_hash()
    rows = {}
    for r in read_jsonl(out):
        if r.get("id") in want and r.get("substance") in SUBSTANCE and r.get("return") in RETURN:
            if r.get("goal") not in goals:
                r["goal"] = None
            if r.get("novelty") not in ("new", "known", "unchecked"):
                r["novelty"] = "unchecked"
            if r["novelty"] == "known" and r.get("known_page") not in want[r["id"]]:
                r["novelty"] = "unchecked"
            if r["novelty"] != "known":
                r["known_page"] = None
            r["novelty_source"] = "obsidian"
            r["goals_hash"] = gh
            r["scored_on"] = str(date.today())
            rows[r["id"]] = r
    if len(rows) < len(want) * 0.9:
        raise Rejected(f"{out}: only {len(rows)} of {len(want)} candidates scored")
    return rows


def label(batch, out):
    got = parse_label(batch, out)
    want = label_ids(batch)
    with open(DATA / "labels.tsv", "a", encoding="utf-8") as f:
        for i in want:
            if i in got:
                f.write("\t".join((i,) + got[i]) + "\n")
    print(f"merge: {len(got)} labels ({len(want) - len(got)} left for next run)", file=sys.stderr)


def score(batch, out):
    rows = parse_score(batch, out)
    with open(DATA / "scored.jsonl", "a", encoding="utf-8") as f:
        for r in rows.values():
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"merge: {len(rows)} scores", file=sys.stderr)


if __name__ == "__main__":
    try:
        {"label": label, "score": score}[sys.argv[1]](sys.argv[2], sys.argv[3])
    except Rejected as e:
        print(f"merge: {e}", file=sys.stderr)
        sys.exit(1)
