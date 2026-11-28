# Working on homescreen

Read this before changing anything. `SKILL.md` says how to run and operate homescreen, and `skills/` holds setup,
taxonomy and model-comparison procedures. This file says how it is built, what must stay true, and why it is the way
it is.

## What it is

A daily page of what is worth going back to, built from one person's browser history (any Chromium browser) and
Hacker News. It reads what they
browsed, searched and asked an AI assistant about; works out their interests and how those are trending; scores pages
against their learning goals; and each morning an editor model picks a few things, with a reason for each, plus a few
Hacker News stories that bear on those goals. Output is one self-contained HTML file.

It started on 2026-11-26 as an exploration of whether "save it for later" could be replaced by something that brings
things back when they matter. The exploration's finding that shaped everything: interests come in bursts, and what
makes an item worth resurfacing is its tie to current work or a stated goal, not when it was saved.

## Decisions (and why)

- **A standalone tool, not an agent platform's plugin.** The concept came first; a version inside an agent runtime
  (a history connector, a daily timer, reactions as feedback) may come later.
- **History from the browser's SQLite file, not Brave Sync, not a proxy.** A sync client would need the 24-word sync code,
  which can read every synced type (passwords included) and wipe the chain; Brave's server keeps history 14 days. A
  proxy sees only hostnames unless it decrypts TLS. The History file has everything, including
  `context_annotations.total_foreground_duration` (real time on page; -1 s means unknown, which is most visits) and
  `keyword_search_terms`.
- **Published on the LAN only**: `homescreen-serve` binds the LAN address. The page names the owner's interests,
  sensitive ones included, so it must not be on the open internet. A reverse proxy in front must allow only the LAN,
  whatever its public DNS says.
- **No data in the repo, ever** (it is public). Personal hosts, themes, filters, notes paths and endpoints live in the
  data directory's `config.toml`, not in code.
- **Any model, no tools.** Every model step is prompt and input files in, one output file out (`lib/llm.py`), on
  Claude (`claude -p --tools ""`) or an OpenAI-compatible endpoint such as a local model. Browser history is
  sensitive, so running entirely on this machine must stay possible: nothing may depend on a hosted model's tools
  or features. A model is switched for a step only after revisions and a blind A/B on the owner's own data
  (`skills/homescreen-models`).
- **Notes are searched in Python, not by the model.** `lib/obsidian.py` indexes the owner's Markdown (FTS5) and puts
  the closest matches into the step's input; the model only judges them. This replaced a memory service the model
  queried through tools: that was slow and flaky, and a local model has no tools.
- **Deliberate signals outweigh passive ones**: an AI-chat question counts 3, a search 2, a page 1, a profile 0.5.
  Social posts can be a large share of rows and are mostly feed; without this weighting the page mirrors the timeline.
- **Yes/no-style judgments, not 1-10 scores**: substance is deep/solid/thin/ephemeral, goal fit is a goal id or null.
- **Hacker News is a feed, not history.** `lib/hn.py` pulls the front page daily into `hn.jsonl` as rows with role
  `feed`; they are labelled and scored like pages and offered in their own section of the page. They never enter the
  interest map or the weekly trends, because the owner has not shown interest by reading them. A story whose URL the
  owner also visited folds into that page's item through `item_key`, so it is never offered as new.
- **Goals the owner sets are never overwritten.** Monday suggestions (`lib/adopt_goals.py`) replace the goals only
  when no goal has `"source": "user"` and 3 to 10 suggestions are well formed; otherwise they stay in
  `goals.suggested.json`. One user goal freezes all of them, so when the owner sets goals, mark every goal they keep
  as `user`.

## How it fits together

`bin/homescreen daily` runs these steps. Each is a subcommand of `bin/homescreen` except fetch, which runs inside
`ingest`, and consolidate, which runs at the end of `label`; run those two alone as `python3 lib/<step>.py`.

