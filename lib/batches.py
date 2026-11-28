"""Write work batches for the model steps: unlabelled rows, and unscored candidates.

usage: batches.py label|relabel|score   (prints the batch files written, one per line)

relabel queues the rows whose latest label is low confidence, after the taxonomy has been revised. Batch sizes
come from config.toml [batches]; a local model with a small context or a slow decoder wants smaller ones.
"""
import json
import sys
from datetime import UTC, date, datetime, timedelta

from common import CONTENT, DATA, config, goals_hash, hidden_themes, latest_by_id, read_corpus, read_jsonl
from obsidian import Vault

LABEL_BATCH = 700
SCORE_BATCH = 80
REQUEUE_PER_RUN = 160  # bound paid rescoring for changed goals, migrated notes and unchecked novelty
NOVELTY_RETRY_DAYS = 7
FEED_TITLE_ONLY_POINTS = 150  # a front-page story whose page could not be fetched is still judged on its title
LABEL_HEADER = "id\trole\tkind\tlast_seen\tengagement\thost\ttitle[ ¶ snippet]"


def size(step, default):
    return int(config().get("batches", {}).get(step, default))


def fetched():
    return {i: r for i, r in latest_by_id(read_jsonl(DATA / "fetched.jsonl")).items() if r.get("text") or r.get("author")}


def day(t):
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d")


def latest_labels():
    labels = {}
    if (DATA / "labels.tsv").exists():
        for line in open(DATA / "labels.tsv", encoding="utf-8"):
            f = (line.rstrip("\n").split("\t") + ["", "", ""])[:4]
            labels[f[0]] = f
    return labels


def write_label_batch(rows, path, F=None):
    F = fetched() if F is None else F
    lines = [LABEL_HEADER]
    for c in rows:
        snip = " ¶ " + F[c["id"]]["text"][:160] if c["id"] in F and F[c["id"]].get("text") else ""
        text = (c["title"] + snip).replace("\t", " ").replace("\n", " ")
        lines.append(f"{c['id']}\t{c['role']}\t{c['kind']}\t{day(c['last'])}\t{c['eng']}\t{c['host'] or ''}\t{text}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def label(relabel=False):
    labels = latest_labels()
    if relabel:
        rows = [c for c in read_corpus() if c["id"] in labels and labels[c["id"]][3] == "low"]
    else:
        rows = [c for c in read_corpus() if c["id"] not in labels]
    rows.sort(key=lambda c: c["last"])
    F = fetched()
    n_rows = size("label", LABEL_BATCH)
    files = []
    for n, i in enumerate(range(0, len(rows), n_rows)):
        path = DATA / "work" / f"label-{n:02}.tsv"
        write_label_batch(rows[i:i + n_rows], path, F)
        files.append(path)
    return files


def score_candidates(only=None):
    """Candidates to score: new items worth judging, plus stale scores to redo. With `only`, exactly those items
    (a revision's sample), whatever their state."""
    tax = json.loads((DATA / "taxonomy.json").read_text())
    cfg_excluded = set(tax["excluded_from_candidates"]) | hidden_themes(tax)  # never offered, so never scored
    scored = latest_by_id(read_jsonl(DATA / "scored.jsonl"))
    vault = Vault()
    gh = goals_hash()
    retry_before = str(date.today() - timedelta(days=NOVELTY_RETRY_DAYS))
    # With no notes there is nothing to check novelty against, so an unchecked score is final.
    stale = {i for i, r in scored.items() if r["substance"] in ("deep", "solid")
             and (r.get("goals_hash") != gh
                  or r.get("novelty_source") != "obsidian"
                  or (vault.size and r.get("novelty") == "unchecked" and r.get("scored_on", "") < retry_before))}
    requeued = 0
    F = fetched()
    cands = []
    for it in read_jsonl(DATA / "items.jsonl"):
        if only is not None:
            if it["id"] not in only:
                continue
        elif it["role"] not in ("item", "feed") or it["theme"] in cfg_excluded or it["kind"] not in CONTENT:
            continue
        f = next((F[i] for i in it["ids"] if i in F), None)
        if only is not None:
            pass
        elif it["id"] in scored:
            if it["id"] not in stale or requeued >= REQUEUE_PER_RUN:
                continue
            requeued += 1
        else:
            # A feed story is judged on its text, or on a title when the page could not be fetched and the front
            # page itself made a strong case for it.
            if it["role"] == "feed" and not f and it.get("points", 0) < FEED_TITLE_ONLY_POINTS:
                continue
            if it["role"] == "item" and ((it["eng"] < 3.5 and not f) or (it["kind"] == "x-post" and it["eng"] < 2.5)):
                continue
        c = {k: v for k, v in it.items() if k != "ids"}
        c["note_matches"] = vault.matches(" ".join([it["title"], *it["tags"]]), url=it["url"], limit=3)
        if f:
            c.update(text=(f.get("text") or "")[:1500], words=f.get("words"), author=f.get("author"), pubdate=f.get("date"))
        cands.append(c)
    cands.sort(key=lambda c: -c["eng"])
    return cands


def score():
    cands = score_candidates()
    n_items = size("score", SCORE_BATCH)
    files = []
    for n, i in enumerate(range(0, len(cands), n_items)):
        path = DATA / "work" / f"score-{n:02}.jsonl"
        path.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cands[i:i + n_items]), encoding="utf-8")
        files.append(path)
    return files


if __name__ == "__main__":
    (DATA / "work").mkdir(exist_ok=True)
    for f in {"label": label, "relabel": lambda: label(relabel=True), "score": score}[sys.argv[1]]():
        print(f)
