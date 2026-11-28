---
name: homescreen
description: The owner's daily homescreen of what is worth going back to, built from their browser history, Hacker News' front page, goals and saved notes. Use when the owner asks to run, rebuild, inspect or tune their homescreen, to set or change their learning goals, to change what it shows or hides, or why something was picked.
---

# homescreen

A daily page that answers "what should I go back to?" from the owner's own browsing. The code is in this
skill's directory (the repo); the data lives in `$HOMESCREEN_DATA` (default `~/.local/share/homescreen`) and
never goes in the repo.

## How a day runs

`bin/homescreen daily`, from cron or a systemd timer (Linux) or launchd (macOS) at 06:30. The History file is copied from `history.local_path`, or a Mac has pushed
it at 06:00. When `notes.repo` is configured, the driver fetches its default branch into
`$HOMESCREEN_DATA/cache/notes.git` and pins that commit for the run. Standalone `score`, `goals` and `pick`
also fetch first. A failed fetch stops the run before any model call.

1. **ingest**: History file to `corpus.jsonl`, one row per page, AI-chat question or search, with stable ids.
   Private hosts (`config.toml`) are dropped here and never read again. Readable text is fetched for engaged pages,
   skipping invite, login and token links.
2. **hn**: Hacker News' front page to `hn.jsonl`, one row per story above `hn.min_points` (no model, no cost). Those
   stories are labelled and scored like pages and offered in their own section, "From Hacker News"; they never count
   towards the interest map. A story the owner already visited is never offered.
3. **label**: new rows get a theme and tags from `taxonomy.json` (model step, `prompts/label.md`), then
   `consolidate` folds rows into items and weekly theme trends.
4. **score**: new candidates are judged deep / solid / thin / ephemeral, matched to a goal, checked against the
   owner's notes for novelty (`prompts/score.md`; the closest notes come in the batch).
5. **goals** (Mondays): suggest goals (`prompts/goals.md`). They replace the goals only while none came from the owner.
6. **pick**: `pick_input` gathers the best candidates, the day's HN stories, goals, trends, recent questions and the
   last week's picks; the editor writes `digest.json` (`prompts/pick.md`), a reviewer checks and fixes it
   (`prompts/review.md`). A digest that fails `check_digest` is not published.
7. **build** and **publish**: `home.html`, one self-contained file with no outside requests (its only script is
   pinned by hash), copied to `public/index.html`; the digest is archived in `archive/`.
   `bin/homescreen install-serve` serves `public/` on the home network only, at `publish.lan_address` and
   `publish.lan_port` (default 8092). `publish.target` is `local` or `lan`; both publish the same way.

Each model step runs in a fresh sandbox (`$HOMESCREEN_DATA/sandbox/<step>`) holding copies of only its inputs.
`lib/llm.py` pastes them into the prompt and saves the reply as the step's one output file; the model has no tools.
The model is named per step in `[models]`: a Claude alias, or an `[endpoints]` server such as a local model. Every
call is logged to `logs/models.jsonl`. The driver validates the output (`merge.py`, `check_digest.py`)
before anything reaches the store or the page. A label or score batch that fails is retried on the next run; a goals
step that fails waits for next Monday or `bin/homescreen goals`. A digest that is not today's, or whose picks are not
scored candidates, is never published, and the page keeps the last valid one. If the page did not update, follow
"When the page did not update" in AGENTS.md.
Logs: `$HOMESCREEN_DATA/logs/<date>.log` and `logs/cron.log`; `bin/homescreen status` shows the last full run.

## Doing things for the owner

- **Run or rebuild**: `bin/homescreen daily`, or one step: `ingest`, `hn`, `label`, `score`, `pick`, `build`, `publish`.
  `bin/homescreen status` shows what the store holds.
- **Set goals**: write `goals.json` as `{"goals": [{"id", "title" (at most 5 words), "statement" (first person),
  "themes": [ids from taxonomy.json], "evidence": [], "confidence": "high", "source": "user"}]}`.
  - Keep the ids of goals that carry on, so their shelves do too.
  - `themes` only label the goal card: use the closest existing ids, or `[]`. Never invent theme ids.
  - Once any goal is `"source": "user"`, Monday suggestions never replace any goal. So ask the owner whether to keep,
    edit or drop each inferred goal, and mark every goal they keep as `user`.
  - Then run `bin/homescreen score` (paid): changing goals requeues deep and solid items for rescoring, up to 160 a
    run, so items match the new goals over a day or two of runs. Then `pick`, `build` and `publish`.
- **Hide something**: add an area to `page.excluded_areas`, a theme id to `page.excluded_themes`
  (`bin/homescreen themes` lists both), or a host to `filter.private_hosts`, in `config.toml`. The next ingest drops the host's rows from `corpus.jsonl`, searches typed on it included. Traces stay
  elsewhere until purged by hand: remove its rows from `labels.tsv` and `fetched.jsonl`, its items from `scored.jsonl`,
  `archive/*.json` and `digest.json`, and clear `work/` and `sandbox/`. Then run `python3 lib/ingest.py`,
  `python3 lib/consolidate.py`, then `pick`, `build` and `publish`.
- **Why was this picked**: read `digest.json` (why_now), the item in `scored.jsonl` and `work/pick-input.json`.
- **New interests that fit no theme**: rows labelled with low confidence pile up in `labels.tsv`. Follow the
  `homescreen-taxonomy` skill (`bootstrap --revise`, then `relabel`). Ask the owner before doing it.
- **Try or switch a model**, including a local one: the `homescreen-models` skill.

## Setup

A new owner or machine: the `homescreen-setup` skill (`skills/homescreen-setup/SKILL.md`). It covers the history
source, privacy filters, notes, the model backend, the taxonomy bootstrap, goals, the first page and the schedule.
