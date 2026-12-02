"""Pre-call brief: the facts code collects, the AI's short summary of them, and checks in code that every
number and quote in the summary is really in the data.

The model never sees names, e-mails or phone numbers of client contacts (masked first). It gets the score
with its reasons, the chosen playbook and the last 120 days of tickets, messages, payroll runs and invoices.
The code then checks:
  - every number in the brief appears in the facts (no new or computed numbers);
  - every quote is found word for word in the text of the message or ticket it cites;
  - every source id exists in the facts;
  - no words about people's emotions.
A point that fails a check is shown with a warning, never silently.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import RESULTS_DIR
from .brain import Brain
from .playbooks import catalog, choose
from .privacy import mask
from .score import Score, explain
from .signals import (
    CATEGORY_LABELS,
    CHANNEL_LABELS,
    KIND_LABELS,
    MODULE_NAMES,
    ROLE_LABELS,
    RUN_STATUS_LABELS,
    SECTOR_LABELS,
    TOPIC_LABELS,
    ZUS_STATUS_LABELS,
)
from .world import AccountData, d2i, i2d

PROMPTS = Path(__file__).parent / "prompts"
WINDOW = 120

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "situation": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "sources": {"type": "array", "items": {"type": "string"}}},
            "required": ["text", "sources"], "additionalProperties": False}},
        "client_words": {"type": "array", "items": {"type": "object", "properties": {
            "source": {"type": "string"}, "quote": {"type": "string"}, "meaning": {"type": "string"},
            "why_it_matters": {"type": "string"}},
            "required": ["source", "quote", "meaning", "why_it_matters"], "additionalProperties": False}},
        "questions_for_the_call": {"type": "array", "items": {"type": "string"}},
        "playbook_note": {"type": "string"},
        "avoid": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["headline", "situation", "client_words", "questions_for_the_call", "playbook_note", "avoid"],
    "additionalProperties": False,
}

# an internal field name or code copied into the text (e.g. "chance_of_notice_90d_pct", "hr_lead")
CODE_WORDS = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")

EMOTION_WORDS = re.compile(
    r"\b(angry|anger|frustrat\w*|upset|annoy\w*|furious|emotion\w*|mood|sentiment|unhappy|happy|disappoint\w*|"
    r"irritat\w*|anxious|worried|nervous|feel(s|ing)?|felt|tone|hostile|calm)\b", re.I)


def facts(a: AccountData, s: Score, tags: dict, chance_90d: float | None = None) -> dict:
    """Everything the brief may use, as of the score date, in plain words (no internal codes).

    Personal data of contacts is masked. Structural keys (`id`, `text`, `tickets`...) stay short; the keys the
    model is likely to quote are written as words, so it has no code names to copy into the brief."""
    day = s.day
    names = [c["name"] for c in a.contacts]
    pb = choose(s)
    book = catalog()["playbooks"][pb["main"]]
    tickets = []
    for t in a.tickets:
        od = d2i(t["opened"])
        if day - WINDOW <= od < day:
            closed = t["closed"] if t["closed"] and d2i(t["closed"]) < day else None
            tickets.append({
                "id": t["ticket_id"], "opened": t["opened"], "closed": closed,
                "category": CATEGORY_LABELS[t["category"]],
                "_problem": t["category"] in ("payroll_calc", "zus"),
                "escalated": bool(t.get("escalated_on") and d2i(t["escalated_on"]) < day),
                "text": mask(f"{t['subject_pl']}. {t['body_pl']}", names),
                "reminders": [{"date": f["date"], "text": mask(f["text_pl"], names)} for f in t["followups"]
                              if d2i(f["date"]) < day]})
    # keep the tickets that matter: problems, escalations, reminders first; at most 12
    tickets.sort(key=lambda t: (not (t["_problem"] or t["escalated"] or t["reminders"]), t["opened"]))
    tickets = sorted(tickets[:12], key=lambda t: t["opened"])
    for t in tickets:
        del t["_problem"]
    msgs = []
    for m in a.messages:
        md = d2i(m["date"])
        if day - WINDOW <= md < day and (m["text_pl"] or m["kind"] == "nps"):
            body = m["text_pl"]
            parts = body.split("\n\n")
            if m["kind"] == "email" and len(parts) >= 3:
                body = "\n\n".join(parts[1:-1])
            item = {"id": m["message_id"], "date": m["date"], "kind": KIND_LABELS[m["kind"]],
                    "from": ROLE_LABELS[m["from_role"]],
                    "topics": [TOPIC_LABELS[t] for t in tags.get(m["message_id"], [])], "text": mask(body, names)}
            if m["kind"] == "nps":
                item["NPS score (0-10)"] = int(m["nps_score"])
            msgs.append(item)
    runs = [{"id": f"payroll:{r['period']}", "period": r["period"], "run date": r["run_date"],
             "status": RUN_STATUS_LABELS[r["status"]], "corrections after the run": int(r["corrections"]),
             "ZUS declaration": ZUS_STATUS_LABELS[r["zus_status"]] if r["zus_sent"] and d2i(r["zus_sent"]) < day
             else "not sent yet"}
            for r in a.payroll if day - WINDOW <= d2i(r["run_date"]) < day - 5]
    inv = [{"id": r["invoice_id"], "due": r["due"], "paid": r["paid"] if r["paid"] and d2i(r["paid"]) < day else None,
            "amount, PLN": float(r["amount_pln"])}
           for r in a.invoices
           if day - WINDOW <= d2i(r["due"]) < day and (not r["paid"] or d2i(r["paid"]) > d2i(r["due"]))]
    # only what the CRM showed on that day: a contact who starts later is not there yet, an end date is not known yet
    contacts = [{"id": c["contact_id"], "role": ROLE_LABELS[c["role"]], "since": c["start"] or "before 2024-12",
                 "until": c["end"] if c["end"] and d2i(c["end"]) < day else None}
                for c in a.contacts if not c["start"] or d2i(c["start"]) < day]
    emp = s.signals["employees"].facts.get("employees_now")
    return {
        "date of the call": str(i2d(day)),
        "account": {"id": a.id, "name": a.info["name"], "size": a.info["segment"],
                    "sector": SECTOR_LABELS[a.info["sector"]], "city": a.info["city"], "plan": a.info["plan"],
                    "licensed users": int(a.info["seats"]),
                    "modules paid for": [MODULE_NAMES[m] for m in a.info["modules"].split(";") if m],
                    "client since": a.info["customer_since"], "ARR, PLN": int(a.info["arr_pln"]),
                    "employees on payroll": emp, "how the client is served": CHANNEL_LABELS[a.info["channel"]]},
        "score": {"id": "score", "health (0-100)": s.health, "status": s.band,
                  "chance of a notice in the next 90 days, %": None if chance_90d is None else round(100 * chance_90d),
                  "reasons": [{"label": e["label"], "points lost": e["points"], "fact": e["text"],
                               "sources": e["sources"][:6]} for e in explain(s, 5)]},
        "renewal": {"date": s.renewal["renewal_date"], "days left": s.days_to_renewal,
                    "price list change, %": int(s.renewal["price_change_pct"])} if s.renewal else None,
        "playbook": {"title": book["title"], "when to use": book["when"], "steps": book["steps"],
                     "add a call with the decision-maker": pb["urgent"]},
        "contacts": contacts,
        "tickets": tickets,
        "messages": msgs,
        "payroll runs": runs,
        "late invoices": inv,
    }


# ------------------------------------------------------------------ checks

_NUM = re.compile(r"(?<![\w#])(\d{4}-\d{2}-\d{2}|\d{4}-\d{2}(?![\d-])|\d+(?:[.,]\d+)?)(?![\w])")


def numbers_in(text: str) -> list[str]:
    text = re.sub(r"#\d+", " ", text)                 # ticket numbers are ids, checked as sources
    text = re.sub(r"\bM\d{5}\b|\bFV/\d+\b|\bA\d{4}\b|payroll:\d{4}-\d{2}", " ", text)
    text = re.sub(r"(?<=\d) (?=\d{3}\b)", "", text)   # 12 300 -> 12300
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)   # 12,300 -> 12300
    return [n.replace(",", ".") for n in _NUM.findall(text)]


def _norm_num(n: str) -> str:
    if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", n):
        return n
    try:
        f = float(n)
        return str(int(f)) if f == int(f) else str(round(f, 2))
    except ValueError:
        return n


def allowed_numbers(fx: dict) -> set[str]:
    blob = json.dumps(fx, ensure_ascii=False)
    nums = {_norm_num(n) for n in numbers_in(blob)}
    for d in re.findall(r"\d{4}-\d{2}-\d{2}", blob):     # parts of dates (2026-03 periods, years)
        nums.add(d[:4])
        nums.add(d[:7])
    return nums


def _norm_text(t: str) -> str:
    t = t.replace("„", '"').replace("”", '"').replace("“", '"')
    return re.sub(r"\s+", " ", t).strip().strip('".').lower()


def check(brief: dict, fx: dict) -> dict:
    allowed = allowed_numbers(fx)
    texts = {t["id"]: t["text"] + " " + " ".join(r["text"] for r in t["reminders"]) for t in fx["tickets"]}
    texts.update({m["id"]: m["text"] for m in fx["messages"]})
    ids = set(texts) | {r["id"] for r in fx.get("payroll runs", fx.get("payroll_runs", []))}
    ids |= {i["id"] for i in fx.get("late invoices", fx.get("late_invoices", []))} | {"score"}
    ids |= {c["id"] for c in fx["contacts"] if "id" in c} | {fx["account"]["id"]}
    ids |= {src for r in fx["score"]["reasons"] for src in r["sources"]}
    pieces = [brief["headline"], brief["playbook_note"], *brief["questions_for_the_call"], *brief["avoid"]]
    pieces += [p["text"] for p in brief["situation"]]
    pieces += [c["meaning"] + " " + c["why_it_matters"] for c in brief["client_words"]]
    found_n, missing_n = 0, []
    for p in pieces:
        for n in numbers_in(p):
            if _norm_num(n) in allowed:
                found_n += 1
            else:
                missing_n.append(n)
    quotes_ok, quotes_bad = 0, []
    for c in brief["client_words"]:
        src = texts.get(c["source"], "")
        q = _norm_text(c["quote"])
        if q and len(q.split()) >= 3 and q in _norm_text(src):
            quotes_ok += 1
            c["checked"] = True
        else:
            quotes_bad.append({"source": c["source"], "quote": c["quote"]})
            c["checked"] = False
    bad_sources = sorted({s for p in brief["situation"] for s in p["sources"] if s not in ids})
    for p in brief["situation"]:
        p["checked"] = all(s in ids for s in p["sources"]) and bool(p["sources"]) and all(
            _norm_num(n) in allowed for n in numbers_in(p["text"]))
    emo = sorted({m.group(0).lower() for p in pieces for m in EMOTION_WORDS.finditer(p)})
    codes = sorted({m.group(0) for p in pieces for m in CODE_WORDS.finditer(p)})
    return {"numbers": found_n + len(missing_n), "numbers_found": found_n, "numbers_missing": missing_n,
            "quotes": quotes_ok + len(quotes_bad), "quotes_found": quotes_ok, "quotes_not_found": quotes_bad,
            "unknown_sources": bad_sources, "emotion_words": emo, "code_words": codes,
            "passed": not missing_n and not quotes_bad and not bad_sources and not emo and not codes}


def system_prompt(version: str) -> str:
    return (PROMPTS / f"brief-{version}.md").read_text(encoding="utf-8")


def write_brief(brain: Brain, fx: dict, version: str, key: str) -> tuple[dict, dict]:
    user = json.dumps(fx, ensure_ascii=False, indent=1)
    raw, usage = brain.complete_json(system_prompt(version), user, SCHEMA, key=key)
    return raw, usage.__dict__


def save(run: str, key: str, fx: dict, raw: dict, usage: dict) -> None:
    d = RESULTS_DIR / "runs" / run
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{key}.json").write_text(json.dumps({"key": key, "facts": fx, "raw": raw, "usage": usage},
                                              ensure_ascii=False, indent=1))
