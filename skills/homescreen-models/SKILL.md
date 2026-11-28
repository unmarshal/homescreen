---
name: homescreen-models
description: Compare models for homescreen's model steps and decide whether to switch, for example Claude versus a local model - offline revisions on frozen inputs, a blind daily A/B page with votes, and the report. Use when the owner asks to try, test, compare or switch the model behind homescreen, or to run it locally.
---

# Choosing homescreen's models

Every model step is one call with no tools. The prompt and the step's input files go in, the reply is the output
file, and Python validates it (`lib/llm.py`). So any model that can follow the prompt and write the format can
replace another. Whether it picks as well is the question this skill answers, using the owner's own data and
the owner's own judgment.

A model is named in `config.toml` as a Claude alias (`sonnet`, `opus`) or as an `[endpoints.<name>]` table (see the
`homescreen-setup` skill, step 4). Every call is logged to `$HOMESCREEN_DATA/logs/models.jsonl` with step, model,
seconds, tokens, cost and whether it produced output.

## Offline: revisions on frozen inputs

`bin/homescreen revise <step> <model>...` runs one step on the same inputs with each model you name, and compares the
outputs. Nothing reaches the store or the page.

- `revise label sonnet local --sample 300`: 300 rows that are already labelled. The report gives theme agreement
  between every pair, including `live` (what the production model wrote when the row came in), plus each model's
  valid-row count and low-confidence count.
- `revise score sonnet local --sample 150`: already-scored items. The report gives agreement on substance, return,
  goal, novelty and finished, plus each model's substance distribution. A model that calls everything solid isn't
  agreeing, it's hedging.
- `revise pick opus local`: today's `work/pick-input.json`, editor then reviewer, each output checked with
  `check_digest`. The report gives validity and overlap. Overlap only shows the models differ, not which is better.
  The daily A/B decides that.

Runs live in `$HOMESCREEN_DATA/revisions/<date>-<step>/`. The `inputs/` directory is frozen on the first run of the
day, so a model added later sees exactly the same thing. Each model gets its own directory with its sandbox, output
and the endpoint's raw response.

**Read agreement against the noise floor.** Two runs of the same model don't agree perfectly: name the baseline
twice (`sonnet sonnet#2`) to measure it. For label, Sonnet against its own earlier labels was about 80% on this
taxonomy. A challenger at 75% against Sonnet is close to Sonnet against itself. At 50% it isn't.

## Daily: a blind A/B page

Set the challenger in `config.toml`:

```toml
[ab]
challenger = "local"   # a model name as in [models]
```

After the day's pick, `daily` runs the challenger's editor and reviewer on the same `pick-input.json` and builds
both pages. Which model is A and which is B is random. `public/ab/<date>.html` links to both and has a vote form.
The vote goes to `/ab/vote` on the LAN server (`bin/homescreen install-serve`, which serves `lib/serve.py`). Only
then does the page say which model was which. The live page is always the production model's: the A/B never
changes what the owner gets.

This tests the editor on the same candidates. Label and score quality show up in the offline revisions, and in the
candidates the editor gets once a model is switched.

## Deciding

`bin/homescreen ab report` prints the blind votes and notes, the latest revision reports, and per step and model:
calls, successful outputs, median seconds and cost.

Recommend a switch for a step when the challenger:

- produces valid output as reliably as the incumbent (check `ok` in the report; a model that sometimes writes
  nothing costs a day's page);
- agrees with the incumbent about as well as the incumbent agrees with itself, for label and score;
- wins or ties at least half of 10 or more blind votes, for pick.

Then change that step in `[models]`, one step at a time, starting with label, which is the most mechanical. Keep
`[ab]` running for a week after a switch, with the old model as challenger. Say plainly when the evidence is thin.
Five votes decide nothing.
