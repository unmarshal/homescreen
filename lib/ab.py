"""Blind A/B of two models' pages for the same day, and the report that decides a switch.

usage: ab.py make DATE MODEL_X DIGEST_X MODEL_Y DIGEST_Y   build the blind pair into public/ab/
       ab.py report                                         votes, offline agreement and per-model step stats

`make` shuffles the two digests into A and B, builds a page for each, and writes public/ab/DATE.html: links to
both and a form that posts the owner's choice to /ab/vote (lib/serve.py). Which model is A stays in
ab/DATE.json, outside public/, until the vote is in.
"""
import html
import json
import secrets
import statistics
import subprocess
import sys
from collections import defaultdict

from common import DATA, REPO, read_jsonl, write_json

AB = DATA / "ab"
PUB = DATA / "public" / "ab"
CSP = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'"
STYLE = """body{font:16px/1.5 system-ui,sans-serif;max-width:40rem;margin:3rem auto;padding:0 1rem;color:#222;background:#fafaf7}
@media(prefers-color-scheme:dark){body{color:#ddd;background:#16161a}a{color:#9cf}}
a.pick{display:inline-block;margin:0 1rem 1rem 0;padding:.6rem 1.2rem;border:1px solid currentColor;border-radius:6px}
label{display:block;margin:.3rem 0}textarea{width:100%;min-height:5rem}button{margin-top:1rem;padding:.5rem 1.5rem}
td,th{padding:.2rem .8rem;text-align:left}"""


def page(title, body):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
            f"<title>{html.escape(title)}</title><style>{STYLE}</style></head><body>{body}</body></html>")


def make(day, mx, dx, my, dy):
    pair = [(mx, dx), (my, dy)]
    if secrets.randbelow(2):
        pair.reverse()
    AB.mkdir(exist_ok=True)
    PUB.mkdir(parents=True, exist_ok=True)
    for side, (_, digest) in zip("ab", pair):
        subprocess.run([sys.executable, str(REPO / "lib" / "build_home.py"), digest, str(PUB / f"{day}-{side}.html")],
                       check=True)
    write_json(AB / f"{day}.json", {"date": day, "a": pair[0][0], "b": pair[1][0]})
    d = html.escape(day)
    (PUB / f"{day}.html").write_text(page(f"A/B {day}", f"""<h1>Which page is better? {d}</h1>
<p>Both pages come from the same candidates. Read both, then choose the one you would rather get each morning.</p>
<p><a class="pick" href="{d}-a.html">Page A</a><a class="pick" href="{d}-b.html">Page B</a></p>
<form method="post" action="/ab/vote"><input type="hidden" name="date" value="{d}">
<label><input type="radio" name="choice" value="a" required> A is better</label>
<label><input type="radio" name="choice" value="b"> B is better</label>
<label><input type="radio" name="choice" value="same"> No real difference</label>
<p><textarea name="note" maxlength="500" placeholder="Why (optional)"></textarea></p>
<button>Vote</button></form>"""), encoding="utf-8")
    index()
    print(f"ab: {PUB / (day + '.html')}", file=sys.stderr)


def index():
    voted = {v["date"] for v in read_jsonl(AB / "votes.jsonl")}
    days = sorted((p.stem for p in AB.glob("????-??-??.json")), reverse=True)
    rows = "".join(f'<li><a href="{html.escape(x)}.html">{html.escape(x)}</a>{" (voted)" if x in voted else ""}</li>'
                   for x in days)
    (PUB / "index.html").write_text(page("A/B", f"<h1>A/B days</h1><ul>{rows}</ul>"), encoding="utf-8")


def record_vote(day, choice, note):
    """Called by serve.py. Returns the reveal (which model was which), or None for an unknown day."""
    pair_file = AB / f"{day}.json"
    if not pair_file.exists():
        return None
    pair = json.loads(pair_file.read_text())
    winner = pair[choice] if choice in ("a", "b") else "same"
    with open(AB / "votes.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": day, "choice": choice, "winner": winner, "a": pair["a"], "b": pair["b"],
                            "note": note}, ensure_ascii=False) + "\n")
    index()
    return pair, winner


def report():
    votes = {v["date"]: v for v in read_jsonl(AB / "votes.jsonl")}  # a later vote for a day replaces the earlier
    tally = defaultdict(int)
    for v in votes.values():
        tally[v["winner"]] += 1
    print(f"blind votes over {len(votes)} days: " + (", ".join(f"{k} {n}" for k, n in sorted(tally.items())) or "none"))
    for v in sorted(votes.values(), key=lambda v: v["date"]):
        if v.get("note"):
            print(f"  {v['date']} {v['winner']}: {v['note']}")
    print()
    for p in sorted((DATA / "revisions").glob("*/report.json")):
        r = json.loads(p.read_text())
        print(f"revision {p.parent.name}: {r.get('summary', '')}")
    print()
    calls = defaultdict(list)
    for r in read_jsonl(DATA / "logs" / "models.jsonl"):
        calls[(r["step"], r["model"])].append(r)
    print(f"{'step':8} {'model':16} {'calls':>5} {'ok':>5} {'median s':>9} {'cost $':>8}")
    for (step, model), rs in sorted(calls.items()):
        ok = sum(r["ok"] for r in rs)
        secs = statistics.median(r["seconds"] for r in rs)
        cost = sum(r.get("cost_usd") or 0 for r in rs)
        print(f"{step:8} {model:16} {len(rs):5} {ok:5} {secs:9.0f} {cost:8.2f}")


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(*sys.argv[2:7])
    elif sys.argv[1] == "report":
        report()
    else:
        sys.exit(__doc__)
