"""Revisions: run one model step on the same frozen inputs with other models, and compare the outputs.

usage: revise.py label|score MODEL... [--sample N]   sample of rows or items already labelled or scored
       revise.py pick MODEL...                       today's work/pick-input.json, editor then reviewer

Nothing here touches the store or the page. Each run lives in revisions/<date>-<step>/: inputs/ is built once
and reused, so a model added later sees exactly what the others saw; <model>/ is that model's sandbox and
output. report.json compares every model with the others and, for label and score, with the live store (what
the production model wrote when the row first came in). Agreement between two runs of the same model is the
noise floor: run the baseline twice (sonnet and sonnet#2) to see it.
"""
import json
import random
import shutil
import subprocess
import sys
from collections import Counter
from datetime import date
from itertools import combinations

from common import DATA, REPO, config, latest_by_id, read_corpus, read_jsonl, write_json
import batches
import merge

FIELDS = ("substance", "return", "goal", "novelty", "finished")


def run(step, model, box, out, variables, budget):
    """MODEL may carry a '#n' suffix to repeat a model; the suffix is dropped when calling it."""
    r = subprocess.run([sys.executable, str(REPO / "lib" / "llm.py"), step, model.split("#")[0], str(budget), out,
                        *variables], cwd=box)
    return r.returncode == 0 and (box / out).exists()


def fresh_box(rev, model):
    box = rev / model
    if box.exists():
        shutil.rmtree(box)
    shutil.copytree(rev / "inputs", box)
    return box


def build_inputs(step, rev, sample):
    inputs = rev / "inputs"
    if inputs.exists():
        return
    (inputs / "work").mkdir(parents=True)
    rng = random.Random(str(date.today()))
    if step == "label":
        labelled = {line.split("\t", 1)[0] for line in open(DATA / "labels.tsv", encoding="utf-8")}
        rows = [c for c in read_corpus() if c["id"] in labelled]
        rng.shuffle(rows)
        shutil.copy(DATA / "taxonomy.json", inputs / "taxonomy.json")
        batches.write_label_batch(rows[:sample], inputs / "work" / "batch.tsv")
    elif step == "score":
        scored = latest_by_id(read_jsonl(DATA / "scored.jsonl"))
        ids = [i for i in scored]
        rng.shuffle(ids)
        shutil.copy(DATA / "goals.json", inputs / "goals.json")
        cands = batches.score_candidates(only=set(ids[:sample]))
        (inputs / "work" / "batch.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cands),
                                                    encoding="utf-8")
    else:
        # Built fresh, not copied from work/: that file is whatever the last pick left, possibly an older format.
        subprocess.run([sys.executable, str(REPO / "lib" / "pick_input.py"), str(date.today()),
                        "--out", str(inputs / "work" / "pick-input.json")], check=True)


def labels_of(path, batch):
    try:
        return merge.parse_label(batch, path)
    except merge.Rejected:
        return None


def scores_of(path, batch):
    try:
        return merge.parse_score(batch, path)
    except merge.Rejected:
        return None


def agreement(a, b, key):
    common = [i for i in a if i in b]
    if not common:
        return None
    return round(sum(key(a[i]) == key(b[i]) for i in common) / len(common), 3)


