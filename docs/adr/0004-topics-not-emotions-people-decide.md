# ADR 0004: Topics, not emotions; the radar informs, people decide

Status: accepted · 2026-12-01

## Context

CS platforms advertise "sentiment" and "tone" of client e-mails. The EU AI Act forbids inferring emotions
of people at work from biometric data (Article 5(1)(f)); text analysis is outside that article in my
reading, but scoring people's feelings is still the wrong design for a CS tool, and analysing the CSMs' own
e-mails or performance would be monitoring of employees. Client contacts are people even in B2B (GDPR).

## Decision

- **Topics, not mood.** The tagger labels what a message is about (price, another tool, data export,
  notice, payroll errors, ZUS problems, slow support, new contact, downsizing, accounting office, new owner,
  growth, praise, training, invoices, 2026 law questions). Prompts forbid labels about emotions; brief and
  QBR checks flag emotion words (`ahr.briefs.EMOTION_WORDS`).
- **Accounts, not people.** No score for client employees, no comparison or ranking of CSMs; the digest
  groups accounts by status. The CSMs' own e-mails are not analysed; call notes are tagged only for what
  the client said.
- **Nothing goes to the client.** Alerts and briefs go to the account owner; QBR drafts are drafts. Slack
  and Teams messages say so.
- **Masking before any model call** and in logs: contact names (from the CRM list, in their Polish case
  forms, plus a first-name pattern), e-mails, phones, PESEL, NIP, IBAN. Logs are deleted after 90 days (`ahr purge`).

## Consequences

- The radar cannot say "the client sounds angry". It can say "the client asked about the notice period"
  and quote it, which is easier to act on and to verify.
- Masking by patterns misses names it does not know, for example a person who is not in the CRM, or a short
  surname mentioned alone. A real deployment would add a named-entity model and review samples of masked text.
