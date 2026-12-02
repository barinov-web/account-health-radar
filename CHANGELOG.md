# Changelog

## [1.1.0] - 2026-12-02

- **Walkthrough video** (under 2 minutes, subtitles, voice-over generated with ElevenLabs) in the README and on the demo's About page; the scripts that made it are in `video/`.
- **Slack alert** shows the health a week ago and four weeks ago. The alert fires on either change, and the account at the top of the list showed only "was 0" although it had lost 58 points in four weeks.
- Demo wording about how it was built matches the README.

## [1.0.0] - 2026-12-02

First public version.

### What it does
- Synthetic client base of a Polish payroll and HR SaaS (`ahr generate`, seed 20261201): 1,440 companies over 104 weeks, with the real reason for every churn kept apart in `data/truth/`.
- Weekly health score from 16 signals, each with a plain sentence and its sources; At-risk / Neutral / Healthy; a 90-day chance of notice; 9 playbooks chosen by rules.
- Message topics tagged by a model (Anthropic API, Claude Code CLI or replay of saved outputs), with a keyword list as the no-AI comparison. Personal data is masked before any model call.
- Pre-call briefs and QBR drafts written by the model and checked in code: numbers, quotes, sources, emotion words, internal field names.
- HubSpot properties, Slack and Teams alerts (dry run by default), a weekly digest that never ranks CSMs.
- Evals with a quality gate in CI, a static demo for GitHub Pages, five ADRs.

### How it was tested
1. Calibration on 2025, two rounds: logins instead of active users, employees compared with the same sector, points ×3, bands set by an alert budget ([ADR 0003](docs/adr/0003-calibration-changed-the-rules.md)).
2. Rules, thresholds, prompts and the probability mapping frozen in `results/models/final.json`.
3. One run on 2026: 80% of leavers At-risk before the notice, 65% at least 30 days ahead.

### Changed after the first test run, and what it moved
- **Leaver measure.** "At-risk at any time in 120 days" flattered even a random list; replaced with "At-risk at the last score before the notice". Rules were not touched.
- **Playbook rules.** A scale bug fixed (match 46 → 51 of 60), then each playbook got its own trigger (still 51 of 60). Scores did not change.
- **Briefs.** A review by a separate AI agent found internal field names and facts dated after the call in the briefs. Fixed; prompt v3 calibrated again on 2025 accounts; briefs and QBR drafts written again.
- **Data fixes:** renewal dates, contact dates, ticket and e-mail texts that did not fit their date, one client name that matched a real company. No extra random draws. They moved only the keyword comparison row (30+ days ahead 55% → 56%).
- **Calibration table** made the same on Linux and macOS (stable sort for tied chances).
- **Demo:** a brief for every account At-risk this week (it was the 20 largest).
- **Replay check made stricter.** It compared only the numbers in the facts behind each brief, so wording changes in the data went unnoticed. It now compares the whole facts, for briefs and QBR drafts. The 75 briefs whose facts had changed were written again with the same frozen prompt: the reference set went from 46 to 47 of 50 passing every check.