def compare_label(rev, models):
    batch = rev / "inputs" / "work" / "batch.tsv"
    live = {}
    for line in open(DATA / "labels.tsv", encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        live[f[0]] = (f[1], f[2], f[3] if len(f) > 3 else "high")
    want = [line.split("\t", 1)[0] for line in batch.read_text().splitlines()[1:]]
    out = {"live": {i: live[i] for i in want if i in live}}
    for m in models:
        out[m] = labels_of(rev / m / "work" / "batch.out.tsv", batch) or {}
    theme = lambda v: v[0]  # noqa: E731
    pairs = {f"{a} vs {b}": agreement(out[a], out[b], theme) for a, b in combinations(out, 2)}
    valid = {m: f"{len(out[m])}/{len(want)}" for m in models}
    lows = {m: sum(v[2] == "low" for v in out[m].values()) for m in models}
    return {"rows": len(want), "valid": valid, "low_confidence": lows, "theme_agreement": pairs,
            "summary": f"label on {len(want)} rows; theme agreement " + ", ".join(f"{k} {v}" for k, v in pairs.items())}


def compare_score(rev, models):
    batch = rev / "inputs" / "work" / "batch.jsonl"
    want = [r["id"] for r in read_jsonl(batch)]
    live = latest_by_id(read_jsonl(DATA / "scored.jsonl"))
    out = {"live": {i: live[i] for i in want if i in live}}
    for m in models:
        out[m] = scores_of(rev / m / "work" / "batch.out.jsonl", batch) or {}
    report = {"items": len(want), "valid": {m: f"{len(out[m])}/{len(want)}" for m in models}, "agreement": {},
              "substance": {}}
    for a, b in combinations(out, 2):
        report["agreement"][f"{a} vs {b}"] = {f: agreement(out[a], out[b], lambda r, f=f: r.get(f)) for f in FIELDS}
    for m in out:
        report["substance"][m] = dict(Counter(r["substance"] for r in out[m].values()))
    s = ", ".join(f"{k} substance {v['substance']} goal {v['goal']}" for k, v in report["agreement"].items())
    report["summary"] = f"score on {len(want)} items; {s}"
    return report


def compare_pick(rev, models):
    report = {"models": {}}
    picks = {}
    for m in models:
        final = rev / m / "final.json"
        ok = final.exists()
        d = json.loads(final.read_text()) if ok else {}
        picks[m] = ({x["id"] for x in d.get("today", [])}, {x["id"] for x in d.get("hn", [])})
        report["models"][m] = {"valid": ok, "today": len(picks[m][0]), "hn": len(picks[m][1])}
    report["overlap"] = {f"{a} vs {b}": {"today": len(picks[a][0] & picks[b][0]), "hn": len(picks[a][1] & picks[b][1])}
                         for a, b in combinations(models, 2)}
    report["summary"] = "pick; " + ", ".join(f"{m} {'valid' if v['valid'] else 'INVALID'}"
                                             for m, v in report["models"].items())
    return report


def check_digest(path, rev):
    return subprocess.run([sys.executable, str(REPO / "lib" / "check_digest.py"), str(date.today()), str(path),
                           str(rev / "inputs" / "work" / "pick-input.json"), "--resolve-picks"]).returncode == 0


def main():
    args = sys.argv[1:]
    sample = 200
    if "--sample" in args:
        k = args.index("--sample")
        sample = int(args[k + 1])
        del args[k:k + 2]
    step, models = args[0], args[1:]
    if step not in ("label", "score", "pick") or not models:
        sys.exit(__doc__)
    rev = DATA / "revisions" / f"{date.today()}-{step}"
    build_inputs(step, rev, sample)
    picks = str(config()["page"]["picks_per_day"])
    for m in models:
        box = fresh_box(rev, m)
        print(f"revise: {step} with {m}", file=sys.stderr)
        if step == "label":
            run("label", m, box, "work/batch.out.tsv", ["BATCH=work/batch.tsv", "OUT=work/batch.out.tsv"], 3)
        elif step == "score":
            run("score", m, box, "work/batch.out.jsonl", ["BATCH=work/batch.jsonl", "OUT=work/batch.out.jsonl"], 3)
        else:
            # As in production: the editor gets a second try, in a fresh sandbox, when its digest fails the check.
            ok = False
            for attempt in range(2):
                box = fresh_box(rev, m) if attempt else box
                if run("pick", m, box, "digest.json", [f"TODAY={date.today()}", f"PICKS={picks}"], 5) \
                        and check_digest(box / "digest.json", rev):
                    ok = True
                    break
            if ok:
                shutil.copy(box / "digest.json", box / "final.json")
                review = rev / f"{m}.review"
                if review.exists():
                    shutil.rmtree(review)
                shutil.copytree(rev / "inputs", review)
                shutil.copy(box / "digest.json", review / "digest.json")
                if run("review", m, review, "digest.json", [f"TODAY={date.today()}", f"PICKS={picks}"], 3) \
                        and check_digest(review / "digest.json", rev):
                    shutil.copy(review / "digest.json", box / "final.json")
    everything = sorted(p.name for p in rev.iterdir() if p.is_dir() and p.name != "inputs" and not p.name.endswith(".review"))
    report = {"label": compare_label, "score": compare_score, "pick": compare_pick}[step](rev, everything)
    write_json(rev / "report.json", report)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
