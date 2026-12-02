"""Weekly risk digest for the head of Customer Success. Plain code, no AI: every line is a count or a list
from the scores.

The digest groups accounts, never people: it does not compare or rank CSMs (see ADR 0004).
"""

from __future__ import annotations

from collections import Counter

from .playbooks import catalog
from .score import Score, explain
from .signals import SIGNAL_LABELS, TOPIC_LABELS
from .world import AccountData, d2i, i2d

URGENT = ("cancellation", "export", "competitor")
NOTICE_DAYS = 30      # notice period in the client contract (the generator draws notices 30-90 days before)


def build(now: dict[str, Score], before: dict[str, Score], accs: dict[str, AccountData], playbooks: dict,
          tags: dict) -> dict:
    day = next(iter(now.values())).day
    bands = Counter(s.band for s in now.values())
    bands_before = Counter(s.band for s in before.values())
    arr = {b: sum(int(accs[a].info["arr_pln"]) for a, s in now.items() if s.band == b)
           for b in ("At-risk", "Neutral", "Healthy")}
    new = [a for a, s in now.items() if s.band == "At-risk" and (a not in before or before[a].band != "At-risk")]
    recovered = [a for a, s in now.items() if s.band != "At-risk" and a in before and before[a].band == "At-risk"]

    def row(a: str) -> dict:
        s = now[a]
        info = accs[a].info
        return {"account_id": a, "name": info["name"], "segment": info["segment"], "health": s.health,
                "health_week_ago": before[a].health if a in before else None, "arr_pln": int(info["arr_pln"]),
                "days_to_renewal": s.days_to_renewal,
                "reasons": [e["label"] for e in explain(s, 3, causes_only=True) if e["points"] > 0],
                "playbook": catalog()["playbooks"][playbooks[a]["main"]]["title"], "urgent": playbooks[a]["urgent"]}

    # a client can give notice until 30 days before the renewal; closer than that, this renewal is decided
    renewals = [a for a, s in now.items() if s.days_to_renewal is not None and NOTICE_DAYS < s.days_to_renewal <= 120
                and s.band != "Healthy"]
    urgent = []
    for a in now:
        for m in accs[a].messages:
            md = d2i(m["date"])
            if day - 7 <= md < day:
                hit = [t for t in tags.get(m["message_id"], ()) if t in URGENT]
                if hit:
                    urgent.append({"account_id": a, "name": accs[a].info["name"], "message_id": m["message_id"],
                                   "date": m["date"], "topics": [TOPIC_LABELS[t] for t in hit]})
    reasons = Counter(r for a, s in now.items() if s.band == "At-risk" for r in s.top_reasons(2, causes_only=True))
    return {
        "week_of": str(i2d(day)),
        "accounts": len(now),
        "bands": dict(bands), "bands_week_ago": dict(bands_before),
        "arr_by_band_pln": arr,
        "new_at_risk": sorted((row(a) for a in new), key=lambda r: -r["arr_pln"]),
        "left_at_risk": len(recovered),
        "renewals_open_for_notice_not_healthy": sorted((row(a) for a in renewals), key=lambda r: r["days_to_renewal"]),
        "urgent_topics_7d": urgent,
        "top_reasons_at_risk": [{"reason": SIGNAL_LABELS[k], "accounts": v} for k, v in reasons.most_common(6)],
    }


def _days(n: int | None) -> str:
    return "-" if n is None else f"{n} days"


def _was(h: float | None) -> str:
    return "" if h is None else f" (was {h:.0f})"


def markdown(d: dict, company: str) -> str:
    pln = lambda x: f"{x:,}".replace(",", " ") + " PLN"  # noqa: E731
    b, b0 = d["bands"], d["bands_week_ago"]
    lines = [f"# {company} — weekly account health, week of {d['week_of']}", "",
             f"{d['accounts']} active accounts scored. "
             f"At-risk: **{b.get('At-risk', 0)}** (last week {b0.get('At-risk', 0)}), "
             f"Neutral: {b.get('Neutral', 0)}, Healthy: {b.get('Healthy', 0)}.",
             f"Yearly revenue (ARR) in At-risk accounts: **{pln(d['arr_by_band_pln']['At-risk'])}**; "
             f"in Neutral: {pln(d['arr_by_band_pln']['Neutral'])}.", ""]
    lines += ["## New At-risk this week", ""]
    if d["new_at_risk"]:
        lines += ["| Account | Health | ARR | Renewal in | Why | Playbook |",
                  "| --- | ---: | ---: | ---: | --- | --- |"]
        for r in d["new_at_risk"]:
            lines.append(f"| {r['name']} | {r['health']:.0f}{_was(r['health_week_ago'])} | {pln(r['arr_pln'])} | "
                         f"{_days(r['days_to_renewal'])} | {', '.join(r['reasons'])} | {r['playbook']}"
                         + (" + decision-maker call" if r["urgent"] else "") + " |")
    else:
        lines.append("None.")
    lines += ["", f"{d['left_at_risk']} accounts left At-risk this week.", "",
              "## Renewals in 31-120 days that are not Healthy (the client can still give notice)", ""]
    if d["renewals_open_for_notice_not_healthy"]:
        lines += ["| Account | Health | Renewal in | ARR | Why |", "| --- | ---: | ---: | ---: | --- |"]
        for r in d["renewals_open_for_notice_not_healthy"][:25]:
            lines.append(f"| {r['name']} | {r['health']:.0f} | {_days(r['days_to_renewal'])} | {pln(r['arr_pln'])} | "
                         f"{', '.join(r['reasons']) or '-'} |")
    lines += ["", "## Clients who wrote about notice, a data export or another tool (last 7 days)", ""]
    if d["urgent_topics_7d"]:
        for u in d["urgent_topics_7d"]:
            lines.append(f"- {u['name']}: {', '.join(u['topics'])} ({u['date']}, {u['message_id']})")
    else:
        lines.append("None.")
    lines += ["", "## Most common reasons among At-risk accounts", ""]
    lines += [f"- {r['reason']}: {r['accounts']} accounts" for r in d["top_reasons_at_risk"]]
    lines += ["", "_Generated from the weekly scores. Accounts are grouped by status; the digest does not compare "
              "people. Every client contact is made by a person._", ""]
    return "\n".join(lines)