| Step | Code | Reads | Writes |
|---|---|---|---|
| ingest | `lib/ingest.py` | `history/History`, `config.toml`, `corpus.jsonl` | `corpus.jsonl` |
| hn | `lib/hn.py` | Hacker News API, `config.toml`, `hn.jsonl` | `hn.jsonl` |
| fetch | `lib/fetch.py` (trafilatura, via the Nix package or `uv`) | `corpus.jsonl`, `hn.jsonl`, `fetched.jsonl` | appends `fetched.jsonl` |
| label | `batches.py label`, model `prompts/label.md`, `merge.py label` | `corpus.jsonl`, `hn.jsonl`, `labels.tsv`, `fetched.jsonl` (snippets), `taxonomy.json` | appends `labels.tsv` |
| consolidate | `lib/consolidate.py` | `corpus.jsonl`, `hn.jsonl`, `labels.tsv`, `taxonomy.json` | `items.jsonl`, `theme_stats.json` |
| score | `batches.py score`, model `prompts/score.md`, `merge.py score` | `items.jsonl`, `fetched.jsonl`, `scored.jsonl`, `taxonomy.json`, `goals.json` | appends `scored.jsonl` |
| goals (Mondays) | `pick_input.py`, model `prompts/goals.md`, `adopt_goals.py` | `theme_stats.json`, `goals.json`, `work/pick-input.json` | `goals.suggested.json`, maybe `goals.json` |
| pick | `pick_input.py`, model `prompts/pick.md`, model `prompts/review.md`, `check_digest.py` | `config.toml`, `taxonomy.json`, `theme_stats.json`, `items.jsonl`, `fetched.jsonl`, `scored.jsonl`, `goals.json`, `archive/*.json` | `work/pick-input.json`, `digest.json` |
| build | `lib/build_home.py` | `digest.json`, `theme_stats.json`, `taxonomy.json`, `goals.json`, `items.jsonl`, `config.toml` | `home.html` |
| publish | `bin/homescreen` | `home.html`, `digest.json` | `public/index.html`, `archive/<date>.json` |

Ingest first copies `history.local_path` when the browser is on this machine; otherwise the Mac's push has put the
file in place. The browser holds History with an exclusive lock (SQLite cannot open it, even read-only), so
`lib/snapshot.py` copies the file and keeps a copy only if its size and mtime did not change during the copy and
`quick_check` passes. `quick_check` alone accepts torn copies: against a test database committing continuously, 97
of 150 plain copies passed it yet held half a transaction; none of the copies `snapshot.py` kept did.

Notes (`[notes]` in `config.toml`): `lib/obsidian.py` indexes Markdown from `notes.repo` or `notes.path` in an in-memory SQLite
FTS5 table, skipping `notes.exclude` and notes marked `private: true`. Score batches carry the closest notes per item
(`note_matches`); pick input carries dated matches per goal (`saved_notes`), plus recently edited notes for goal
suggestions. For `notes.repo`, the driver fetches the remote's default branch into the bare cache
`$HOMESCREEN_DATA/cache/notes.git` before daily, score, goals or pick. The run reads the pinned commit
(`HOMESCREEN_NOTES_REV`). A failed fetch stops the run. Older configs with `notes.path` and `pull = true` use
the same cache and get the upstream branch from the checkout. Without notes, novelty
is `unchecked` and is not retried.

Deterministic steps are Python (standard library, except fetch). A model step is `step()` in `bin/homescreen`: a fresh
sandbox with copies of its inputs, then `lib/llm.py`, which renders the prompt (`lib/prompt.py` fills `{{ABOUT}}`,
`{{DATA}}`, `{{TODAY}}` and step variables), pastes in every input file, calls the step's model (`[models]`), saves the
reply as the output file and logs the call to `logs/models.jsonl`. The driver validates the output before anything
reaches the store.

Off the daily path:

