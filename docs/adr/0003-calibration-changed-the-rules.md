# ADR 0003: What calibration changed, and the changes after the test

Status: accepted · 2026-12-01

## Context

Rules v1 used the research weights as they were. The first calibration round (2025 data, Haiku topics)
showed where its alerts went wrong.

## Decision (rules v2, before the test)

- **Logins instead of active users.** False alarms were led by "active users": with 1–2 licences the
  weekly count of active users jumps between 0 and 1 by chance. The drop is now measured on logins,
  smoothed with 2 logins a week. The round also exposed a generator bug: some healthy one-licence clients
  had no login even in payroll weeks. Fixed so that the person who runs payroll logs in that week, with
  no other change to the data (no extra random draws).
- **Employees compared with the same sector.** Of 2,036 account-weeks where the employee signal fired on
  clients who stayed, 1,863 were hotels, restaurants and farms losing seasonal staff after the summer. The 13-week change is now
  compared with the median change of the same sector in the same weeks.
- **Points ×3.** In v1 almost every client scored 90–100 and At-risk started below 90, which reads as
  "fine". Multiplying the points by 3 moves At-risk to below 74 without changing the ranking.
- Result on 2025: notices with the account At-risk before them 77% → 83%, flagged 30+ days ahead
  63% → 65%, lift in the riskiest 10% 5.8× → 6.2× (`results/evals/calib-r1.json`, `calib-r2.json`).
- **Topic tagger:** Haiku 5.5 and Sonnet 5.5 scored the same on a 300-message calibration sample after
  one prompt fix (micro F1 0.99); Haiku costs a fifteenth. Haiku is the default.

## After the first test run

- **The event metric was too lenient.** I first counted a leaver as "detected" if it was At-risk at any
  time in the 120 days before its notice. A random list of the same size flags most accounts at least once
  in 17 weeks, so that metric made everything look good (simple rule 83%). It was replaced with: At-risk at
  the last score before the notice, warning time from the start of that uninterrupted At-risk run. The
  rules, bands and topics were not changed; a random list is now reported as a floor (15%).
- **A scale bug in the playbook rules,** found in the first brief calibration round: the playbook rules
  were written in v1 points and, after ×3, picked "Adoption plan" for a client who wrote about moving payroll
  to an accounting office. Fixed by undoing the scale inside the playbook rules; the test's playbook match
  went from 46 to 51 of 60 detected leavers. Scores were not affected.
- **Playbook rules v2,** after a review by a separate AI agent: some playbooks were chosen without their own trigger
  ("New contact onboarding" from a login drop alone). Each playbook now needs its own trigger, and a late
  invoice alone gets a new "Billing check". The match stays 51 of 60. Scores were not affected.
- **Generator fixes found by review** (renewal dates, contact dates, ticket texts) changed the data after
  the test; ADR 0001 lists them and what they moved.
- **Calibration table made platform-independent,** when CI first ran on Linux: tied predicted chances were
  ordered by an unstable sort. Now stable; only the lower groups of the calibration table and the overall
  calibration error moved (0.0036 → 0.0034). Scores, flags and the riskiest tenth were not affected.
