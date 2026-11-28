---
name: homescreen-taxonomy
description: Build or revise homescreen's theme taxonomy (taxonomy.json) - bootstrap it from a new owner's history, review the themes with the owner, label everything, or revise it when rows pile up with low-confidence labels. Use when setting up homescreen, or when the owner says the themes are wrong, missing an interest, or too coarse.
---

# Themes for homescreen

`taxonomy.json` is the list of interests every row is labelled with. The page's trends, its hidden themes and the
editor's choices all read from it. It's specific to its owner, so it is proposed from their own history and then
corrected by them.

## Bootstrap (a new owner, no taxonomy.json)

1. Run `bin/homescreen bootstrap`. It samples about 1,500 rows: the owner's questions and searches first, then
   engaged pages, at most a few per host, deduplicated by title. One model step proposes 15 to 35 themes. The
   proposal is rejected unless it has `noise`, `shopping`, `household-finance`, `health-habits` and `family-home`,
   because the page hides those by default. On success it becomes `taxonomy.json`. The step uses `models.pick`
   unless `models.bootstrap` is set.
2. Review it with the owner. Show each area's themes with one-line descriptions, and ask:
   - Is anything missing that they spend real time on? Add a theme for it.
   - Are two themes really one interest, or is one theme two? Merge or split.
   - Which themes should never appear on the page? `bin/homescreen themes` shows what is hidden now. Hide a whole
     area with `page.excluded_areas` in `config.toml` (the default hides `noise`, `shopping` and `life-admin`), or
     single themes by id with `page.excluded_themes`. Check that each theme in a hidden area belongs there. Their own
     work goes in `excluded_from_candidates` in `taxonomy.json`: it is used to see what they're doing, and never
     recommended.
   Edit `taxonomy.json` by hand, keeping its shape. Theme and tag ids are lowercase words joined by hyphens, and
   they're permanent once labels use them. Check the edit with
   `python3 lib/bootstrap.py adopt "$HOMESCREEN_DATA/taxonomy.json"`.
3. Label everything with `bin/homescreen label`. A batch is 700 rows (`[batches] label`), so 8,000 rows is about 12
   model calls; on Sonnet that's a few dollars and under half an hour. A batch that fails validation is retried on
   the next run. Then `python3 lib/consolidate.py` gives the weekly trends.
4. Sanity check: `cut -f2 "$HOMESCREEN_DATA/labels.tsv" | sort | uniq -c | sort -rn`. `noise` is often the largest
   theme. Show the owner the rest. A theme holding under about 0.5% of rows should probably be merged.

## Revise (the taxonomy no longer fits)

Rows the labeller wasn't sure about are marked `low` in `labels.tsv`. When the owner takes up something new, they
pile up. Count them with `awk -F'\t' '$4 == "low"' "$HOMESCREEN_DATA/labels.tsv" | wc -l`.

1. Run `bin/homescreen bootstrap --revise`. The sample is the low-confidence rows. The model may sharpen
   descriptions and add tags and themes, but `adopt` rejects any proposal that drops or renames an existing theme
   or tag id. The old file is kept as `taxonomy.<date>.json`.
2. Review only what changed: run `diff` on the old and new files, then go through it with the owner.
3. Run `bin/homescreen relabel` to relabel the low-confidence rows against the new taxonomy (the latest label for a
   row wins), then `python3 lib/consolidate.py`.

Renaming or deleting a theme for real breaks the ids in `labels.tsv`, `scored.jsonl` and the archives. That's a
migration (AGENTS.md, "Ids are stable across runs"), not a revision. Ask the owner before you start one.
