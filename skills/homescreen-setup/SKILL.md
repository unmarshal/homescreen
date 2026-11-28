---
name: homescreen-setup
description: Set up homescreen from scratch for a new owner, or on a new machine - prerequisites, browser history source, privacy filters, notes folders, model backend (Claude or a local model), taxonomy bootstrap, goals, first run, daily schedule and LAN page. Use when someone asks to install, set up or configure homescreen.
---

# Setting up homescreen

You are setting up homescreen for its owner: the person you are talking to. Work through the steps in order, run
the commands yourself, and ask the owner only what this page tells you to ask. Read `AGENTS.md` in the repo before
changing any code. The repo is called `$REPO` below; the data directory is `$HOMESCREEN_DATA` (default
`~/.local/share/homescreen`). The data directory holds the owner's browsing history. Never copy it into the repo,
paste it into a chat or send it anywhere.

Before step 5, tell the owner what homescreen does with their history. Its model steps send page titles, searches,
AI-chat titles and page extracts to a model. With Claude, that goes to Anthropic's API. With a local model, it stays
on this machine. Ask which they want (step 4).

## 1. Check the machine

Homescreen runs on Linux (cron or systemd user units) or macOS (launchd agents). Check for each of these and install
what is missing, asking first:

- `python3` 3.11 or newer (`tomllib`), first on PATH. On macOS, `/usr/bin/python3` is 3.9: install a newer one with
  Homebrew (`brew install python`), Nix or python.org, and check `python3 --version` in a new shell.
- `sqlite3` and `git` (on macOS both come with the Xcode command line tools: `xcode-select --install`).
- `uv`, for the fetcher's one dependency, trafilatura.
- A model backend: `claude` (Claude Code, logged in), or an OpenAI-compatible local server (step 4).

If the owner uses Nix flakes, the flake provides all of these but `claude` (`nix develop` or direnv in the repo, which
also put `bin/` on PATH, or the package
`github:unmarshal/homescreen`). With home-manager, step 9 is the module's options instead of `install-cron` and
`install-serve` (README, "Nix").

Then link the skills so later sessions find them:

```sh
mkdir -p ~/.claude/skills
ln -sfn "$REPO" ~/.claude/skills/homescreen
for s in "$REPO"/skills/*/; do ln -sfn "$s" ~/.claude/skills/; done
```

## 2. Where the history comes from

Homescreen reads a Chromium `History` file (Brave, Chrome, Edge, Chromium). Ask the owner which browser and which
machine they browse on.

- **This machine:** set `history.local_path` in `config.toml` to the profile's History file. Each run takes a
  consistent copy of it, even while the browser is open.
  - Linux: `~/.config/BraveSoftware/Brave-Browser/Default/History`, `~/.config/google-chrome/Default/History`.
  - macOS: `~/Library/Application Support/BraveSoftware/Brave-Browser/Default/History`,
    `~/Library/Application Support/Google/Chrome/Default/History`,
    `~/Library/Application Support/Microsoft Edge/Default/History`,
    `~/Library/Application Support/Arc/User Data/Default/History`.

  A second browser profile is `Profile 1` (and so on) in place of `Default`; pick the one with the most recent
  history (`ls -lt` the candidates).
- **A Mac pushing to a Linux box that runs homescreen:** on the Mac, from a clone of the repo, run
  `HOMESCREEN_HOST=user@this-box mac/install.sh`. It pushes a checked copy every day at 06:00 over ssh, so the Mac
  needs key access to this box that works unattended: a key that needs a passphrase prompt or a security-key touch
  fails at 06:00. Give the push its own key (`ssh-keygen -t ed25519 -N '' -f ~/.ssh/homescreen_push`), restrict it
  on this box to `mac/receive.sh` as its header shows, and add `HOMESCREEN_SSH_KEY=~/.ssh/homescreen_push` to the
  install command. For a browser other than Brave, also set `HOMESCREEN_HISTORY` to the History file's path. The file lands at `$HOMESCREEN_DATA/history/History`.
- Phone browsing only arrives if the browser syncs full history to the desktop (in Brave, the flag
  `brave://flags/#brave-sync-send-all-history`).

## 3. Configure

Run `mkdir -p "$HOMESCREEN_DATA"`, then `cp "$REPO/config.example.toml" "$HOMESCREEN_DATA/config.toml"`. Go through it
with the owner:

- `filter.private_hosts`: hosts never read past ingest. Suggest the owner's mail, bank, health portal, employer
  intranet and anything else they would not want summarised. Then pull the 40 most-visited hosts from the History file
  to prompt them:
  `sqlite3 -readonly "file:$H?immutable=1" "select substr(url, 1, instr(substr(url, 9), '/') + 8) h, sum(visit_count) n from urls group by h order by n desc limit 40"`.
  The owner should choose; don't decide for them.
