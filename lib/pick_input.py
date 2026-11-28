"""Gather what the editor needs into one file, work/pick-input.json, so the model reads a page, not the store."""
import json
import sys
from datetime import UTC, date, datetime, timedelta

from common import DATA, config, hidden_themes, latest_by_id, read_jsonl, write_json
from obsidian import Vault

MAX_CANDIDATES = 150
MAX_QUESTIONS = 200
MAX_HN = 30
HN_MAX_AGE_DAYS = 3  # a story is news while it is on or just off the front page


def day(t):
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d")


def main():
    cfg = config()
    tax = json.loads((DATA / "taxonomy.json").read_text())
    excluded = hidden_themes(tax, cfg)
    not_recommended = set(tax["excluded_from_candidates"]) | excluded
    stats = json.loads((DATA / "theme_stats.json").read_text())
    items = {it["id"]: it for it in read_jsonl(DATA / "items.jsonl")}
    fetched = {i: r for i, r in latest_by_id(read_jsonl(DATA / "fetched.jsonl")).items() if r.get("text")}
    end = datetime.fromisoformat(stats["end"]).timestamp()

    goals = json.loads((DATA / "goals.json").read_text())["goals"]
    goal_ids = {g["id"] for g in goals}
    vault = Vault()
    saved_notes = {}
    for g in goals:
        for note in vault.matches(f"{g['title']} {g['statement']}", dated=True, limit=6):
            saved_notes[note["page"]] = note
    today = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()
    recent_picks = []
    for k in range(1, 8):
        p = DATA / "archive" / f"{today - timedelta(days=k)}.json"
        if p.exists():
            d = json.loads(p.read_text())
            recent_picks += [{"id": x["id"], "title": x["title"], "date": d["date"]}
                             for x in d.get("today", []) + d.get("hn", [])]
    picked = {p["id"] for p in recent_picks}

    cands, hn = [], []
    for s in latest_by_id(read_jsonl(DATA / "scored.jsonl")).values():
        it = items.get(s["id"])
        if not it or it["theme"] in not_recommended or s["substance"] not in ("deep", "solid"):
            continue
        text = next((fetched[i]["text"] for i in it["ids"] if i in fetched), "")
        age_days = (end - it["last"]) / 86400
        goal = s.get("goal") if s.get("goal") in goal_ids else None
        base = {"id": it["id"], "title": it["title"], "url": it["url"], "kind": it["kind"], "theme": it["theme"],
                "tags": it["tags"], "first": day(it["first"]), "last": day(it["last"]),
                "goal": goal, **{k: s.get(k) for k in ("substance", "return", "novelty", "known_page", "finished", "hook")},
                "text": text[:300]}
        if s.get("novelty_source") != "obsidian":
            base.update(novelty="unchecked", known_page=None)
        if it["role"] == "feed":
            # A story the owner has not read, offered only while it is current and not already picked.
            if it["id"] in picked or age_days > HN_MAX_AGE_DAYS:
                continue
            rank = (2 if s["substance"] == "deep" else 1) + (1 if goal else 0) \
                + min(it.get("points", 0), 400) / 150 + min(it.get("comments", 0), 400) / 250 - age_days / 3
            hn.append({**base, "points": int(it.get("points", 0)), "comments": int(it.get("comments", 0)),
                       "hn_url": it.get("hn_url"), "_rank": rank})
            continue
        rank = (2 if s["substance"] == "deep" else 1) + (1 if goal else 0) + (1 if s.get("finished") == "unlikely" else 0) - age_days / 14
        cands.append({**base, "visits": it["visits"], "fg_s": it["fg_s"], "_rank": rank})
    cands.sort(key=lambda c: -c["_rank"])
    hn.sort(key=lambda c: -c["_rank"])
    for c in cands + hn:
        del c["_rank"]

    recent_q = sorted((it for it in items.values() if it["role"] in ("question", "search")
                       and it["theme"] not in excluded and end - it["last"] < 28 * 86400),
                      key=lambda it: -it["last"])[:MAX_QUESTIONS]

    themes = {tid: {"name": s["name"], "trend": s["trend_label"], "ratio": s["trend"], "last_seen": s["last_seen"]}
              for tid, s in stats["themes"].items() if tid not in excluded}
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else DATA / "work" / "pick-input.json"
    write_json(out, {
        "today": str(today), "goals": goals, "themes": themes, "saved_notes": list(saved_notes.values()),
        **({"recent_notes": vault.recent()} if "--goals" in sys.argv[2:] else {}),
        "candidates": cands[:MAX_CANDIDATES],
        "hn": hn[:MAX_HN],
        "questions": [{"id": q["id"], "role": q["role"], "title": q["title"], "theme": q["theme"], "last": day(q["last"]),
                       "visits": q["visits"]} for q in recent_q],
        "recent_picks": recent_picks})
    print(f"pick-input: {min(len(cands), MAX_CANDIDATES)} of {len(cands)} candidates, {min(len(hn), MAX_HN)} of {len(hn)} "
          f"HN stories, {len(recent_q)} questions, {len(recent_picks)} recent picks", file=sys.stderr)


if __name__ == "__main__":
    main()
