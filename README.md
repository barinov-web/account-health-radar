# Account Health Radar

**Early churn warnings for a B2B SaaS Customer Success team, with the reasons behind every score. Each warning comes with a pre-call brief with checked quotes and a suggested playbook; the same data feeds QBR drafts, HubSpot and Slack.**

[![Live demo](https://img.shields.io/badge/Live_demo-open-4b3a9c?style=for-the-badge)](https://barinov-web.github.io/account-health-radar/)
[![CI](https://github.com/barinov-web/account-health-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/barinov-web/account-health-radar/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776ab)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

https://github.com/user-attachments/assets/aaa6fb95-cd65-4a02-b954-4371d3126c5d

*A walkthrough of the demo (under 2 minutes), with subtitles. The voice-over is generated with ElevenLabs. If it does not play here, [open the video](https://barinov-web.github.io/account-health-radar/video/walkthrough.mp4).*

## In short

- **Problem.** Eight CSMs look after 1,200 client companies. The signs that a client is about to leave are spread over five tools, and nobody reads them all every week. By the time a client gives notice, it is too late.
- **What changes.** Every Monday each account gets a health score from 0 to 100, and every point lost has a reason with its source: a ticket, an invoice, a sentence from an e-mail. Accounts at risk get a playbook, a one-page brief for the call and an alert to their CSM.
- **Measured on the future.** The radar was tuned on 2025 and tested once on 2026. Of the clients who later gave notice, 65% were flagged at least 30 days ahead, and 80% were At-risk at their last weekly score before the notice (median warning: 65 days). A common "logins down, tickets up" rule caught 31%, a random list 15%.
- **AI writes, code checks.** Claude writes the pre-call briefs and QBR drafts. Code checks every number against the data and every quote word for word: 128 of 128 quotes were found, and 47 of 50 test briefs passed every check.
- **Cost.** About $1.30 a week for the AI model at this size. Processing only, without hosting and integration.
- **What a pilot needs.** One to two years of the team's own history (product use, tickets, invoices, CRM notes), so the radar can be tested on it the same way, before any CSM changes how they work.
- **Limits.** The client base is synthetic, so these numbers are an upper bound. Part of the result is built into the data: a client who leaves writes about notice or price shortly before. Details are in [Limitations](#limitations--next-steps).

[![A client from the test period: health score before its notice, the radar's first At-risk flag 82 days ahead, and the real reason revealed](docs/img/case.png)](https://barinov-web.github.io/account-health-radar/#/case/A0624)

The demo opens in the browser and needs no install, no account and no API key. It has six parts:

- the accounts list for this week, with status, reasons and playbook;
- an account card: health over time, why this score, a pre-call brief, the HubSpot fields and the Slack alert;
- a weekly digest for the head of CS;
- QBR drafts;
- **"Seen in advance?"**: every client that left in the test period, with the real reason revealed next to what the radar showed at the time;
- a quality page: how it was measured, against which baselines, and what went wrong.

---

## The problem

Scenario: Płacolot, a Polish online payroll and HR service, has about 1,200 client companies, from 10 to 2,000 employees. Eight CSMs look after about 150 accounts each. A client can leave at its yearly renewal by giving notice one to three months before it. By the time a CSM hears the word "wypowiedzenie" (notice), it is usually too late.

The warning signs are spread over five tools:

- **Product:** fewer logins, a module the client pays for but no longer opens, fewer employees on the payroll.
- **Payroll runs:** corrections, late runs, a ZUS declaration rejected.
- **Helpdesk:** tickets on payroll days, tickets that wait for a week, a client who chases an answer.
- **Billing:** invoices paid later and later.
- **CRM and e-mail:** a new HR lead, a question about a full data export, "how many months in advance do we have to notify you?"

Nobody reads all of it for 150 accounts every week.

## What it does

| Step | What happens |
| --- | --- |
| **Weekly score** | Every Monday each account gets a health score from 0 to 100. 16 signals take points away or give them back, and each says what it saw, with the ticket or message id behind it. A signal only uses data from before that Monday; a test checks this. |
| **Message topics** | E-mails, call notes and NPS comments are tagged with topics: price, another tool, data export, ending the contract, payroll errors, slow support, new owner and 9 more. **Topics, never emotions.** Personal data is masked before any text goes to the model. Claude Haiku 5.5 does the tagging; a keyword list is the no-AI comparison. |
| **Status and alerts** | At-risk / Neutral / Healthy, the statuses HubSpot's own health score uses. At-risk is the lowest 7% of scores on past data. The CSM gets a Slack or Teams alert when an account enters At-risk, or loses 25+ points in four weeks and is not Healthy: 37 alerts a week on average, about 5 per CSM. |
| **Chance of notice** | A second number: the chance of a notice in the next 90 days, set on past data and checked on the future. |
| **Playbook** | Plain rules pick one of 9 playbooks from the biggest reasons, and each needs its own trigger: payroll stabilisation, onboarding a new contact, right-size the plan, value review, billing check, adoption plan, support recovery, accounting-office conversation, check-in. A decision-maker call is added when the client already writes about notice, export or another tool. |
| **Pre-call brief** | Claude Sonnet 5.5 writes a one-page brief for the CSM: what changed, quotes from the client's own messages and tickets, questions to ask. It sees only what was known on the day of the call. Code then checks every number, quote and source, and that no emotion words or internal field names slipped in. |
| **QBR draft** | For a quarterly business review: the tables come from the data; the AI writes the text around them and may use only those numbers. Code checks that. |
| **CRM and chat** | HubSpot company properties (`radar_health_score`, `radar_health_status`, `radar_churn_chance_90d`, `radar_top_reasons`, `radar_playbook`) in the batch-update format, a Slack Block Kit message and a Teams Adaptive Card. The default is a dry run: payloads are written to files. `--send` posts them. |
| **Weekly digest** | For the head of CS: status counts and ARR per status, new At-risk accounts, renewals that are not Healthy. Plain code, no AI. It groups accounts, **never ranks CSMs**. |

The 16 signals and their weights are listed in the [technical notes](docs/technical.md#the-16-signals).

## Results

The client base is **synthetic**: a generator builds 2 years of it, and the real reason for every churn is known but hidden from the radar ([ADR 0001](docs/adr/0001-synthetic-world-with-a-hidden-truth.md)). The test is split **by time**, the way a CS team would use the radar: rules and thresholds were tuned on 2025, frozen, then tested once on 2026. The test has 80 clients who gave notice from April to November 2026.

| Method | Leavers At-risk before the notice | Flagged 30+ days ahead | Median warning time | More leavers than average in the riskiest 10% |
| --- | ---: | ---: | ---: | ---: |
| **Radar: rules + AI topics** (default) | **80%** (64 of 80) | **65%** | **65 days** | **6.6×** |
| Rules + keyword topics (no AI) | 76% | 56% | 51 days | 5.5× |
| Rules without message topics | 66% | 50% | 59 days | 5.1× |
| Common rule: logins −30% and tickets up | 31% | 11% | 21 days | 2.9× |
| Random list | 15% | 0% | 6 days | 1.1× |
| Logistic regression on the same 16 signals (check) | 90% | 76% | 71 days | 7.5× |

Every method may flag the same number of accounts: 7% a week, about 84 of 1,192.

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

[!["Seen in advance?": every leaver of the test period, the real reason next to what the radar showed](docs/img/cases.png)](https://barinov-web.github.io/account-health-radar/#/cases)

**What the numbers mean**

- **Most flags are not leavers.** 22% of At-risk flags were followed by a notice within 90 days; 74% had none even within 180 days. A CS team would call these clients anyway: the cost of a false alarm is a call, not a lost client. A random list gets one real leaver in 36 flags, the radar one in 4.5.
- **Message topics matter most.** Without them the radar catches 66% instead of 80%. Part of this is built into the data, as noted above.
- **A statistical model is better, and the radar still uses rules.** Logistic regression caught 90%. The default stays with rules, because a CSM can read and argue with "−24: one ticket escalated, 2 reminders" ([ADR 0002](docs/adr/0002-transparent-rules-first.md)). A team with real data could switch.
- **Price churn and silent churn are hard.** Clients who leave over price often say nothing until the renewal; the radar caught 4 of 10.
- **AI texts are checked, not trusted.** Pre-call briefs: 1,614 of 1,617 numbers found in the data, 128 of 128 quotes found word for word, 47 of 50 briefs passed every check (the three others worked out a number of their own). Briefs for this week: 80 of 87 passed, 248 of 248 quotes found. QBR drafts: 7 of 8 passed.

All measurements, including topic tagging accuracy, the chance of notice and false alarms by cause, are in the [technical notes](docs/technical.md#all-results).

## How it works

```mermaid
flowchart LR
    A["Product use, payroll runs,<br/>helpdesk, billing, CRM"] --> C["16 signals<br/>as of Monday, no future data"]
    B["E-mails, call notes,<br/>NPS comments"] --> M["Mask personal data"] --> T["AI topic tagger<br/>(Haiku 5.5)"] --> C
    C --> S["Health score 0-100<br/>+ reasons with sources"]
    S --> P["Status + chance of notice<br/>thresholds set on the past"]
    P --> PB["Playbook<br/>plain rules"]
    P --> AL["Alert to the CSM<br/>Slack / Teams"]
    P --> CRM["HubSpot properties<br/>radar_*"]
    P --> D["Weekly digest<br/>no AI, no CSM ranking"]
    PB --> BR["Pre-call brief / QBR draft<br/>(Sonnet 5.5)"]
    BR --> CK{"Checks in code<br/>numbers, quotes, sources"}
    CK --> CSM["The CSM decides<br/>and talks to the client"]
```

## Principles

- **Topics, never emotions.** The radar reads what a client wrote about (price, export, slow support), not how they "feel". The EU AI Act bans emotion recognition from biometric data at work and treats many systems that judge people as high-risk; reading text by topic stays well away from that line ([ADR 0004](docs/adr/0004-topics-not-emotions-people-decide.md)).
- **Every point has a reason.** Each signal says what it saw, with the ticket or message id. A CSM can disagree with a number and see where it came from.
- **The radar never writes to clients.** Alerts go to the CSM; briefs, playbooks and QBR drafts are for the CSM to use or ignore.
- **It scores accounts, never people.** No CSM ranking, no "CSM performance" view.
- **AI writes, code checks.** A brief that fails a check reaches the CSM with a warning and the failed points marked ([ADR 0005](docs/adr/0005-ai-writes-code-checks.md)).
- **Personal data is masked first.** Names, e-mails, phones, PESEL, NIP and IBAN are masked before any model call and in the logs; logs are kept 90 days.

## Limitations & next steps

- **Synthetic data.** Real usage, tickets and e-mails are messier, and part of the result is built into the data. These numbers are an upper bound for the method, not a forecast for a real company. A pilot would start by testing the radar on 1-2 years of the team's own history, with the same time split.
- **Changes after the test.** The scores and test numbers come from the frozen setup. Some things around them changed after the first test run: a stricter leaver measure, a bug fix in the playbook rules, and data fixes that moved only the keyword comparison row. Each is listed, with what it moved, in the [technical notes](docs/technical.md#changes-after-the-test).
- **The weekly score jumps.** One escalated ticket takes 24 points away, whatever the size of the client, and about a quarter of the At-risk list is new each week. Size-adjusted ticket signals and smoothing over two weeks would calm it; they would be judged on a new period, not on this test.
- **Briefs were checked by code, not graded by people.** The checks catch invented numbers and quotes, not a weak question or a wrong emphasis.
- **The playbook rules see less than the brief.** They read message topics from the last 90 days; the brief reads 120 days. So a brief can name a cause the playbook missed: on the first account of the demo list (A0863) the brief points to the client's e-mail about moving payroll to an accounting office, 97 days old, while the rules suggest an adoption plan. The CSM sees both.
- **Masking uses patterns**, not a model. A person who is not in the CRM, or a short surname mentioned alone, is not caught.
- **Not built yet:** a real HubSpot portal and Slack workspace (the payloads follow their documented formats and are written to files), login and roles, a feedback button for CSMs ("this alert was useful / not"), and monitoring for drift.

## Run it yourself

It runs on a laptop in about 2 minutes, with no account or API key: it replays the saved model outputs, reruns the held-out test, checks that the numbers match and rebuilds the demo. Steps, commands, the repository map and the design decisions are in the [technical notes](docs/technical.md#quick-start).

## How this was built

Built with the help of AI (Claude Code). I set the goals, designed the logic, the test on the future and the checks, and reviewed and tested the results.

One example of what the tuning on 2025 changed: most false alarms on "employees" were hotels, restaurants and farms losing seasonal staff after the summer, so the signal now compares each client with its own sector in the same weeks ([ADR 0003](docs/adr/0003-calibration-changed-the-rules.md)).

## About this project

**Demo scenario: fictional company, synthetic data.** Płacolot is an invented company: no company or product of this name was found in the Polish court register (KRS) or on the web. Its clients, their people, messages and tickets are generated by code with a seed. Client names are made of random syllables. Contact e-mails use the reserved `.example` domain, phone numbers start with +48 999, and PESEL and NIP numbers fail their checksums. The project was made as a portfolio case study.

Polish payroll facts used in the data (checked on 1 December 2026): the minimum wage of 4,806 PLN from January 2026 (Dz.U. 2025 poz. 1242); PIT-11 and PIT-4R due to the tax office on 2 February 2026; ZUS contributions due on the 15th or 20th; the new rules on counting length of service (Dz.U. 2025 poz. 1423), for private employers from 1 May 2026. Industry context: private B2B SaaS companies with yearly contracts of $25,000-50,000 keep a median 102% of their revenue a year, upsell included ([SaaS Capital, 2025](https://www.saas-capital.com/research/saas-retention-benchmarks-for-private-b2b-companies/)); HubSpot's own health score uses the statuses Healthy, Neutral and At-risk ([HubSpot](https://knowledge.hubspot.com/help-desk/customize-a-health-score-in-the-customer-success-workspace)).

[Technical notes](docs/technical.md) · [CHANGELOG](CHANGELOG.md) · [MIT License](LICENSE) · Author: [Dmytro Barinov](https://www.linkedin.com/in/dmytro-barinov-headpills)
