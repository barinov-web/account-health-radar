"""The 16 health signals, computed for one account "as of" a scoring date.

Rule for every signal: it may only use what the company knew before the scoring Monday (data up to the
Sunday before). A ticket closed later is still open on the scoring date; a payroll run counts only a few
days after it ran (corrections come in after the run); a usage week counts only once it is over.

Each signal returns a risk between 0 (no risk) and 1 (full risk), the numbers behind it and one plain
sentence. The sentence uses only those numbers, so the briefs can be checked against them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from .world import AccountData, d2i, i2d, sector_change

SIGNAL_LABELS = {
    "usage": "Logins", "employees": "Employees on payroll", "payroll_quality": "Payroll runs",
    "payday_tickets": "Tickets on payroll days", "open_tickets": "Slow tickets", "zus_import": "ZUS and imports",
    "modules": "Modules in use", "overdue": "Invoices overdue", "nps": "NPS", "contact_change": "New contact person",
    "risk_topics": "Topics in messages", "onboarding": "Onboarding", "meetings": "Meetings",
    "renewal": "Renewal soon", "expansion": "Growth", "bureau": "Through an accounting office",
}
MODULE_NAMES = {"ppk": "PPK", "leave": "leave", "e_files": "e-files", "portal": "employee portal"}
# plain words for the codes in the data, used wherever text reaches a model or a person
SECTOR_LABELS = {"manufacturing": "Manufacturing", "retail": "Retail", "logistics": "Transport & logistics",
                 "construction": "Construction", "hospitality": "Hotels & restaurants",
                 "agriculture": "Agriculture & food",
                 "healthcare": "Healthcare", "it_services": "IT & business services", "education": "Private education",
                 "professional": "Professional services"}
CATEGORY_LABELS = {"how_to": "how-to question", "payroll_calc": "payroll calculation", "zus": "ZUS / eZUS",
                   "import": "data import", "pit": "PIT forms", "access": "user access", "leave": "leave module",
                   "ppk": "PPK", "integration": "integration", "bug": "bug"}
ROLE_LABELS = {"hr_lead": "HR and payroll lead", "finance": "chief accountant", "owner": "owner",
               "office": "office manager", "csm": "our CSM (call note)"}
KIND_LABELS = {"email": "e-mail", "note": "call note", "nps": "NPS answer"}
CHANNEL_LABELS = {"direct": "direct client", "bureau": "served through an accounting office"}
RUN_STATUS_LABELS = {"on_time": "on time", "late": "run after the pay date", "not_run": "not run in the system"}
ZUS_STATUS_LABELS = {"accepted": "accepted", "pending": "not answered yet", "rejected": "rejected",
                     "not_sent": "not sent"}
TOPIC_LABELS = {
    "price": "price", "competitor": "another tool", "export": "full data export", "cancellation": "ending the contract",
    "payroll_error": "payroll errors", "zus_rejected": "ZUS filing problems", "law_change": "2026 law changes",
    "support_delay": "slow support", "contact_change": "new contact person", "downsizing": "fewer employees",
    "outsourcing": "moving payroll to an accounting office", "ownership_change": "new owner",
    "expansion": "growth", "praise": "positive feedback", "training": "training", "billing": "invoices",
}


def _n(k: int, word: str) -> str:
    return f"{k} {word}" + ("" if k == 1 else "s")


def _num(x: float) -> str:
    """A rate for people to read: 2 rather than 2.0, 0.4 stays 0.4."""
    return str(int(round(x))) if abs(x - round(x)) < 0.05 else f"{x:.1f}"


def ramp(x: float, lo: float, hi: float) -> float:
    if hi == lo:
        return float(x >= hi)
    return float(np.clip((x - lo) / (hi - lo), 0.0, 1.0))


@dataclass
class Signal:
    name: str
    risk: float
    text: str = ""
    facts: dict = field(default_factory=dict)
    sources: list = field(default_factory=list)   # ids of tickets / messages / runs behind it


def _weeks(a: AccountData, day: int, first_back: int, last_back: int) -> list[dict]:
    """Usage rows of complete weeks that ended before `day`: from `first_back` weeks back to `last_back`."""
    w_now = day // 7          # the week that starts on the scoring Monday (not complete)
    return [a.weeks[w] for w in range(w_now - first_back, w_now - last_back + 1) if w in a.weeks]


def usage(a: AccountData, day: int, opts: dict | None = None) -> Signal:
    """v1: active users, last 4 weeks vs the 12 weeks before. v2 ("logins"): the drop is measured on logins,
    smoothed with 2 logins a week, because with 1-2 licences the count of active users jumps by chance."""
    opts = opts or {}
    seats = int(a.info["seats"])
    now = _weeks(a, day, 4, 1)
    base = _weeks(a, day, 16, 5)
    if len(now) < 2:
        return Signal("usage", 0.0)
    r_now = np.mean([w["active_users"] for w in now])
    r_base = np.mean([w["active_users"] for w in base]) if len(base) >= 4 else r_now
    level = r_now / seats
    if opts.get("metric") == "logins":
        l_now = np.mean([w["logins"] for w in now])
        l_base = np.mean([w["logins"] for w in base]) if len(base) >= 4 else l_now
        k = opts.get("smooth", 2.0)
        drop = 1 - (l_now + k) / (l_base + k)
        risk = max(ramp(drop, 0.25, 0.65), ramp(0.3 - level, 0.0, 0.25))
        text = (f"{_n(round(l_now), 'login')} a week in the last 4 weeks (the 12 weeks before: {l_base:.0f}); "
                f"{_num(r_now)} of {_n(seats, 'licensed user')} active per week.")
        return Signal("usage", risk, text, {"logins_now": round(float(l_now)), "logins_before": round(float(l_base)),
                                            "active_now": round(float(r_now), 1), "seats": seats,
                                            "drop_pct": round(100 * drop)})
    drop = 1 - r_now / r_base if r_base > 0 else 0.0
    risk = max(ramp(drop, 0.15, 0.6), ramp(0.35 - level, 0.0, 0.25))
    text = (f"On average {_num(r_now)} of {_n(seats, 'licensed user')} were active per week in the last 4 weeks "
            f"(the 12 weeks before: {_num(r_base)}).")
    return Signal("usage", risk, text, {"active_now": round(float(r_now), 1), "active_before": round(float(r_base), 1),
                                        "seats": seats, "drop_pct": round(100 * drop)})


def employees(a: AccountData, day: int, opts: dict | None = None) -> Signal:
    """v1: employees now vs 13 weeks ago. v2 ("peer_adjusted"): compared with the median change of the same
    sector in the same weeks, so hotels shrinking after the summer season are not a risk by themselves."""
    now = _weeks(a, day, 1, 1)
    then = _weeks(a, day, 14, 13)
    if not now or not then:
        return Signal("employees", 0.0)
    e_now, e_then = now[-1]["employees"], then[0]["employees"]
    change = e_now / e_then - 1
    facts = {"employees_now": e_now, "employees_13w_ago": e_then, "change_pct": round(100 * change)}
    text = f"{e_now} employees on the payroll, {e_then} thirteen weeks ago ({100 * change:+.0f}%)."
    if (opts or {}).get("peer_adjusted"):
        peer = sector_change(a.info["sector"], day // 7)
        adj = (1 + change) / (1 + peer) - 1
        facts["sector_change_pct"] = round(100 * peer)
        if abs(peer) >= 0.03:
            text = text[:-2] + f"; similar companies in the sector: {100 * peer:+.0f}%)."
        change = adj
    return Signal("employees", ramp(-change, 0.10, 0.40), text, facts)


def payroll_quality(a: AccountData, day: int) -> Signal:
    runs = [r for r in a.payroll if d2i(r["run_date"]) <= day - 5][-3:]
    if not runs:
        return Signal("payroll_quality", 0.0)
    bad = [r for r in runs if int(r["corrections"]) >= 2 or r["status"] in ("late", "not_run")]
    not_run = [r for r in runs if r["status"] == "not_run"]
    risk = 1.0 if not_run else min(1.0, len(bad) / 2)
    parts = []
    for r in bad:
        if r["status"] == "not_run":
            parts.append(f"{r['period']}: not run in the system")
        else:
            s = f"{r['period']}: {_n(r['corrections'], 'correction')}"
            if r["status"] == "late":
                s += ", run after the pay date"
            parts.append(s)
    text = (f"{len(bad)} of the last {len(runs)} payroll runs had problems ({'; '.join(parts)})." if bad
            else f"The last {len(runs)} payroll runs went through without problems.")
    return Signal("payroll_quality", risk, text, {"bad_runs": len(bad), "runs": len(runs), "not_run": len(not_run)},
                  [f"payroll:{r['period']}" for r in bad])


def payday_tickets(a: AccountData, day: int) -> Signal:
    o, w = a.t_open, a.t_window
    recent = int(np.sum((o >= day - 60) & (o < day) & w))
    hist = int(np.sum((o >= day - 240) & (o < day - 60) & w))
    span = min(180, max(day - 60 - a.first_day, 0))
    if span < 60:
        return Signal("payday_tickets", 0.0)
    normal = hist * 60 / span
    ratio = (recent + 1) / (normal + 1)
    risk = ramp(ratio, 1.5, 3.0) if recent >= 3 else 0.0
    text = (f"{_n(recent, 'ticket')} on payroll days (25th to 5th) in the last 60 days; "
            f"normal for this client is {_num(normal)}.")
    return Signal("payday_tickets", risk, text, {"payday_tickets_60d": recent, "normal_60d": round(normal, 1)})


def open_tickets(a: AccountData, day: int) -> Signal:
    o, c, e = a.t_open, a.t_close, a.t_esc
    old_open = (o <= day - 5) & (c > day)
    esc = (e >= day - 60) & (e < day)
    fu = int(np.sum((a.followups >= day - 60) & (a.followups < day)))
    n_old, n_esc = int(np.sum(old_open)), int(np.sum(esc))
    x = n_old + 2 * n_esc + fu
    risk = ramp(x, 1, 5)
    ids = [a.tickets[i]["ticket_id"] for i in np.flatnonzero(old_open | esc)][:6]
    parts = ([f"{_n(n_old, 'ticket')} open for more than 5 days"] if n_old else []) \
        + ([f"{n_esc} escalated in the last 60 days"] if n_esc else []) \
        + ([f"{_n(fu, 'reminder')} from the client in the last 60 days"] if fu else [])
    text = "; ".join(parts) + "." if parts else "No slow tickets, escalations or reminders in the last 60 days."
    return Signal("open_tickets", risk, text, {"open_over_5_days": n_old, "escalated_60d": n_esc, "reminders_60d": fu},
                  ids)


def zus_import(a: AccountData, day: int) -> Signal:
    rej = [r for r in a.payroll if r["zus_status"] == "rejected" and r["zus_sent"]
           and day - 90 <= d2i(r["zus_sent"]) < day]
    o = a.t_open
    imp = int(np.sum((o >= day - 60) & (o < day) & (a.t_cat == "import")))
    risk = min(1.0, 0.7 * len(rej) + 0.15 * max(imp - 1, 0))
    text = (f"{_n(len(rej), 'ZUS declaration')} rejected in the last 90 days; {_n(imp, 'ticket')} about imports in "
            f"the last 60 days.")
    return Signal("zus_import", risk, text, {"zus_rejected_90d": len(rej), "import_tickets_60d": imp},
                  [f"payroll:{r['period']}" for r in rej])


def modules(a: AccountData, day: int) -> Signal:
    paid = [m for m in a.info["modules"].split(";") if m]
    if not paid:
        return Signal("modules", 0.0)
    now = set().union(*[set(w["modules_used"]) for w in _weeks(a, day, 4, 1)] or [set()])
    before = set().union(*[set(w["modules_used"]) for w in _weeks(a, day, 16, 5)] or [set()])
    unused = [m for m in paid if m not in now]
    stopped = [m for m in paid if m in before and m not in now]
    risk = max(ramp(len(stopped), 0, 2), ramp(len(unused) / len(paid), 0.3, 1.0))
    text = (f"{len(paid) - len(unused)} of {_n(len(paid), 'paid module')} used in the last 4 weeks"
            + (f"; stopped: {', '.join(MODULE_NAMES[m] for m in stopped)}." if stopped else "."))
    return Signal("modules", risk, text, {"modules_used": len(paid) - len(unused), "modules_paid": len(paid),
                                          "modules_stopped": len(stopped)})


def overdue(a: AccountData, day: int) -> Signal:
    worst, inv = 0, None
    for r in a.invoices:
        due = d2i(r["due"])
        if due >= day or due < day - 120:
            continue
        paid = d2i(r["paid"]) if r["paid"] else None
        late = (paid - due) if (paid is not None and paid < day) else (day - due)
        if late > worst:
            worst, inv = late, r
    risk = ramp(worst, 10, 45)
    if inv is None:
        return Signal("overdue", 0.0, "Invoices of the last 120 days were paid on time.", {"max_days_late": 0})
    paid_text = "still unpaid" if not inv["paid"] or d2i(inv["paid"]) >= day else "paid late"
    text = f"Invoice {inv['invoice_id']} (due {inv['due']}) {paid_text}: {_n(worst, 'day')} after the due date."
    return Signal("overdue", risk, text, {"max_days_late": worst}, [inv["invoice_id"]])


def nps(a: AccountData, day: int) -> Signal:
    ans = [m for m in a.messages if m["kind"] == "nps" and day - 365 <= d2i(m["date"]) < day]
    if not ans:
        return Signal("nps", 0.0)
    last = ans[-1]
    score = int(last["nps_score"])
    risk = ramp(7 - score, 0, 5)
    return Signal("nps", risk, f"Last NPS answer: {score} out of 10 on {last['date']}.", {"nps": score},
                  [last["message_id"]])


def contact_change(a: AccountData, day: int, tags: dict) -> Signal:
    leads = [c for c in a.contacts if c["role"] == "hr_lead" and c["start"] and day - 120 <= d2i(c["start"]) < day]
    if not leads:
        return Signal("contact_change", 0.0)
    new = leads[-1]
    start = d2i(new["start"])
    handover = False
    for m in a.messages:
        md = d2i(m["date"])
        if start - 30 <= md < day and m["kind"] == "email":
            t = tags.get(m["message_id"], ())
            if ("contact_change" in t and m["from"] != new["contact_id"]) or ("training" in t and md >= start):
                handover = True
    held = [g for g in a.meetings if g["status"] == "held" and start <= d2i(g["date"]) < day]
    if held:
        handover = True
    risk = 0.4 if handover else 1.0
    days_ago = day - start
    text = (f"A new HR/payroll lead since {new['start']} ({_n(days_ago, 'day')} ago); "
            + ("a hand-over or training is on record." if handover else "no hand-over or training on record."))
    return Signal("contact_change", risk, text, {"days_since_change": days_ago}, [new["contact_id"]])


def risk_topics(a: AccountData, day: int, tags: dict, weights: dict) -> Signal:
    seen: dict[str, list] = {}
    for m in a.messages:
        md = d2i(m["date"])
        if day - 90 <= md < day:
            for t in tags.get(m["message_id"], ()):
                if t in weights:
                    seen.setdefault(t, []).append(m["message_id"])
    if not seen:
        return Signal("risk_topics", 0.0)
    risk = min(1.0, math.fsum(weights[t] for t in seen))
    order = sorted(seen, key=lambda t: -weights[t])
    text = "Topics in the last 90 days of messages: " + ", ".join(
        f"{TOPIC_LABELS[t]} ({len(seen[t])})" for t in order) + "."
    srcs = [mid for t in order for mid in seen[t]]
    return Signal("risk_topics", risk, text, {"topics": order}, srcs)


def onboarding(a: AccountData, day: int) -> Signal:
    if not a.onboarding or day - a.first_day > 365 or day - a.first_day < 30:
        return Signal("onboarding", 0.0)
    done = sum(1 for s in a.onboarding if s["completed"] and d2i(s["completed"]) < day)
    total = len(a.onboarding)
    expected = min(total, max(1, (day - a.first_day) // 9))
    share = done / max(expected, 1)
    risk = ramp(1 - share, 0.2, 0.7)
    return Signal("onboarding", risk, f"{done} of {total} onboarding steps finished.",
                  {"onboarding_done": done, "onboarding_total": total})


def meetings(a: AccountData, day: int) -> Signal:
    held = [g for g in a.meetings if g["status"] == "held" and day - 365 <= d2i(g["date"]) < day]
    declined = [g for g in a.meetings if g["status"] == "declined" and day - 180 <= d2i(g["date"]) < day]
    if day - a.first_day < 180:
        held = held or [None]
    risk = min(1.0, (0.5 if not held else 0.0) + 0.5 * len(declined))
    n_held = len([h for h in held if h])
    text = f"{_n(n_held, 'meeting')} held in the last 12 months" if n_held else "No meetings held in the last 12 months"
    text += f"; {len(declined)} declined in the last 6 months." if declined else "."
    return Signal("meetings", risk, text, {"meetings_12m": len([h for h in held if h]), "declined_6m": len(declined)})


def next_renewal(a: AccountData, day: int) -> tuple[int | None, dict | None]:
    for r in a.renewals:
        rd = d2i(r["renewal_date"])
        if rd >= day:
            return rd - day, r
    return None, None


def expansion(a: AccountData, day: int, tags: dict) -> Signal:
    now = _weeks(a, day, 1, 1)
    then = _weeks(a, day, 14, 13)
    grow = (now[-1]["employees"] / then[0]["employees"] - 1) if now and then else 0.0
    exp_msgs = [m["message_id"] for m in a.messages if day - 90 <= d2i(m["date"]) < day
                and "expansion" in tags.get(m["message_id"], ())]
    new_mod = 0
    used_now = set().union(*[set(w["modules_used"]) for w in _weeks(a, day, 4, 1)] or [set()])
    used_before = set().union(*[set(w["modules_used"]) for w in _weeks(a, day, 26, 5)] or [set()])
    new_mod = len(used_now - used_before) if used_before else 0
    value = min(1.0, ramp(grow, 0.05, 0.20) + 0.5 * len(exp_msgs) + 0.5 * new_mod)
    if value == 0:
        return Signal("expansion", 0.0)
    parts = []
    if grow >= 0.05:
        parts.append(f"employees {100 * grow:+.0f}% in 13 weeks")
    if exp_msgs:
        parts.append(f"{_n(len(exp_msgs), 'message')} about adding people or modules")
    if new_mod:
        parts.append(f"{_n(new_mod, 'module')} newly in use")
    return Signal("expansion", value, "Growth: " + "; ".join(parts) + ".", {"growth_pct": round(100 * grow)}, exp_msgs)


def bureau(a: AccountData) -> Signal:
    if a.info["channel"] != "bureau":
        return Signal("bureau", 0.0)
    return Signal("bureau", 1.0, "The client is served through an accounting office.")


def compute(a: AccountData, day: int, tags: dict, rules: dict) -> dict[str, Signal]:
    topic_w = rules["topics"]
    sigs = [usage(a, day, rules.get("usage")), employees(a, day, rules.get("employees")), payroll_quality(a, day),
            payday_tickets(a, day),
            open_tickets(a, day), zus_import(a, day), modules(a, day), overdue(a, day), nps(a, day),
            contact_change(a, day, tags), risk_topics(a, day, tags, topic_w), onboarding(a, day),
            meetings(a, day), expansion(a, day, tags), bureau(a)]
    return {s.name: s for s in sigs}


def as_of(day: int) -> date:
    return i2d(day)