- `filter.own_url_pattern`: a regex for the owner's own work (their GitHub org, their sites). It's used to learn
  what they're doing, and never recommended.
- For notes kept in Git, set `notes.repo` to the vault's clone URL. Homescreen maintains its own cache. For a
  private repository, use Git credentials available to the scheduled job. For local Markdown, set `notes.path`
  to the folder. Omit both settings to skip notes. Put private folders such as journals in `notes.exclude`.
- `page.excluded_areas`: whole areas kept off the page. Theme ids don't exist until step 6, so hide by area here.
  The areas are `work`, `learning`, `hobby`, `faith`, `politics-civic`, `news-culture`, `life-admin` (the owner's own
  money, health, family and home), `shopping` and `noise`, and the default hides the last three. Ask whether any
  other area should never appear, such as `politics-civic` or `faith`. Single themes can be hidden by id after
  step 6.
- `page.picks_per_day`, `hn.enabled`: the defaults are fine.

## 4. Models

Each model step (`label`, `score`, `pick`, plus `goals` and `bootstrap`) names a model in `[models]`. That's
either a Claude alias (`sonnet`, `opus`) or the name of an `[endpoints.<name>]` table, which is an OpenAI-compatible
server such as vLLM, llama.cpp's `llama-server`, Ollama (`/v1`) or LM Studio:

```toml
[endpoints.local]
url = "http://127.0.0.1:8000/v1"
model = "the-served-model-id"     # GET <url>/models lists it
effort = "low"                    # reasoning_effort, for thinking models
max_tokens = 32768
```

An endpoint must be on this machine or the LAN unless the table sets `allow_remote = true`. If the owner wants nothing
sent to a hosted API, set `local_only = true` in `[models]`: any model that isn't a local endpoint is then refused
before anything is sent. Check that it answers
with `curl -s <url>/models`.

The model needs a context window of at least 64K tokens, and it must write long structured output: a label batch
is hundreds of TSV lines. With a thinking model, start at low effort, because a model that thinks past `max_tokens`
writes nothing. If label or score batches fail validation, lower `[batches]` `label` and `score`. Before trusting
a local model, compare it with Claude on the owner's own data. See the `homescreen-models` skill.

## 5. First ingest

```sh
"$REPO/bin/homescreen" ingest
```

This reads History into `corpus.jsonl`, pulls Hacker News and fetches page text. Report the row count from
`bin/homescreen status`. If there are under a few hundred rows, there isn't enough history yet, so say so and
wait.

## 6. Themes

Follow the `homescreen-taxonomy` skill: bootstrap the taxonomy, review it with the owner, then label everything.

## 7. Goals

Run `bin/homescreen goals`. It suggests 4 to 8 learning goals from the themes and the owner's recent questions,
and writes `goals.json`. Show them to the owner one at a time: keep, edit or drop. Write the result as SKILL.md
in the repo describes ("Set goals"), and mark every goal the owner keeps `"source": "user"`.

## 8. First page

```sh
"$REPO/bin/homescreen" score && "$REPO/bin/homescreen" pick && "$REPO/bin/homescreen" build && "$REPO/bin/homescreen" publish
```

The page is `$HOMESCREEN_DATA/public/index.html`. Open it, or screenshot it as AGENTS.md describes, and walk the
owner through it. If a pick is wrong, find out why (SKILL.md, "Why was this picked") before changing anything.

## 9. Every day

- `bin/homescreen install-cron` runs `daily` at 06:30. With a Mac push, that's half an hour after the push.
  On macOS it installs the launchd agent `local.homescreen-daily` instead of a crontab line. launchd runs a missed
  job when the Mac wakes, but not one missed while it was shut down. The agent keeps the PATH of the shell that ran
  `install-cron`, so run it from a shell where `python3 --version` is 3.11+ and `uv` and `claude` are found, and
  run it again after moving any of them. Don't keep the repo in `~/Documents`, `~/Desktop` or `~/Downloads`: macOS
  privacy controls can block a launchd job from reading there.
- To view the page from other devices at home, set `publish.lan_address` (this box's LAN IP) and run
  `bin/homescreen install-serve` (on macOS, the launchd agent `local.homescreen-serve`; if the macOS firewall is on,
  allow Python's incoming connections when it asks). Don't expose it to the internet: it lists the owner's interests. If they put a
  reverse proxy in front, it must allow only the LAN.

Finish by telling the owner what will happen tomorrow morning, where the log is
(`$HOMESCREEN_DATA/logs/<date>.log`), and that `bin/homescreen status` is the first thing to check if the page
doesn't change.