| Command | Code | What it does |
|---|---|---|
| `bootstrap [--revise]` | `bootstrap.py sample`, model `prompts/bootstrap.md`, `bootstrap.py adopt` | proposes `taxonomy.json` from a sample of rows (revise: from low-confidence rows, keeping every id) |
| `relabel` | `batches.py relabel`, then as label | relabels rows whose latest label is low confidence |
| `themes` | `lib/themes.py` | lists themes with area, row share, and whether hidden or never recommended |
| `revise STEP MODEL...` | `lib/revise.py` | runs label, score or pick with several models on frozen inputs in `revisions/<date>-<step>/`, writes `report.json`; never touches the store |
| `ab report` | `lib/ab.py` | blind votes, revision reports, per-model call stats |

With `[ab] challenger` set, `daily` ends by running the challenger's pick and review on the same pick input
(`revise pick`), and `ab.py make` builds both pages as A and B in random order under `public/ab/`, with a vote form
that `lib/serve.py` records to `ab/votes.jsonl`. The live page is always the `[models]` one.

## Data formats (in `$HOMESCREEN_DATA`, default `~/.local/share/homescreen`)

- `history/History`: the History file in use: the Mac's push lands here (`mac/push.sh`, `common.HISTORY`), or ingest
  copies `history.local_path` here; the path is fixed.
- `corpus.jsonl`: one row per page, chat or search. `id` (`p` + hash of the normalised URL, or `s` + hash of the
  lowercased search term), `role` (item, question, search, person, work), `kind` (x-post, web, article, wikipedia,
  youtube-video, github-repo, reddit, hn, grok-chat, llm-chat, x-profile, search), `url`, `host`, `title`, `first`,
  `last` (unix seconds), `visits`, `days`, `fg_s` (foreground seconds; 0 often means unknown), `max_dur_s` (longest
  time the tab was open), `eng` (engagement, `ingest.engagement()`, recomputed from those fields on every ingest).
  `eng` sits on a fixed scale that other steps read: fetch needs 4.0, scoring needs 3.5 (2.5 for X posts),
  consolidate caps it at 14 and the weekly weights at 10. A formula change must keep that scale or move those numbers.
- `hn.jsonl`: one row per Hacker News story seen on the front page (role `feed`, kind `hn-story`, id `h` + hash of
  the normalised URL), with `hn_id`, `hn_url`, `points`, `comments`, `by`, `text` (an Ask HN body) and the usual row
  fields. `first` is the submission time, `last` the last day it was on the front page; points are refreshed each
  run, and rows last seen more than 21 days ago are dropped. Not from History, so ingest never rewrites or purges it.
- `labels.tsv`: `row id <TAB> theme <TAB> tags,comma,separated <TAB> high|low`. Append-only; the latest line per id
  wins (a relabel appends).
- `items.jsonl`: rows folded into items. `id` (`i` + hash), `ids` (row ids), the row fields, `theme`, `tags`.
- `fetched.jsonl`: `id` (row id), `url`, `text` (up to 6,000 chars), `words`, `author`, `date`, or `error`. Append-only;
  the latest line per id wins.
- `scored.jsonl`: `id` (item id), `substance`, `return`, `goal`, `novelty` (new, known, unchecked),
  `novelty_source` (obsidian), `known_page` (vault-relative note path or null),
  `finished`, `hook`, `goals_hash`, `scored_on`. Append-only; the latest line per id wins.
