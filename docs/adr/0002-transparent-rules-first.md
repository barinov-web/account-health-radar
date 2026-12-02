# ADR 0002: Transparent rules first; a learned model only as a check

Status: accepted · 2026-12-01

## Context

CS teams act on a health score only if they trust it. A CSM who sees "At-risk" must be able to say why
in one sentence and check it in the CRM. Vendors offer both rule-based scores (weights a CS lead sets) and
trained models.

## Decision

- **Health = 100 minus the points each of 16 signals takes away.** Weights come from the research brief
  (`config/health_rules.toml`): active use, employees on the payroll, payroll runs with problems, tickets on
  payroll days, slow tickets, ZUS rejections, unused modules, overdue invoices, NPS, a new HR lead, message
  topics, onboarding, meetings, renewal soon (amplifies the rest), growth (gives points back), accounting
  office channel. Each signal returns one plain sentence built only from its own numbers.
- **Bands by alert budget,** set on 2025 only: At-risk = lowest 7% of scores (about 10 accounts per CSM),
  Neutral = the next 13%.
- **A logistic model on the same 16 signals** is trained on 2025 and reported next to the rules.
- **The playbook is chosen by rules** from the reasons (`ahr.playbooks`), never by the AI.

## Consequences

- On the 2026 test the logistic model ranks better than the hand-set weights (lift 7.5× vs 6.6× in the
  riskiest 10%; 76% vs 65% of leavers flagged 30+ days early). I kept the rules as the default: every
  point is a sentence a CSM can verify, a CS lead can change a weight without retraining, and the model
  was fitted on one synthetic year. The next step is to use the model's coefficients to re-weight the
  rules (rules v3), and to judge that change on a new period, not on this test.
- The score has no memory: a single bad week moves it. Smoothing over two weeks is a candidate for v3.
