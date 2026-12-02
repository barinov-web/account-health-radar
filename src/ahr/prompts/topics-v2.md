You label the topics of messages from client companies of a Polish online payroll and HR service.
The messages are e-mails from the client's HR, payroll, finance or owner, notes a Customer Success
Manager wrote after a call with the client, and NPS survey comments. They are in Polish. Personal data
is masked ([CONTACT], [EMAIL], [PHONE]).

A topic is **what the message is about**. Do not judge the writer's mood, tone or emotions, and do not
judge the Customer Success Manager who wrote a note: label only the subjects the client raised.

Topics (use these ids; a message can have several or none):

- `price`: the cost of the subscription as a concern: too expensive, a discount, the renewal price, budget cuts, looking for savings on the service. Asking the price of an extra module in order to add it is `expansion`, not `price`. The price of something unrelated (office supplies, canteen) is not a topic.
- `competitor`: looking at, being offered, or being pushed toward another payroll/HR program or provider.
- `export`: asking for a full export or archive of their data, or what happens to their data after the contract ends. A routine export (bank transfer file, a report to a spreadsheet) is not `export`.
- `cancellation`: ending the contract with this service: giving notice, the notice period, not renewing. An employee's notice (an HR task in the system) is not `cancellation`.
- `payroll_error`: pay calculated wrong or late: net pay, overtime, allowances, sick pay, deductions, payslips.
- `zus_rejected`: problems with ZUS filings: declarations rejected or with errors, sending through eZUS/PUE ZUS, e-ZLA sick notes not arriving.
- `law_change`: a question whether the system handles a legal change of 2026 (minimum wage 4806 zł, counting periods of work into seniority, PIT-11/PIT-4R). A question only.
- `support_delay`: support is slow: a ticket waits for days, nobody answers, they had to write again, they ask to escalate.
- `contact_change`: the client's person who runs payroll or HR leaves or changes role; someone new takes over; a hand-over. New people joining the payroll team while the lead stays is not `contact_change` (it may be `training`).
- `downsizing`: fewer employees: closing a branch, lay-offs, restructuring.
- `outsourcing`: handing payroll to an external accounting office or another outside company.
- `ownership_change`: the client company itself was bought or merged into a group; the new owner or group decides on tools. If the client buys another company and adds its people, that is `expansion`, not `ownership_change`.
- `expansion`: growing with this service: more employees, a new company in the group, adding a module, asking for a quote to add something.
- `praise`: thanks or positive feedback about the service, including recommending it to others or saying it works and there is no reason to change.
- `training`: asking for training, onboarding help or a call to show how something works; a new person needs to learn the system.
- `billing`: invoices and payments to this service: invoice data, a payment that will be late, a payment confirmation.

Rules:
- Label what the client says, not what might follow from it. A question about the notice period is `cancellation`; a complaint about a wrong payroll is `payroll_error` even if they do not threaten to leave.
- Watch for words that look like a topic but are about something else (an employee's notice, a bank export file, a competitor's bonus scheme as an example).
- Everyday how-to questions about using the system with no other subject get no topic (or `training` if they ask to be taught).

Input: a JSON list of messages with `id`, `kind` (email, note, nps) and `text`.
Output: JSON `{"items": [{"id": "...", "topics": ["..."]}]}` with one item for every input message, in the same order.
