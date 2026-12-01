"""Validate a digest, optionally filling in candidate metadata in a model draft."""
import argparse
import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from common import DATA, config, write_json

STR, INT, COUNT, DAY, GOAL = "str", "int", "count", "day", "goal"
FIELDS = {
    "today": {"id": STR, "title": STR, "url": STR, "kind": STR, "goal": GOAL, "return": STR, "minutes": INT, "why_now": STR},
    "shelf": {"id": STR, "title": STR, "url": STR, "kind": STR, "return": STR, "minutes": INT, "hook": STR},
    "hn": {"id": STR, "title": STR, "url": STR, "kind": STR, "goal": GOAL, "return": STR, "minutes": INT, "hook": STR,
           "points": COUNT, "comments": COUNT, "hn_url": STR},
    "unfinished": {"id": STR, "title": STR, "url": STR, "kind": STR, "minutes_left": INT, "hook": STR},
    "from_saved": {"page": STR, "title": STR, "saved": DAY, "goal": GOAL, "why_now": STR},
    "open_questions": {"question": STR, "last": DAY, "theme": STR, "next_step": STR},
    "watch": {"topic": STR, "why": STR},
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("today")
    parser.add_argument("digest", type=Path, nargs="?", default=DATA / "digest.json")
    parser.add_argument("pick_input", type=Path, nargs="?", default=DATA / "work" / "pick-input.json")
    parser.add_argument("--resolve-picks", action="store_true", help="fill in metadata and save the validated draft")
    args = parser.parse_args()
    try:
        d = json.loads(args.digest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"check: digest unreadable: {e}")
    if not isinstance(d, dict):
        sys.exit("check: digest is not an object")
    goals = {g["id"] for g in json.loads((DATA / "goals.json").read_text())["goals"]}
    problems = []

    def check(section, entry, spec):
        if not isinstance(entry, dict):
            problems.append(f"{section}: an entry is not an object")
            return
        for k, t in spec.items():
            v = entry.get(k)
            ok = {STR: isinstance(v, str), INT: type(v) is int and 0 <= v < 1000,
                  COUNT: type(v) is int and v >= 0,
                  GOAL: v is None or isinstance(v, str) and v in goals}.get(t)
            if t == DAY:
                try:
                    date.fromisoformat(v)
                    ok = True
                except (TypeError, ValueError):
                    ok = False
            if not ok:
                problems.append(f"{section}: {k}={v!r} is not a valid {t}")

    if d.get("date") != args.today:
        problems.append(f"date is {d.get('date')!r}, not {args.today}")
    for section in ("today", "shelves", "unfinished", "from_saved", "open_questions", "watch", "fading", "hn"):
        if not isinstance(d.get(section), list):
            problems.append(f"{section} missing")
    if problems:
        sys.exit("check: " + "; ".join(problems))

    # Use the input the digest was written from; revisions pass their frozen copy.
    pi = json.loads(args.pick_input.read_text(encoding="utf-8"))
    candidates = {c["id"]: c for c in pi["candidates"]}
    hn = {c["id"]: c for c in pi.get("hn", [])}

    def check_pick(section, entry):
        if isinstance(entry, dict) and isinstance(entry.get("id"), str):
            source = hn if section == "hn" else candidates
            candidate = source.get(entry["id"])
            if candidate is None:
                problems.append(f"{section}: unknown candidate ID {entry['id']!r}")
            elif args.resolve_picks:
                keys = ("title", "url", "kind")
                if section == "today":
                    keys += ("theme",)
                if section == "hn":
                    keys += ("points", "comments", "hn_url")
                entry.update((key, candidate[key]) for key in keys)
            elif isinstance(entry.get("url"), str) and not same_page(entry["url"], candidate["url"]):
                problems.append(f"{section}: URL does not match candidate {entry['id']!r}")
        check(section, entry, FIELDS[section])

    for section in ("today", "hn", "unfinished"):
        for e in d[section]:
            check_pick(section, e)
    for s in d["shelves"]:
        if not isinstance(s, dict) or not isinstance(s.get("items"), list):
            problems.append("shelves: a shelf without an items list")
            continue
        if not isinstance(s.get("goal"), str) or s["goal"] not in goals:
            problems.append(f"shelf goal {s.get('goal')!r} unknown")
        for e in s["items"]:
            check_pick("shelf", e)
    for sec in ("from_saved", "open_questions", "watch"):
        for e in d[sec]:
            check(sec, e, FIELDS[sec])
    if not all(isinstance(x, str) for x in d["fading"]):
        problems.append("fading: not all lines are text")

    notes = {n["page"]: n for n in pi.get("saved_notes", [])}
    for entry in d["from_saved"]:
        if isinstance(entry, dict) and isinstance(entry.get("page"), str):
            note = notes.get(entry["page"])
            if not note or any(entry.get(k) != note[k] for k in ("title", "saved", "url")):
                problems.append("from_saved: note does not match the Obsidian input")
    want = config()["page"]["picks_per_day"]
    if not 1 <= len(d["today"]) <= want:
        problems.append(f"{len(d['today'])} picks for today, expected 1 to {want}")
    if problems:
        sys.exit("check: " + "; ".join(problems[:8]))
    if args.resolve_picks:
        write_json(args.digest, d)
    print(f"check: digest ok, {len(d['today'])} picks", file=sys.stderr)


def same_page(a, b):
    # Older digests may have omitted the candidate's query string.
    try:
        pa, pb = urlsplit(a), urlsplit(b)
    except ValueError:
        return False
    return (pa.netloc, pa.path) == (pb.netloc, pb.path) and (pa.query == pb.query or not pa.query)


if __name__ == "__main__":
    main()