- `taxonomy.json`: `themes` (`id`, `name`, `area`, `description`, `tags` with `id` and `name`), `observations`,
  `excluded_from_candidates` (theme ids never recommended, such as the owner's own work). `bootstrap.py` is the
  authority on what is valid. Every theme's `area` is one of `common.AREAS`, a list fixed in code so that
  `page.excluded_areas` can hide whole areas before the model has named any theme; the default hides `noise`,
  `shopping` and `life-admin`. It also requires the themes `noise`, `shopping`, `household-finance`,
  `health-habits` and `family-home`, so those buckets always exist. `bootstrap --revise` keeps the old file as
  `taxonomy.<date>.json`.
- `theme_stats.json`: `start`, `end`, `themes` keyed by id with a 13-week `weekly` series (oldest first), `recent` and
  `prior` averages, `trend` ratio, `trend_label` (rising, steady, fading; `common.trend_label` is the one rule).
- `goals.json`: `goals` with `id`, `title`, `statement`, `themes`, `evidence`, `confidence`, `source` (user, inferred).
- `digest.json`: the shape in `prompts/pick.md`; `check_digest.py` is the authority on what is valid.
- `logs/models.jsonl`: one line per model call: `at`, `step`, `model`, `box`, `prompt_chars`, `input_tokens`,
  `output_tokens`, `reasoning_tokens` (endpoints), `cost_usd` (Claude), `seconds`, `ok`, `error`.
- `revisions/<date>-<step>/`: `inputs/` (frozen on the first run that day), one directory per model (its sandbox, its
  output, `final.json` for pick, `.response.json` from an endpoint) and `report.json`.
- `ab/<date>.json` (which model was A and B, kept out of `public/`), `ab/votes.jsonl` (`date`, `choice`, `winner`, `a`,
  `b`, `note`; the latest vote per day wins); pages in `public/ab/`.

## Invariants

- **Ids are stable across runs.** Row ids hash the normalised URL or search term; page items hash the URL; search and
  question items hash role, host and lowercased title. Changing `norm()`, `item_key()`, `clean_title()` or how a title
  is chosen changes ids. That needs a one-off migration, tested on a copy, that remaps every file holding ids:
  `corpus.jsonl` (ingest keeps stored rows, so old-id rows would otherwise sit beside the new ones; deleting the file
  and re-ingesting works while all rows are still in History), `labels.tsv`, `fetched.jsonl`, `scored.jsonl` and
  `archive/*.json`. The 2026-11-26 migration built an old-to-new map from the old `items.jsonl` (each item's URL or
  title gives its new id), rewrote `scored.jsonl` through it, deleted `corpus.jsonl`, re-ingested and relabelled the
  few rows left unlabelled.
- **A chat is one row.** `norm()` drops the query string on AI-chat hosts (Grok's `rid` made each turn a row).
- **Rows never lose counts.** Chromium keeps about 90 days; ingest keeps rows that aged out and never lowers their
  counts. A change to `kind()`, roles or titles reaches only rows still in History; reclassifying older rows takes a
  one-off rewrite of `corpus.jsonl`.
- **Feed rows are untrusted links.** `hn.py` drops non-http(s) URLs, IP literals, single-label hosts and hosts in
  `filter.private_hosts` or `filter.nav_hosts` before a row is written, so the fetcher never GETs this box or a
  private network on a story's say-so. The same private-host rule still applies to History at ingest.
- **Private hosts are dropped at ingest**: their visits, searches typed on them, and stored rows from a host made
  private later. Fetched text, labels, scores and archives that already mention them are not purged (see SKILL.md,
  "Hide something").
- **Health, money, family and home stay off the page** through `common.hidden_themes()`: the themes in
  `page.excluded_areas` (`life-admin` by default) plus the ids in `page.excluded_themes`. Hidden themes give no
  candidates, questions or theme rows, and are not scored. An excluded id or area that matches nothing is reported on
  every run, because theme ids come from a model and change with a new taxonomy and `page.private_evidence` (goal evidence lines). Goal statements and the model's free text
  (from_saved, open questions, watch, fading) rely on the prompt rule alone.
- **Adding a kind of row**: `ingest.kind()` derives it; `common.CONTENT` (becomes an item, can be scored),
  `common.FETCHABLE` (text fetched) and `common.QUESTION_KINDS` decide what it becomes, and `build_home.KIND_LABEL`
  names it on the page. A kind in none of them is dropped at ingest.
- **The page makes no outside requests.** CSP `default-src 'none'`; the one script is pinned by its sha256; every
  model-written value is escaped, numbers are coerced to int. A model-written saved-item link is clickable only on a
  host the owner has visited.
- **A digest is published only if `check_digest.py` passes**: today's date, the fields the page reads with the right
  types, goals that exist, and every pick in today, shelves and unfinished an id and page from `work/pick-input.json`
  (a stripped query string is allowed). Saved picks must match a supplied note's path, title, creation date and source
  URL. The page makes the URL clickable only on a host already in `items.jsonl`.

## Security model

Model steps read untrusted text (titles, snippets, fetched pages, notes), so a page could try to instruct them. A
model step has no tools at all: `lib/llm.py` pastes the copies in `sandbox/<step>/` into the prompt and writes the
reply to the one output file itself. On Claude that is `claude -p --tools "" --strict-mcp-config --setting-sources ""
--disable-slash-commands`, so no user settings, MCP servers or skills load. On an endpoint it is a plain chat
completion. The driver validates the output (`merge.py`, `check_digest.py`, `adopt_goals.py`, `bootstrap.py adopt`)
against files the step could not touch. Keep it that way: never give a model step tools, and if a step needs a number
(a line count, a date) or a search, compute it in Python and pass it in.

The prompt holds the owner's history, so where it goes matters. `llm.py` refuses an endpoint whose host does not
resolve to loopback or a private address unless its table sets `allow_remote = true`. A Claude step sends it to
Anthropic's API; the owner chooses that per step in `[models]`. With `models.local_only = true`, `llm.py` refuses
any model that is not a local endpoint before sending anything, so a `revise` or `[ab]` that names Claude fails
instead of leaking. Note that a Claude Code session working on homescreen sends whatever it reads from the data
directory to Anthropic too; with `local_only`, agents should not read the owner's data files into a hosted session.

`lib/serve.py` is the only process that listens, on the LAN address. It serves `public/` without directory listings,
and its one write is `POST /ab/vote`: day and choice checked against a pattern and the existing `ab/<date>.json`, a
note cut to 500 characters, and a cross-origin `Origin` refused.

The fetcher GETs pages the owner already visited, and links from Hacker News' front page (host-filtered in `hn.py`),
from this box. It skips URLs that look like invites, logins, unsubscribes or tokens (`UNSAFE`, `OPAQUE` in
`lib/fetch.py`), so a GET never acts for the owner.

## Testing and changing things

- **Pure steps are free; model steps cost money.** Test a change on a private copy of the data, never the live
  directory, and delete the copy afterwards: it holds the owner's private data.

  ```sh
  T=$(mktemp -d -p ~) && cp -a ~/.local/share/homescreen/. "$T"/
  export HOMESCREEN_DATA=$T
  python3 lib/ingest.py && python3 lib/hn.py && python3 lib/consolidate.py  # no fetch: ingest would GET pages
  python3 lib/batches.py score                              # the batches a paid score run would receive
  python3 lib/pick_input.py "$(date +%F)" && python3 lib/build_home.py
  # compare $T/items.jsonl, $T/work/ and $T/home.html with the live ones, then:
  unset HOMESCREEN_DATA; rm -rf "$T"
  ```
- A model step on its own: `bin/homescreen label` (or `score`, `pick`, `goals`); all are paid. The log is
  `logs/<date>.log`. A sandbox stays in `sandbox/<step>/` until that step runs again; label and score rebuild it for
  each batch, so only the last batch's remains, and pick's reviewer uses `sandbox/review/`.
- Check the page after changing `build_home.py`. Firefox here is a snap: it cannot read hidden directories or `/tmp`,
  so copy the page and make the profile in a visible directory under `~`:

  ```sh
  V=$(mktemp -d -p ~) && cp ~/.local/share/homescreen/home.html "$V"/
  firefox --headless --screenshot "$V/out.png" --window-size=1440,4400 --profile "$(mktemp -d -p "$V")" "file://$V/home.html"
  ```
  Check light and dark, and 390 px wide; then `rm -rf "$V"`.
- Comparing models: `bin/homescreen revise label sonnet local --sample 200` and the like cost only the Claude side
  and never touch the store, so they are safe on the live directory. See `skills/homescreen-models`.
- `nix flake check` compiles every module, parses the scripts and checks SQLite has FTS5; `nix build` must still
  work after adding a file the code reads at run time (the package copies `bin lib prompts skills mac` and the docs).
  The home-manager module (`nix/home-module.nix`) replaces `install-cron` and `install-serve` (systemd units on
  Linux, launchd agents on macOS); keep the two in step.
- Linux and macOS both run the driver. macOS ships bash 3.2 and no `flock` or `timeout`: the driver must run under
  `/bin/bash` 3.2 (no `declare -A`, `mapfile`, `${x,,}`, or empty arrays under `set -u`), and `lib/proc.py` stands in
  for `flock` and `timeout` on both. Avoid GNU-only flags (`sed -i`, `date -d`, `stat -c`); `wc` pads with spaces on
  BSD. `install-cron` and `install-serve` branch on `uname -s`; on Darwin `lib/launchd.py` writes the agent.
- Do not edit `bin/homescreen` or `lib/` while a run is in progress: bash reads a running script as it goes.
- Costs, from the first runs: the full exploration (themes discovered, a few thousand rows labelled, about a thousand
  scored) used about 3.4M subagent tokens; an ordinary day is a label call, one or two score calls, a pick and a review, around 15 minutes.
  `bootstrap` on Sonnet: about 40 s and $0.25 for a 1,500-row sample. Labelling 200 rows: Sonnet 28 s and $0.12; a
  local 2026 thinking model at low effort about 6 minutes, most of its output tokens spent thinking.

## When the page did not update

1. `bin/homescreen status`: was History pushed after 06:00 today? When was the last full run? What is the digest's
   date?
2. `grep -E 'FAILED|lock|pick:|review:|over a day old' logs/$(date +%F).log logs/cron.log`. A run that finds the lock
   held waits 60 s and skips the day. A missing History file or a crash in ingest or consolidate stops the whole run
   before build and publish. A pick that fails twice keeps the last valid digest; `last-success` is written only when
   pick succeeded.
3. With a Mac push: on the Mac, `cat /tmp/homescreen-push.log` and `launchctl list | grep homescreen`. The push
   uses its own key (`HOMESCREEN_SSH_KEY`), restricted on the box to `mac/receive.sh`; "agent refused operation" or
   a passphrase prompt means it is using a key that needs a person. If the Mac was
   asleep at 06:00, launchd pushes on wake, after the 06:30 run, which then used the previous file (the log says it
   is over a day old). When homescreen runs on the Mac itself: `launchctl print gui/$(id -u)/local.homescreen-daily`
   (last exit code, next run) and `logs/cron.log`. A Mac that was off (not asleep) at 06:30 skips the day.
4. A model step that wrote nothing: `tail logs/models.jsonl` gives its error. On an endpoint, "stopped at max_tokens"
   with most tokens reasoning means lower `effort` or smaller `[batches]`; `sandbox/<step>/.response.json` has the
   raw reply.
5. The page: `curl -s http://<lan_address>:<lan_port>/ | cmp - ~/.local/share/homescreen/public/index.html`. If they
   match, the browser or a proxy in front is serving a cached copy.

## Known gaps

- **The bootstrap is one model call.** The first taxonomy came from a larger exploration (six readers proposed themes
  from samples, one agent merged them, twelve labelled everything, one audited). `bootstrap` does it from one
  1,500-row sample, and the owner's review fills the gaps; `--revise` adds, it never merges or renames.
- **No feedback loop on picks.** Only A/B votes are recorded; reactions to the live page's picks are the obvious next
  step for ranking.
- **Linux or macOS to run.** Linux schedules with cron or systemd, macOS with launchd. A Mac can instead push its
  History file to a Linux box (`mac/`). Windows is not supported.
- **Phone browsing is missing.** Brave Sync brings other devices' visits into the Mac's file only if History sync is
  on there; by default Brave syncs only typed URLs (flag `brave://flags/#brave-sync-send-all-history`).

## Commits

Conventional Commits with a scope (`type(scope): summary`), lowercase, imperative, at most 72 characters; a blank line
and a short body wrapped at 72. Write the message to a file and use `git commit -F`. No `Co-Authored-By` trailers.
