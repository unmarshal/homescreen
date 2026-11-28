"""Exit non-zero unless digest.json is today's, has every field the page reads, and links only to candidates.

usage: check_digest.py TODAY [DIGEST [PICK_INPUT]]   (defaults: digest.json and work/pick-input.json in $HOMESCREEN_DATA)
"""
import json
import sys
from datetime import date
from urllib.parse import urlsplit

from common import DATA, config

STR, INT, DAY, GOAL = "str", "int", "day", "goal"
FIELDS = {
    "today": {"id": STR, "title": STR, "url": STR, "kind": STR, "goal": GOAL, "return": STR, "minutes": INT, "why_now": STR},
    "shelf": {"id": STR, "title": STR, "url": STR, "kind": STR, "return": STR, "minutes": INT, "hook": STR},
    "hn": {"id": STR, "title": STR, "url": STR, "kind": STR, "goal": GOAL, "return": STR, "minutes": INT, "hook": STR,
           "points": INT, "comments": INT, "hn_url": STR},
    "unfinished": {"id": STR, "title": STR, "url": STR, "kind": STR, "minutes_left": INT, "hook": STR},
    "from_saved": {"page": STR, "title": STR, "saved": DAY, "goal": GOAL, "why_now": STR},
    "open_questions": {"question": STR, "last": DAY, "theme": STR, "next_step": STR},
    "watch": {"topic": STR, "why": STR},
}


def main():
    today = sys.argv[1]
    path = sys.argv[2] if len(sys.argv) > 2 else DATA / "digest.json"
    try:
        d = json.loads(open(path, encoding="utf-8").read())
    except (OSError, ValueError) as e:
        sys.exit(f"check: digest unreadable: {e}")
    goals = {g["id"] for g in json.loads((DATA / "goals.json").read_text())["goals"]}
    problems = []

    def check(section, entry, spec):
        if not isinstance(entry, dict):
            problems.append(f"{section}: an entry is not an object")
            return
        for k, t in spec.items():
            v = entry.get(k)
            ok = {STR: isinstance(v, str), INT: isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 1000,
                  GOAL: v is None or isinstance(v, str) and v in goals}.get(t)
            if t == DAY:
                try:
                    date.fromisoformat(v)
                    ok = True
                except (TypeError, ValueError):
                    ok = False
            if not ok:
                problems.append(f"{section}: {k}={v!r} is not a valid {t}")

    if d.get("date") != today:
        problems.append(f"date is {d.get('date')!r}, not {today}")
    for section in ("today", "shelves", "unfinished", "from_saved", "open_questions", "watch", "fading", "hn"):
        if not isinstance(d.get(section), list):
            problems.append(f"{section} missing")
    if problems:
        sys.exit("check: " + "; ".join(problems))
    for e in d["today"]:
        check("today", e, FIELDS["today"])
    for e in d["hn"]:
        check("hn", e, FIELDS["hn"])
    for s in d["shelves"]:
        if not isinstance(s, dict) or not isinstance(s.get("items"), list):
            problems.append("shelves: a shelf without an items list")
            continue
        if s.get("goal") not in goals:
            problems.append(f"shelf goal {s.get('goal')!r} unknown")
        for e in s["items"]:
            check("shelf", e, FIELDS["shelf"])
    for sec in ("unfinished", "from_saved", "open_questions", "watch"):
        for e in d[sec]:
            check(sec, e, FIELDS[sec])
    if not all(isinstance(x, str) for x in d["fading"]):
        problems.append("fading: not all lines are text")

    # The pick input the digest was written from; a revision passes its frozen copy.
    pi = json.loads(open(sys.argv[3] if len(sys.argv) > 3 else DATA / "work" / "pick-input.json", encoding="utf-8").read())
    notes = {n["page"]: n for n in pi.get("saved_notes", [])}
    for entry in d["from_saved"]:
        if isinstance(entry, dict) and isinstance(entry.get("page"), str):
            note = notes.get(entry["page"])
            if not note or any(entry.get(k) != note[k] for k in ("title", "saved", "url")):
                problems.append("from_saved: note does not match the Obsidian input")
    by_id = {c["id"]: c for c in pi["candidates"] + pi.get("hn", [])}

    def same_page(a, b):
        # The editor may strip a query string (tracking or personal tokens); the page must stay the same.
        pa, pb = urlsplit(a or ""), urlsplit(b or "")
        return (pa.netloc, pa.path) == (pb.netloc, pb.path) and (pa.query == pb.query or not pa.query)

    picks = d["today"] + [i for s in d["shelves"] for i in s["items"]] + d["unfinished"] + d["hn"]
    bad = [p.get("title") for p in picks if isinstance(p, dict)
           and (p.get("id") not in by_id or not same_page(p.get("url"), by_id[p["id"]]["url"]))]
    if bad:
        problems.append(f"picks not among the candidates: {bad[:5]}")
    want = config()["page"]["picks_per_day"]
    if not 1 <= len(d["today"]) <= want:
        problems.append(f"{len(d['today'])} picks for today, expected 1 to {want}")
    if problems:
        sys.exit("check: " + "; ".join(problems[:8]))
    print(f"check: digest ok, {len(d['today'])} picks", file=sys.stderr)


if __name__ == "__main__":
    main()
