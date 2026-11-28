# homescreen

A daily page of what's worth going back to, built from your own browser history and Hacker News' front page, plus
your notes if you keep any.

You save pages and never go back to them. Homescreen reads what you actually browsed, searched and asked an AI about.
It works out what you're into right now and where that's heading. Each morning it puts a few things in front of you,
each with a reason:

- pages that serve what you're trying to learn,
- things you started and didn't finish,
- notes you saved months ago that now bear on your work,
- a few Hacker News stories that bear on your goals.

The page is one self-contained HTML file that makes no outside requests, served only on your home network.

![A homescreen page: today's picks with a reason for each, Hacker News stories, goals with their reading shelves, unfinished items, saved notes, open questions and the interest map](docs/screenshot.png)

*Invented data for an invented reader; `docs/demo/make_demo.py` rebuilds it.*

You choose where your history goes, step by step. Run a local model through any OpenAI-compatible server and nothing
leaves your machine. Use Claude and the page titles, searches and extracts each step needs go to Anthropic's API.
Mixing the two is common: a local model for the bulk labelling and scoring, Claude for the daily pick. Either way,
the model has no tools. It gets its input in the prompt and returns one file, which is validated before use.
`bin/homescreen revise` and a blind daily A/B page compare models on your own data, so you can tell whether a local
model is good enough before you switch to it.

## Set it up

Paste this into [Claude Code](https://claude.com/claude-code) on the Linux machine or Mac that will run it:

> Set up homescreen for me. Clone https://github.com/unmarshal/homescreen to ~/git/homescreen, read its AGENTS.md,
> then follow skills/homescreen-setup/SKILL.md step by step, asking me what it says to ask.

The setup skill checks the machine, finds your browser's history, and walks you through what to keep private and
whether to use a local model or Claude. Then it bootstraps your interest themes, sets goals with you, builds the
first page and schedules the daily run. Requirements: Linux (cron or systemd) or macOS (launchd), Python 3.11+
(macOS's own `python3` is 3.9: use Homebrew, Nix or python.org), `uv`, and a Chromium browser (Brave, Chrome, Edge,
Arc) on that machine, or on a Mac that pushes its History file over ssh to a Linux box.

For an Obsidian vault on GitHub, set `notes.repo` in your private `config.toml` to its SSH or HTTPS clone URL.
Homescreen fetches the latest commit into its own cache before each run that reads notes.

## Nix

The flake has the package (with its Python and trafilatura, so no `uv`), a dev shell, checks, and a home-manager module
that runs the daily job and the LAN page (systemd user units on Linux, launchd agents on macOS) in place of
`install-cron` and `install-serve`:

```nix
# flake inputs: homescreen.url = "github:unmarshal/homescreen";
imports = [ inputs.homescreen.homeManagerModules.default ];
services.homescreen = {
  enable = true;
  serve = { enable = true; address = "192.168.1.10"; };   # your LAN address
};
```

`config.toml` stays in the data directory, and `claude` comes from your PATH (`services.homescreen.path`); the
module only schedules and serves. `nix run github:unmarshal/homescreen -- status` works without installing.

## Layout

- `bin/homescreen`: the driver. `daily`; the steps `ingest`, `hn`, `label`, `score`, `goals`, `pick`, `build`,
  `publish`; `bootstrap`, `relabel`, `revise`, `ab`, `status`, `install-cron`, `install-serve`.
- `lib/`: the deterministic steps, in the Python standard library (`fetch.py` uses trafilatura, via `uv` or the Nix package). Also
  `llm.py` (the model runner), `revise.py` and `ab.py` (model comparison) and `serve.py` (the LAN page).
- `prompts/`: the model steps.
- `skills/`: Claude Code skills for setup (`homescreen-setup`), themes (`homescreen-taxonomy`) and choosing models
  (`homescreen-models`). The repo root is the operating skill (`SKILL.md`).
- `flake.nix`, `nix/home-module.nix`: the Nix package, dev shell, checks and home-manager module.
- `mac/`: the launchd job that pushes a Mac browser's History file to another machine that runs homescreen. Not
  needed when homescreen runs on the Mac itself.
- `config.example.toml`: history source, notes, hosts to drop, themes to keep off the page, models and endpoints,
  the A/B, the publish target.

[SKILL.md](SKILL.md) says how it runs and how to operate it. Read [AGENTS.md](AGENTS.md) before changing code: it
covers decisions, data formats, invariants, the security model and how to test. Your data lives in
`$HOMESCREEN_DATA` (default `~/.local/share/homescreen`), never in this repo.

## License

MIT. See [LICENSE](LICENSE).
