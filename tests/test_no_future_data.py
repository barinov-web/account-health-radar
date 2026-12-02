"""The score on a date must not change when anything after that date changes (no look-ahead)."""

import copy
from datetime import date, timedelta

import pytest

from ahr import score as S
from ahr.world import d2i, load


def _future_noise(a, day):
    b = copy.deepcopy(a)
    future = str(date(2024, 12, 2) + timedelta(days=day + 3))
    b.tickets.append({"ticket_id": "#99999", "account_id": a.id, "opened": future, "closed": "",
                      "category": "payroll_calc", "priority": "high", "escalated": True, "escalated_on": future,
                      "subject_pl": "x", "subject_en": "x",
                      "body_pl": "x", "body_en": "x", "followups": [{"date": future, "text_pl": "x", "text_en": "x"}],
                      "csat": 1})
    b.messages.append({"message_id": "M99999", "account_id": a.id, "date": future, "kind": "nps", "from": "c",
                       "from_role": "hr_lead", "subject_pl": "", "subject_en": "", "text_pl": "", "text_en": "",
                       "nps_score": 0})
    b.invoices.append({"invoice_id": "FV/X", "account_id": a.id, "issued": future, "due": future, "paid": "",
                       "amount_pln": 1})
    b.contacts.append({"contact_id": f"{a.id}-C9", "account_id": a.id, "role": "hr_lead", "name": "Jan Nowy",
                       "email": "x@y.example", "phone": "+48 999 000 000", "start": future, "end": ""})
    b.meetings.append({"meeting_id": "G99999", "account_id": a.id, "date": future, "status": "declined"})
    for w in list(b.weeks):
        if w * 7 >= day:
            b.weeks[w] = {"active_users": 0, "logins": 0, "employees": 1, "modules_used": []}
    for r in b.payroll:
        if d2i(r["run_date"]) > day - 5:
            r["status"], r["corrections"] = "not_run", 9
    b.finalize()
    return b


@pytest.mark.parametrize("aid", ["A0003", "A0101", "A0555", "A1203"])
def test_future_changes_do_not_move_the_score(aid):
    accs = load()
    a = accs[aid]
    day = d2i(date(2026, 3, 2))
    if not a.is_scorable(day):
        pytest.skip("not active on the date")
    tags = {m["message_id"]: ["cancellation"] for m in a.messages}
    s1 = S.score_account(a, day, tags)
    s2 = S.score_account(_future_noise(a, day), day, {**tags, "M99999": ["cancellation"]})
    assert s1.health == s2.health
    assert s1.points == s2.points


@pytest.mark.parametrize("aid", ["A0003", "A0101", "A0555", "A1203"])
def test_brief_facts_hold_nothing_from_after_the_call(aid):
    """Every date the brief's facts show is before the date of the call (the renewal date excepted)."""
    import json
    import re

    from ahr.briefs import facts
    accs = load()
    a = accs[aid]
    day = d2i(date(2026, 3, 2))
    if not a.is_scorable(day):
        pytest.skip("not active on the date")
    fx = facts(a, S.score_account(a, day, {}), {})
    fx.pop("renewal")
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", json.dumps(fx))
    call = fx.pop("date of the call")
    assert dates and all(d < call for d in re.findall(r"\d{4}-\d{2}-\d{2}", json.dumps(fx)))
    fx2 = facts(_future_noise(a, day), S.score_account(_future_noise(a, day), day, {}), {})
    fx2.pop("renewal")
    fx2.pop("date of the call")
    assert fx2 == fx
