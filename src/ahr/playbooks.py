"""Pick a playbook from the score's reasons. Plain rules, so a CS lead can read and change them."""

from __future__ import annotations

import json
from functools import lru_cache

from . import CONFIG_DIR
from .score import Score
from .settings import playbook_rules

# which playbook answers which hidden churn story (used only by the evals to check the choice)
STORY_PLAYBOOK = {"payroll_errors": "payroll_stabilisation", "contact_change": "new_contact_onboarding",
                  "downsizing": "right_size", "price": "value_review", "low_adoption": "adoption_plan",
                  "support": "support_recovery", "outsourcing": "office_partnership"}

URGENT_TOPICS = ("cancellation", "export", "competitor")


@lru_cache(maxsize=1)
def catalog() -> dict:
    return json.loads((CONFIG_DIR / "playbooks.json").read_text(encoding="utf-8"))


def _topics(s: Score) -> list[str]:
    return list(s.signals["risk_topics"].facts.get("topics", [])) if s.signals["risk_topics"].risk > 0 else []


def choose(s: Score) -> dict:
    """Returns {"main": id, "urgent": bool, "why": str}. `main` answers the biggest cause; `urgent` adds the
    decision-maker call when the client already talks about notice, export or another tool."""
    # the rules below are written in v1 points (weights out of 100); undo the display scale first
    p, topics = {k: v / s.scale for k, v in s.points.items()}, _topics(s)
    has = lambda *t: any(x in topics for x in t)  # noqa: E731
    r = playbook_rules()
    # each playbook needs its own trigger: no onboarding without a new contact, no value review without a price
    # or another-tool topic (playbooks-v2, after a review by a separate AI agent found both firing on unrelated signals)
    pay, adopt, contact = r["payroll_stabilisation"], r["adoption_plan"], r["new_contact_onboarding"]
    value, support, office = r["value_review"], r["support_recovery"], r["office_partnership"]
    not_run = s.signals["payroll_quality"].facts.get("not_run", 0) > 0
    candidates = {
        "payroll_stabilisation": p["payroll_quality"] + p["zus_import"]
        + pay["payday_tickets_share"] * p["payday_tickets"]
        + (pay["topic_bonus"] if has("payroll_error", "zus_rejected") else 0),
        "adoption_plan": p["onboarding"] + adopt["modules_share"] * p["modules"] + adopt["usage_share"] * p["usage"]
        + p["meetings"],
        "new_contact_onboarding": (p["contact_change"] + contact["usage_share"] * p["usage"]
                                   + (contact["topic_bonus"] if has("contact_change") else 0))
        if p["contact_change"] > 0 or has("contact_change") else 0.0,
        "right_size": p["employees"] + (r["right_size"]["topic_bonus"] if has("downsizing") else 0),
        "value_review": ((value["price_bonus"] if has("price") else 0)
                         + (value["competitor_bonus"] if has("competitor") else 0)
                         + value["overdue_share"] * p["overdue"])
        if has("price", "competitor") else 0.0,
        "billing_check": p["overdue"],
        "support_recovery": p["open_tickets"] + support["payday_tickets_share"] * p["payday_tickets"]
        + (support["topic_bonus"] if has("support_delay") else 0),
        "office_partnership": (office["topic_bonus"] if has("outsourcing") else 0)
        + (office["not_run_bonus"] if not_run else 0),
    }
    main, val = max(candidates.items(), key=lambda kv: kv[1])
    # a check-in only when no cause stands out and the account is not in deep trouble
    check_in = r["check_in"]
    if val <= 0 or (val < check_in["min_score"] and s.health >= check_in["max_health"]):
        main = "check_in"
    urgent = any(t in topics for t in URGENT_TOPICS)
    why = catalog()["playbooks"][main]["when"]
    return {"main": main, "urgent": urgent, "why": why}
