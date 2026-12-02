# ADR 0005: The AI writes, the code checks; replay without keys

Status: accepted · 2026-12-01

## Context

A pre-call brief or a QBR draft is only useful if the CSM can trust every number and quote in it without
re-checking the CRM. Language models add numbers, average things and paraphrase quotes.

## Decision

- **Code collects the facts** (`ahr.briefs.facts`, `ahr.qbr.tables`): the score with its reasons, the chosen
  playbook, the last 120 days of tickets, messages, payroll runs and late invoices, masked. The model only
  writes words around them (Claude Sonnet 5.5, JSON output).
- **Code checks the output:** every number must appear in the facts (no computed numbers), every quote must
  be found word for word in the cited message or ticket, every cited id must exist, no emotion words.
  Failures are shown on the page, not hidden.
- **Calibration rounds on 2025 accounts** (12 briefs each) before the 50-brief reference set from the
  test period was run. Round 3 (prompt v3, facts in plain words) came after a review by a separate AI agent found field
  names such as `chance_of_notice_90d_pct` copied into the briefs; the reference set was then run again
  (CHANGELOG).
- **Pluggable brain:** Anthropic API, Claude Code CLI, or replay of saved
  outputs. CI and the demo replay; `make eval` checks the replay matches the committed numbers.

## Consequences

- The number check is loose: a number passes if it appears anywhere in the facts given to the model. It stops
  invented figures such as "a 40% drop" when no 40 is in the facts, but a small number copied from the wrong
  line (a 3 from another field) would pass. Tying each number to its source field is the next step. The check
  also cannot catch a wrong conclusion drawn from right facts (no human graded the briefs one by one).
- Field names and codes (words with underscores) in the text fail the check, so a CSM never reads
  "hr_lead" or "chance_of_notice_90d_pct".
- The check is strict about digits but not about words: "two" is not checked.
