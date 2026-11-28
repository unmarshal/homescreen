"""Validate a goals suggestion and adopt it unless the owner has set goals. usage: adopt_goals.py SUGGESTED.json

The suggestion is always kept in goals.suggested.json. It replaces goals.json only when no current goal has
"source": "user" and 3 to 10 suggestions are well formed.
"""
import json
import sys

from common import DATA, write_json


def well_formed(g):
    return (isinstance(g, dict) and all(isinstance(g.get(k), str) and g[k] for k in ("id", "title", "statement"))
            and isinstance(g.get("themes", []), list) and all(isinstance(t, str) for t in g.get("themes", []))
            and isinstance(g.get("evidence", []), list) and all(isinstance(e, str) for e in g.get("evidence", []))
            and g.get("confidence", "moderate") in ("high", "moderate", "low"))


def main():
    try:
        s = json.loads(open(sys.argv[1], encoding="utf-8").read())
        suggested = [g for g in s["goals"] if well_formed(g)]
    except (OSError, ValueError, KeyError, TypeError) as e:
        sys.exit(f"goals: suggestion unreadable: {e}")
    write_json(DATA / "goals.suggested.json", s)
    current = json.loads((DATA / "goals.json").read_text())["goals"]
    if any(g.get("source") == "user" for g in current):
        print("goals: you have set goals; suggestions kept in goals.suggested.json", file=sys.stderr)
        return
    if not 3 <= len(suggested) <= 10 or len({g["id"] for g in suggested}) != len(suggested):
        sys.exit(f"goals: {len(suggested)} usable suggestions; goals unchanged")
    for g in suggested:
        g["source"] = "inferred"
        g.setdefault("themes", []), g.setdefault("evidence", []), g.setdefault("confidence", "moderate")
    write_json(DATA / "goals.json", {"goals": suggested})
    print(f"goals: adopted {len(suggested)} suggested goals", file=sys.stderr)


if __name__ == "__main__":
    main()
