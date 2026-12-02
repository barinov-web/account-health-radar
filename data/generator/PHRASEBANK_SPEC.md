# Phrase bank spec (customer messages for the synthetic data)

The generator builds every customer e-mail, CSM call note, NPS comment and support ticket from short
sentences in this phrase bank. Each sentence carries the **topic** it expresses, so the right topic labels
of every generated message are known in advance (they are the answer key for the topic tagger).

## Scenario

A fictional Polish online payroll and HR service (B2B SaaS, sold as a yearly subscription). About 1,200
client companies with 10 to 2,000 employees. The people who write are the client's HR or payroll lead,
a chief accountant, an office manager, the owner or a finance manager. They write to their Customer
Success Manager (CSM) or to support, **in Polish**, in plain business language, sometimes with typos-free
but informal phrasing. Payroll is monthly; the busy days are the last days of the month and the first
days of the next one; January to early March is the season of annual tax forms (PIT-11, PIT-4R).

## Topics

A topic is **what the text is about**, never how the writer feels. Do not write labels or sentences about
emotions ("angry", "frustrated customer"); a complaint is labelled by its subject (for example
`support_delay`), not by mood.

| id | Topic | Label it when the sentence... |
| --- | --- | --- |
| `price` | Price or budget | raises the cost of the subscription as a concern, asks for a discount, compares the renewal price, says the budget is being cut. Asking the price of an extra module *in order to add it* is `expansion`, not `price`. |
| `competitor` | Another tool | says they look at, got an offer from, or are being pushed toward another payroll/HR program or provider. No real brand names: write "inny program", "system, z którego korzysta nowa księgowa", "oferta innego dostawcy", or "System A" / "System B". |
| `export` | Full data export | asks for a full export of their data, an archive of all employee records, what happens to the data after the contract ends. A routine export (bank transfer file, a report to Excel) is **not** `export`. |
| `cancellation` | Ending the contract | asks how to give notice, about the notice period, says they will not renew, asks to end the contract. |
| `payroll_error` | Payroll calculated wrong | net pay, overtime, sick pay, deductions or a whole payroll run calculated wrong or late, payslips wrong. |
| `zus_rejected` | Social-security filing problems | a ZUS declaration (deklaracja rozliczeniowa, raporty) rejected or with errors, problems sending via PUE ZUS, e-ZLA sick notes not arriving. |
| `law_change` | Legal change question | asks whether the system already handles a 2026 change: minimum wage 4806 zł from 1 January 2026, new rules counting periods of work into seniority (staż pracy), annual forms PIT-11/PIT-4R. A question only. |
| `support_delay` | Slow support | a ticket waits days, nobody answers, they had to write several times, asks to escalate. |
| `contact_change` | New contact person | the person who ran payroll left or changes role, a new person takes over, asks for the handover. |
| `downsizing` | Fewer employees | closing a branch or plant, lay-offs, fewer people on the payroll, restructuring. |
| `outsourcing` | Moving payroll to an accounting office | plan to hand payroll to an external accounting office (biuro rachunkowe), the office would do it in its own software. |
| `ownership_change` | New owner | the company was bought, merged into a group, the group decides on tools centrally. |
| `expansion` | Growing with us | more employees on the payroll, a new company in the group, wants an extra module (PPK, leave, e-files), asks for a quote to add something. |
| `praise` | Positive feedback | thanks, says something works well, recommends. |
| `training` | Help to use it | asks for training, onboarding help, a call to show a feature, a new person needs to learn the system. |
| `billing` | Invoices and payments | invoice question, wrong invoice data, a payment will be late, payment confirmation. |

## Kinds of text

1. **`email`**: one sentence written by the client in the first person ("Chcielibyśmy...", "Mam pytanie...").
   The generator adds the greeting, sign-off and signature, so sentences have no greeting.
2. **`note`**: one sentence of a CSM call note, third person, about what the client said
   ("Klientka wspomniała, że...", "Według pana prezesa..."). Notes describe what was said, never judge the CSM.
3. **`distractor`**: a sentence that **contains a word that looks risky but is not that topic**, for example
   "eksport przelewów do banku" (routine, not `export`), "cena obiadów w stołówce" (not `price`),
   "nowa wersja programu do faktur" (not `competitor`), "wypowiedzenie umowy jednego pracownika — jak to
   wprowadzić?" (a how-to about an employee's notice, not `cancellation`). Topic: none, or a neutral
   topic such as `training`. These test the tagger against keyword traps.
4. **`ticket`**: a support ticket: subject (max 8 words) and body (1-2 sentences), with a helpdesk category.

Each sentence has a split: half `calib` (used to tune the tagger), half `test` (used only after the tagger
is frozen). Within a topic, `calib` and `test` sentences must use **different wording** (not just a changed
number), so the test checks unseen phrasings. Make about a third of each topic's sentences **indirect**
(the topic is clear to a person but the obvious keyword is missing: "musimy szukać oszczędności na każdej
licencji" for `price`; "Pani Ania od nas odchodzi z końcem miesiąca" for `contact_change`).

A sentence may carry two topics when that is natural ("Po przejęciu przez grupę mamy przejść na ich
program kadrowy" = `ownership_change` + `competitor`). List all topics that apply. At most 10% of
sentences should have two topics.

## Slots

Sentences may use only these slots; the generator fills them:

`{n_emp}` number of employees (e.g. 140), `{n_less}` how many fewer, `{month}` Polish month name in the
locative or nominative as the sentence needs (write `{month_loc}` for "w listopadzie" form or `{month_nom}`
for "listopad"), `{day}` day of month, `{ticket}` a ticket number like "#48213", `{pct}` a percent number
without the % sign, `{module}` a module name (one of: "PPK", "urlopy", "e-akta", "PIT-11", "portal pracownika"),
`{amount}` an amount in zł without the currency.

Keep numbers in slots, not hard-coded, except the legal facts (4806 zł, PIT-11, 2026).

## Output format

JSON, UTF-8:

```json
{
  "email": [{"id": "price-e01", "split": "calib", "topics": ["price"], "pl": "...", "en": "...", "indirect": false}],
  "note": [{"id": "price-n01", "split": "calib", "topics": ["price"], "pl": "...", "en": "...", "indirect": false}],
  "distractor": [{"id": "d01", "split": "test", "topics": [], "trap": "export", "pl": "...", "en": "..."}],
  "ticket": [{"id": "t-payroll_calc-01", "split": "calib", "category": "payroll_calc", "topics": ["payroll_error"],
              "subject_pl": "...", "subject_en": "...", "body_pl": "...", "body_en": "..."}]
}
```

`en` is a faithful English translation (for the demo), with the same slots.

Ticket categories: `payroll_calc` (calculation wrong), `zus` (ZUS declaration / PUE / e-ZLA),
`import` (importing data, files, bank file), `pit` (PIT-11, PIT-4R, annual forms), `how_to` (how do I...),
`access` (login, users, permissions), `leave` (leave module), `ppk` (PPK module), `integration` (accounting
or bank integration), `bug` (a screen or report does not work). A ticket's `topics` lists the message topic
when there is one (`payroll_calc` → `payroll_error`, `zus` → `zus_rejected`), else `[]`.

## Quality rules

- Natural Polish of a real HR or payroll person; correct diacritics; no English words except product terms.
- No real company, product or person names. No real phone numbers, e-mails, PESEL or NIP numbers.
- No emotions as labels; no insults; no medical details about named people.
- Each `id` unique; every `pl` sentence has an `en` with the same slots.
