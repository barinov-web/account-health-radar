"""Each playbook fires only on its own trigger."""

from types import SimpleNamespace as NS

from ahr.playbooks import choose

SIGNALS = ("usage", "employees", "payroll_quality", "payday_tickets", "open_tickets", "zus_import", "modules",
           "overdue", "nps", "contact_change", "risk_topics", "onboarding", "meetings", "renewal", "expansion",
           "bureau")


def score(health=60.0, topics=(), **points):
    pts = {k: 0.0 for k in SIGNALS}
    pts.update({k: 3 * v for k, v in points.items()})          # points are stored x3 (points_scale)
    sig = {k: NS(risk=0.0, facts={}, text="") for k in SIGNALS}
    sig["risk_topics"] = NS(risk=1.0 if topics else 0.0, facts={"topics": list(topics)}, text="")
    return NS(points=pts, scale=3, signals=sig, health=health)


def test_login_drop_alone_is_adoption_not_new_contact():
    assert choose(score(usage=12))["main"] == "adoption_plan"


def test_new_contact_needs_a_contact_change():
    assert choose(score(usage=6, contact_change=6))["main"] == "new_contact_onboarding"


def test_late_invoice_alone_is_a_billing_check_not_a_value_review():
    assert choose(score(overdue=8))["main"] == "billing_check"


def test_value_review_needs_price_or_another_tool():
    assert choose(score(overdue=4, risk_topics=8, topics=("price",)))["main"] == "value_review"


def test_check_in_only_when_nothing_stands_out_and_health_is_not_low():
    assert choose(score(health=80, nps=3))["main"] == "check_in"
    assert choose(score(health=30, open_tickets=3))["main"] == "support_recovery"


def test_notice_topics_add_the_decision_maker_call():
    r = choose(score(risk_topics=8, topics=("cancellation",), payroll_quality=10))
    assert r["main"] == "payroll_stabilisation" and r["urgent"]


def test_not_run_payroll_comes_from_the_structured_fact_not_from_the_wording():
    s = score()
    s.signals["payroll_quality"] = NS(risk=1.0, facts={"bad_runs": 1, "not_run": 1}, text="a late run")
    assert choose(s)["main"] == "office_partnership"
    s.signals["payroll_quality"] = NS(risk=1.0, facts={"bad_runs": 1, "not_run": 0}, text="2026-01: not run")
    assert choose(s)["main"] == "check_in"


def test_accounting_office_topic_beats_a_login_drop():
    # the scale bug found in brief calibration: points were compared in x3 units, so a client writing about
    # moving payroll to an accounting office, whose logins also dropped, got "Adoption plan"
    r = choose(score(usage=12, risk_topics=8, topics=("outsourcing",)))
    assert r["main"] == "office_partnership"
