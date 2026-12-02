# ADR 0001: A synthetic world with a hidden truth, and a split by time

Status: accepted · 2026-12-01

## Context

An early-warning score can only be judged against outcomes: who actually left, why, and when the signs
first showed. Real CS data with that answer key is not available for a portfolio project, and public churn
datasets (telecom, banking) have one row per customer, no time line, no tickets or e-mails, and no reasons.

## Decision

- **Decide the truth first, then draw the data.** `src/ahr/generator.py` gives each of 1,440 accounts
  (about 1,200 active at any time; 10 new a month) a fate at each yearly renewal: renew, or give notice
  30–90 days before it. A leaver gets one of eight stories with a start date: payroll errors two months
  running, a new HR lead with their own tool, downsizing, price at renewal, low adoption, slow support,
  moving payroll to an accounting office, or a "silent" leave with no signs. Usage, payroll runs and ZUS
  filings, tickets, e-mails, call notes, NPS, invoices, meetings and contact changes are then drawn from it
  with noise.
- **Make it hard on purpose.** Clients who stay have episodes that look like risk (a month of payroll
  corrections, a new contact with a proper hand-over, a price question, a late payment, slow tickets,
  seasonal staff); 13% of leavers show nothing; the yearly logo churn is about 9–10%, so only ~2.6% of
  account-weeks are followed by a notice within 90 days.
- **The truth is stored apart** (`data/truth/`). The score, the AI and the site never read it; only
  `ahr.evals` (outcomes and stories), `ahr.topic_eval` (message topics) and the "Seen in advance?" page do.
- **Split by time.** Tune on scores from March to December 2025 (outcomes to March 2026); test once on
  scores from April to August 2026 (outcomes to November 2026). The label windows do not overlap.
  Messages written after 6 April 2026 use sentences from a separate half of the phrase bank, so the topic
  tagger is tested on wordings it never saw.
- **Fake identifiers on purpose:** company names from random syllables, contact e-mails on `.example`,
  phones `+48 999 …`, PESEL-like numbers whose check digit is wrong (a test enforces it).

## Consequences

- The data can be rebuilt from the seed (`ahr generate --check` in CI). Numbers that depend on a model
  (topics, briefs, QBR drafts) come from saved model outputs, which `make eval` replays and checks.
- The data is cleaner than reality: stories are distinct, signals start when the story starts, and the
  phrase bank is limited. The numbers are an upper bound for what a real pilot would show.
- Tuning the generator after seeing test results would be cheating. It was changed once in calibration
  (ADR 0003). After the test, reviews by a separate AI agent found data bugs that were fixed without new
  random draws: renewal dates only up to March 2027, one client name that matched a real company (and two
  look-alikes), contacts whose
  hand-over ended the wrong person, two HR leads open at once, e-mails signed by a lead who had not started
  yet, and ticket and e-mail texts that did not fit their date (a deadline in the wrong month, "a week ago"
  after a few days, a question about the 2026 minimum wage asked in autumn 2026, a plan "for August" written in late August). None of them was made to
  move a result. Together they moved only the comparison row with keyword topics (flagged 30+ days ahead
  55% → 56%); the radar's own numbers, the logistic model and the false alarms are the same as in the first
  test run ([technical notes](../technical.md#changes-after-the-test)).
