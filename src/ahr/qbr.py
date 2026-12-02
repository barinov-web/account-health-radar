"""QBR draft (business review with the client): the numbers come from code, the AI writes the words.

The tables cover the last 12 months (or since the client joined). The model writes a short summary,
what went well, what needs attention, goals for the next quarter and questions for the client, using only
the numbers in the tables. The same checks as for the briefs run on the draft. It is a draft for the CSM
to edit; it is never sent to the client by the system.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import timedelta
from pathlib import Path

import numpy as np

from .signals import CATEGORY_LABELS, MODULE_NAMES, SECTOR_LABELS, TOPIC_LABELS
from .world import AccountData, d2i, i2d

PROMPTS = Path(__file__).parent / "prompts"

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "went_well": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "table_rows": {"type": "array", "items": {"type": "string"}}},
            "required": ["text", "table_rows"], "additionalProperties": False}},
        "needs_attention": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "table_rows": {"type": "array", "items": {"type": "string"}}},
            "required": ["text", "table_rows"], "additionalProperties": False}},
        "goals_next_quarter": {"type": "array", "items": {"type": "string"}},
        "questions_for_the_client": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "went_well", "needs_attention", "goals_next_quarter", "questions_for_the_client"],
    "additionalProperties": False,
}


def tables(a: AccountData, day: int) -> dict:
    start = max(day - 365, a.first_day)
    months = round((day - start) / 30.44)
    period = f"{i2d(start)} to {i2d(day - 1)} ({months} months)"
    # payroll by pay month: the last 12 months whose payroll is closed (pay for a month is run early the next month)
    last = i2d(day).replace(day=1) - timedelta(days=1)
    m_to = f"{last.year}-{last.month:02d}"
    m_from = f"{last.year - 1}-{last.month + 1:02d}" if last.month < 12 else f"{last.year}-01"
    runs = [r for r in a.payroll if m_from <= r["period"] <= m_to and d2i(r["run_date"]) < day - 5
            and d2i(r["run_date"]) >= a.first_day]
    on_time = sum(1 for r in runs if r["status"] == "on_time" and int(r["corrections"]) < 2)
    zus_ok = sum(1 for r in runs if r["zus_status"] == "accepted" and r["zus_sent"] and d2i(r["zus_sent"]) < day)
    wk = [a.weeks[w] for w in range(start // 7 + 1, day // 7) if w in a.weeks]
    emp_first, emp_last = (wk[0]["employees"], wk[-1]["employees"]) if wk else (None, None)
    active_last_q = round(float(np.mean([w["active_users"] for w in wk[-13:]])), 1) if wk else None
    active_first_q = round(float(np.mean([w["active_users"] for w in wk[:13]])), 1) if wk else None
    used = Counter(m for w in wk[-13:] for m in w["modules_used"])
    paid = [m for m in a.info["modules"].split(";") if m]
    t_idx = [i for i, t in enumerate(a.tickets) if start <= d2i(t["opened"]) < day]
    res = [d2i(a.tickets[i]["closed"]) - d2i(a.tickets[i]["opened"]) for i in t_idx
           if a.tickets[i]["closed"] and d2i(a.tickets[i]["closed"]) < day]
    payday = sum(1 for i in t_idx if a.t_window[i])
    cats = Counter(a.tickets[i]["category"] for i in t_idx)
    nps = [(m["date"], int(m["nps_score"])) for m in a.messages if m["kind"] == "nps" and start <= d2i(m["date"]) < day]
    rows = {
        "period": period,
        "Payroll": {"pay months": f"{min((r['period'] for r in runs), default=m_from)} to {m_to}",
                    "payroll runs": len(runs), "runs without problems": on_time,
                    "ZUS declarations accepted": zus_ok},
        "People and users": {"employees on payroll at the start": emp_first, "employees on payroll now": emp_last,
                             "licensed users": int(a.info["seats"]),
                             "active users per week, first quarter": active_first_q,
                             "active users per week, last quarter": active_last_q},
        "Modules": {"paid for": [MODULE_NAMES[m] for m in paid],
                    "used in the last quarter": [MODULE_NAMES[m] for m in paid if used.get(m)],
                    "not used in the last quarter": [MODULE_NAMES[m] for m in paid if not used.get(m)]},
        "Support": {"tickets": len(t_idx), "tickets on payroll days (25th to 5th)": payday,
                    "median days to close a ticket": float(np.median(res)) if res else None,
                    "most common ticket types": [{"type": CATEGORY_LABELS[c], "tickets": n}
                                                  for c, n in cats.most_common(3)]},
        "NPS answers": [{"date": d, "score (0-10)": s} for d, s in nps],
    }
    return rows


def facts(a: AccountData, day: int, tags: dict) -> dict:
    t = tables(a, day)
    topics = Counter(tp for m in a.messages if day - 365 <= d2i(m["date"]) < day
                     for tp in tags.get(m["message_id"], ()))
    t["Topics the client raised"] = [{"topic": TOPIC_LABELS[k], "messages": v} for k, v in topics.most_common(6)]
    return {"client": {"name": a.info["name"], "size": a.info["segment"], "sector": SECTOR_LABELS[a.info["sector"]],
                       "plan": a.info["plan"], "client since": a.info["customer_since"]},
            "tables": t}


def system_prompt(version: str) -> str:
    return (PROMPTS / f"qbr-{version}.md").read_text(encoding="utf-8")


def check(draft: dict, fx: dict) -> dict:
    from .briefs import CODE_WORDS, EMOTION_WORDS, _norm_num, allowed_numbers, numbers_in
    allowed = allowed_numbers(fx)
    pieces = [draft["summary"], *draft["goals_next_quarter"], *draft["questions_for_the_client"]]
    pieces += [p["text"] for p in draft["went_well"] + draft["needs_attention"]]
    nums = [n for p in pieces for n in numbers_in(p)]
    missing = [n for n in nums if _norm_num(n) not in allowed]
    valid_rows = (set(fx["tables"]) | {"topics_raised_in_12_months"}) - {"period"}
    bad_rows = sorted({r for p in draft["went_well"] + draft["needs_attention"] for r in p["table_rows"]
                       if r not in valid_rows})
    emo = sorted({m.group(0).lower() for p in pieces for m in EMOTION_WORDS.finditer(p)})
    codes = sorted({m.group(0) for p in pieces for m in CODE_WORDS.finditer(p)})
    return {"numbers": len(nums), "numbers_found": len(nums) - len(missing), "numbers_missing": missing,
            "unknown_rows": bad_rows, "emotion_words": emo, "code_words": codes,
            "passed": not missing and not bad_rows and not emo and not codes}


def user_message(fx: dict) -> str:
    return json.dumps(fx, ensure_ascii=False, indent=1)
