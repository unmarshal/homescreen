"""List the taxonomy's themes: area, id, name, how many rows carry each, and whether the page hides it.

usage: themes.py   (bin/homescreen themes)

The ids are what page.excluded_themes takes; the areas are what page.excluded_areas takes.
"""
import json
import sys
from collections import Counter

from common import AREAS, DATA, config, hidden_themes


def main():
    path = DATA / "taxonomy.json"
    if not path.exists():
        sys.exit("no taxonomy.json yet: run `homescreen bootstrap`")
    tax = json.loads(path.read_text(encoding="utf-8"))
    cfg = config()
    hidden = hidden_themes(tax, cfg)
    by_area = set(cfg.get("page", {}).get("excluded_areas", []))
    never = set(tax.get("excluded_from_candidates", []))
    rows = Counter()
    if (DATA / "labels.tsv").exists():
        latest = {}
        for line in open(DATA / "labels.tsv", encoding="utf-8"):
            f = line.rstrip("\n").split("\t")
            if len(f) > 1:
                latest[f[0]] = f[1]
        rows = Counter(latest.values())
    total = sum(rows.values()) or 1
    order = {a: n for n, a in enumerate(AREAS)}
    print(f"{'area':15} {'id':30} {'rows':>6}  {'share':>5}  name")
    for t in sorted(tax["themes"], key=lambda t: (order.get(t.get("area"), 99), -rows[t["id"]])):
        if t["id"] in hidden:
            mark = "area" if t.get("area") in by_area else "id"
            status = f"hidden ({mark})"
        elif t["id"] in never:
            status = "not recommended"
        else:
            status = ""
        print(f"{t.get('area', '?'):15} {t['id']:30} {rows[t['id']]:6}  {100 * rows[t['id']] / total:4.1f}%  "
              f"{t['name']}{'  · ' + status if status else ''}")
    print("\nhidden: page.excluded_areas (whole areas) and page.excluded_themes (ids) in config.toml; "
          "not recommended: excluded_from_candidates in taxonomy.json")


if __name__ == "__main__":
    main()
