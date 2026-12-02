# Technical notes

The [README](../README.md) is written for people who decide whether to run a pilot. This page is for people who want to check the method, re-run the numbers or read the code.

- [Method](#method)
- [All results](#all-results)
- [The 16 signals](#the-16-signals)
- [Pluggable AI model](#pluggable-ai-model)
- [Quick start](#quick-start)
- [Repository map](#repository-map)
- [Running cost](#running-cost)
- [Changes after the test](#changes-after-the-test)
- [Design decisions](#design-decisions)

## Method

The data is **synthetic**: a generator builds 2 years of a client base where the real reason for every churn is known, but hidden from the radar ([ADR 0001](adr/0001-synthetic-world-with-a-hidden-truth.md)). 248 clients get a churn story over 2 years, about 10% of the base a year, a plausible rate for a base made mostly of small and mid-size companies. Clients who stay get look-alike episodes too (a one-off payroll error, a late payment, a new contact who settles in), so not every warning sign means churn.

The test is split **by time**, the way a CS team would use the radar:

1. **Tune on the past.** Weekly scores from March to December 2025, with the notices that followed (92 leavers). Two calibration rounds changed the rules ([ADR 0003](adr/0003-calibration-changed-the-rules.md)).
2. **Freeze.** Rules, weights, thresholds, prompts and the probability mapping were saved in [`results/models/final.json`](../results/models/final.json).
3. **Test once on the future.** Weekly measures use the scores of April to August 2026 (26,232 account-weeks). The leaver measures take the 80 clients who gave notice from April to November 2026 and look at the frozen radar's scores before each notice, so a warning can start before April (19 of the 64 did). Message texts from April 2026 use wordings the topic tagger never saw in calibration.

All methods in the comparison may flag the same number of accounts: 7% a week, about 84 of 1,192.

## All results

| Method | Leavers At-risk at the last score before notice | Flagged 30+ days ahead | Median warning time | More leavers than average in the riskiest 10% | Share of flags followed by a notice within 90 days |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Radar: rules + Haiku topics** (default) | **80%** (64 of 80)¹ | **65%** | **65 days** | **6.6×** | 22% |
| Rules + Sonnet topics | 80% | 65% | 63 days | 6.7× | 22% |
| Rules + keyword topics (no AI) | 76% | 56% | 51 days | 5.5× | 19% |
| Rules without message topics | 66% | 50% | 59 days | 5.1× | 17% |
| Common rule: logins −30% and tickets up | 31% | 11% | 21 days | 2.9× | 9% |
| Random list | 15% | 0% | 6 days | 1.1× | 3% |
| Logistic regression on the same 16 signals (check) | 90% | 76% | 71 days | 7.5× | 26% |

¹ Counts every leaver who was At-risk at the last score before the notice, however short the warning: 5 of the 64 had less than two weeks. The 30+ days column is the stricter view. The common rule as most teams write it (without the 7% budget) flags fewer accounts and catches 12.5% of leavers.

**By the real reason** (hidden from the radar):

| Why they left | Leavers | At-risk before notice | Median warning |
| --- | ---: | ---: | ---: |
| The HR lead left; the new person brought their own tool | 12 | 12 | 92 days |
| Payroll errors two months in a row | 10 | 10 | 80 days |
| Bought, but never really started using it | 9 | 9 | 114 days |
| Payroll moved to an accounting office | 12 | 11 | 32 days |
| Fewer employees (site closed, cuts) | 10 | 9 | 66 days |
| Slow support | 6 | 5 | 86 days |
| The price at renewal, and an offer from another provider | 10 | 4 | 38 days |
| Left without warning signs | 11 | 4 | 28 days |

**Other measurements**

- **False alarms.** 74% of At-risk flags had no notice within 180 days (the precision column above counts a notice within 90 days, so the two do not add up to 100%). From the hidden truth: noise in the signals (511 flags), a one-off payroll error (309), a late payment (144), a new contact who stayed (115).
- **Message topics** on 2,839 test messages with unseen wordings. Micro F1 (the share of topic labels that are right, balancing misses and false tags; 1.0 is perfect): Haiku 5.5 0.989, Sonnet 5.5 0.984, keyword list 0.435. On the risk topics alone (macro F1, each topic counted equally) Haiku scores 0.958; its weak spot is "moving payroll to an accounting office": it found all 9 such messages but also tagged 6 that were not. Of 300 "trap" messages (e.g. "set an automatic export of transfers to the bank", which is not a threat to export all data and leave), Haiku tagged 8 with a risk topic, Sonnet 13, keywords 184. Haiku costs $0.11 per 1,000 messages, Sonnet $1.69. The messages are built from 197 different phrase-bank sentences (20 of them traps), so the test is smaller than the message count suggests: by sentence, Haiku got every message right for 171 of 197.
- **Chance of notice in 90 days.** In the riskiest tenth of account-weeks it predicted 16.0% and 17.0% gave notice. Brier score (the average squared error of the predicted chance; lower is better) 0.019, against 0.025 for always saying the base rate.
- **Playbook** matched the real cause for 51 of 60 detected leavers (the "no warning signs" group excluded). It was 46 before a bug fix made after the test, so this number is not a clean held-out result.
- **Pre-call briefs, reference set** (30 test-period leavers at their first flag, 10 false alarms, 10 other accounts): 1,614 of 1,617 numbers appear in the facts given to the model, 128 of 128 quotes found word for word, 47 of 50 briefs passed every check. The three misses worked out a number of their own. $0.042 per brief on average, about 16 s. The number check is loose: a number passes if it appears anywhere in the facts; numbers written as words are not checked.
- **Pre-call briefs for this week:** one for every account At-risk on 30 November 2026: 87 briefs, 2,783 of 2,789 numbers in the facts, 248 of 248 quotes found word for word, 80 of 87 passed every check (five worked out a number of their own, one cited "renewal" instead of a source id, one used the word "worried"). $0.063 per brief on average, about 17 s.
- **QBR drafts:** 8 drafts, 217 of 218 numbers in the data, 7 of 8 passed (one rounded 5.3 active users a week to "about 5"). $0.013 per draft. The QBR prompt was improved on these same 8 accounts, so this is a demo, not a measurement.
- **ARR:** the 80 leavers paid 832,700 PLN a year; 507,500 PLN of it was At-risk 30+ days before the notice.

## The 16 signals

| Signal | What it measures | Weight |
| --- | --- | ---: |
| Logins | logins in the last 4 weeks vs the 12 weeks before | 12 |
| Employees on payroll | change in 13 weeks, compared with the same sector | 10 |
| Payroll runs | runs corrected, late or not run | 10 |
| Tickets on payroll days | tickets from the 25th to the 5th vs the account's own normal | 8 |
| Slow tickets | open more than 5 days, escalations, client reminders | 8 |
| Invoices overdue | days overdue | 8 |
| Topics in messages | risk topics in the last 90 days | 8 |
| ZUS and imports | ZUS declarations rejected, import problems | 7 |
| Modules in use | paid modules no longer used | 7 |
| NPS | last answer in 12 months | 6 |
| New contact person | new HR or payroll lead in 120 days | 6 |
| Onboarding | steps finished (first year only) | 4 |
| Growth | more employees, a new module (gives points back) | 4 |
| Meetings | none in 12 months, declined meetings | 3 |
| Renewal soon | makes the other risks count up to 25% more | 3 |
| Through an accounting office | context | 2 |

A signal at full risk takes its weight × 3 points away (the ×3 came from calibration: with the research weights as they were, almost every client scored 90-100). Rules and comments: [`config/health_rules.toml`](../config/health_rules.toml). At-risk starts below 73.7: the lowest 7% of scores on the past, about 84 accounts a week, or 10 for each of the 8 CSMs.

## Pluggable AI model

The model can be the Anthropic API, the Claude Code CLI, or **replay** of saved model outputs, which needs no key. Everything after the model call is plain Python and the same for every option. So CI, the tests and the demo reproduce the published numbers without any key. Every raw model output is saved in `results/runs/`.

## Quick start

You need Python 3.11+. This takes about 2 minutes and needs no keys.

```bash
git clone https://github.com/barinov-web/account-health-radar.git
cd account-health-radar
make setup        # .venv + package, pinned versions from constraints.txt
make test         # unit tests, offline
make lint         # ruff
make eval         # replays saved model outputs, reruns the held-out test, checks it matches and passes the bar
make serve        # demo at http://localhost:8000
```

**With a live model** (copy `.env.example` to `.env`):

```bash
.venv/bin/pip install -e ".[api]"                       # Anthropic SDK; needs ANTHROPIC_API_KEY
.venv/bin/ahr brief A1216 --brain api                   # pre-call brief for one account
.venv/bin/ahr tag --tagger model --brain api --model claude-haiku-5-5 --run my-tags
```

`--brain cli` uses a logged-in Claude Code instead of an API key.

| Command | What it does |
| --- | --- |
| `ahr generate [--check]` | Rebuilds the synthetic world from the seed; `--check` confirms the committed data is identical. |
| `ahr calibrate` / `ahr test` | Sets thresholds on the past; runs the held-out test with everything frozen. |
| `ahr score [--send]` | Scores all accounts for a date; writes HubSpot, Slack and Teams payloads and the digest to `work/outbox/`. `--send` posts them (tokens in `.env`). |
| `ahr briefs --set reference` / `ahr qbr` | Writes and checks briefs or QBR drafts. |
| `ahr topics-eval` | Scores a topic run against the answer key. |
| `ahr purge` | Deletes local logs and outbox files past their retention period (90 days). |

## Repository map

```
config/          health rules (v2, v1 in history/), playbooks, settings (model, privacy, alerts)
data/generator/  Polish phrase bank for messages and tickets
data/world/      the synthetic client base: accounts, usage, payroll runs, tickets, messages, invoices...
data/truth/      the hidden answer key (why each client left, the topics of each message); the radar never reads it
src/ahr/         generator, signals, score, playbooks, topics, briefs, qbr, crm, digest, evals, privacy, brain
results/         every model run (raw outputs), topic tags, models, eval reports
site/            static demo (GitHub Pages), built by `ahr build-site`
video/           how the walkthrough video was made (narration, screen capture, assembly)
docs/adr/        design decisions
tests/           offline unit tests
```

`results/runs/` holds about 700 small files: one per batch of tagged messages and one per brief or QBR draft. They are what makes the replay possible.

## Running cost

A calculator, not a measurement.

| Assumption | Value |
| --- | --- |
| Messages to tag a week | about 90 (8,923 messages over 2 years) |
| Topic tagging, Haiku 5.5 (measured: $0.11 per 1,000 messages) | ≈ $0.01 a week |
| New At-risk accounts a week (about 21 on average) × brief at $0.063 (measured) | ≈ $1.30 a week |
| **Weekly model cost** | **≈ $1.30** |

Costs are what the Claude Code CLI reports for the tokens used, at list prices with prompt caching. Hosting and integration work are not included.

## Changes after the test

The scores and the test numbers come from the frozen setup. What changed after the first test run, and what it moved:

- **The leaver measure.** The first one ("At-risk at any time in the 120 days before the notice") was too lenient: a random list scored well on it. It was replaced with the stricter one above; rules, bands and topics were not touched.
- **Playbook rules.** A scale bug (playbook match 46 → 51 of 60), then every playbook was made to need its own trigger (still 51 of 60). Scores did not change.
- **Briefs.** A review by a separate AI agent found internal field names such as `chance_of_notice_90d_pct` in the AI texts, and contact changes dated after the call in the brief's facts. Both were fixed, the brief prompt was calibrated again on 2025 accounts, and the briefs and QBR drafts were written again.
- **Data fixes**, none made to move a result: renewal dates a year ahead, contact dates, two HR leads open at once, ticket and e-mail texts that did not fit their date, one generated client name that matched a real company. Together they moved only the comparison row with keyword topics (flagged 30+ days ahead 55% → 56%, median warning 47 → 51 days). The radar's own numbers, the logistic model and the false alarms are the same as in the first test run.
- **Briefs written again.** The replay check compared only the numbers in each brief's facts, so wording fixes in the data went unnoticed. It now compares the whole facts (briefs and QBR drafts), and the 75 briefs whose facts had changed were written again with the same frozen prompt (reference set: 46 → 47 of 50 passed).
- **Calibration table.** Tied predicted chances were sorted differently on Linux and macOS; the sort is now stable. Only the lower groups of the "predicted against observed" table moved.

Details are in the [CHANGELOG](../CHANGELOG.md) and [ADR 0003](adr/0003-calibration-changed-the-rules.md).

## Design decisions

1. [A synthetic world with a hidden truth; split by time](adr/0001-synthetic-world-with-a-hidden-truth.md)
2. [Transparent rules first, a statistical model as the check](adr/0002-transparent-rules-first.md)
3. [What calibration changed, and the changes after the test](adr/0003-calibration-changed-the-rules.md)
4. [Topics, not emotions; people decide](adr/0004-topics-not-emotions-people-decide.md)
5. [AI writes, code checks](adr/0005-ai-writes-code-checks.md)
