"""Signal helpers and signals on small hand-built inputs: the risk moves the right way, the wording is plain."""

from types import SimpleNamespace as NS

import pytest

from ahr import signals as G
from ahr.world import d2i

DAY = d2i("2026-03-02")


# --- ramp and the wording helpers -------------------------------------------------------------------------------

@pytest.mark.parametrize("x, expected", [(-1, 0.0), (0, 0.0), (0.5, 0.5), (1, 1.0), (7, 1.0)])
def test_ramp_is_clipped_to_0_1_between_the_bounds(x, expected):
    assert G.ramp(x, 0, 1) == expected


def test_ramp_boundaries_are_exact():
    assert G.ramp(10, 10, 45) == 0.0      # at the low bound there is no risk yet
    assert G.ramp(45, 10, 45) == 1.0      # at the high bound it is full
    assert G.ramp(27.5, 10, 45) == pytest.approx(0.5)


def test_ramp_with_equal_bounds_is_a_step():
    assert G.ramp(2, 3, 3) == 0.0
    assert G.ramp(3, 3, 3) == 1.0


@pytest.mark.parametrize("k, word, expected", [(0, "ticket", "0 tickets"), (1, "ticket", "1 ticket"),
                                               (2, "ticket", "2 tickets"), (11, "login", "11 logins")])
def test_n_pluralises_by_count(k, word, expected):
    assert G._n(k, word) == expected


@pytest.mark.parametrize("x, expected", [(2.0, "2"), (2.04, "2"), (0.4, "0.4"), (0.8, "0.8"), (12.34, "12.3"),
                                         (0.0, "0")])
def test_num_drops_a_needless_decimal(x, expected):
    assert G._num(x) == expected


# --- signals on hand-built accounts ----------------------------------------------------------------------------

def _run(period, status="on_time", corrections=0, run_date="2026-02-20"):
    return {"period": period, "run_date": run_date, "status": status, "corrections": corrections}


def test_payroll_runs_that_were_not_run_are_full_risk_and_counted():
    a = NS(payroll=[_run("2025-12", run_date="2025-12-20"), _run("2026-01", "not_run", 0, "2026-01-20"),
                    _run("2026-02", "late", 1, "2026-02-20")])
    sig = G.payroll_quality(a, DAY)
    assert sig.risk == 1.0
    assert sig.facts["not_run"] == 1 and sig.facts["bad_runs"] == 2
    assert "not run in the system" in sig.text


def test_payroll_runs_with_corrections_but_all_run_are_not_counted_as_not_run():
    a = NS(payroll=[_run("2025-12", corrections=3, run_date="2025-12-20"), _run("2026-01", run_date="2026-01-20"),
                    _run("2026-02", "late", 0, "2026-02-20")])
    sig = G.payroll_quality(a, DAY)
    assert sig.facts["not_run"] == 0 and sig.facts["bad_runs"] == 2
    assert sig.risk == 1.0                                   # two bad runs of three


def test_clean_payroll_has_no_risk():
    a = NS(payroll=[_run("2025-12", run_date="2025-12-20"), _run("2026-01", run_date="2026-01-20"),
                    _run("2026-02")])
    sig = G.payroll_quality(a, DAY)
    assert sig.risk == 0.0 and sig.facts["not_run"] == 0


def test_a_run_too_recent_to_have_corrections_is_ignored():
    a = NS(payroll=[_run("2026-02", "not_run", 0, "2026-02-28")])      # ran 2 days before the scoring day
    assert G.payroll_quality(a, DAY).risk == 0.0


def _weeks(logins_before, logins_now):
    w_now = DAY // 7
    weeks = {}
    for w in range(w_now - 16, w_now):
        n = logins_now if w >= w_now - 4 else logins_before
        weeks[w] = {"active_users": min(n, 5), "logins": n, "employees": 20, "modules_used": []}
    return weeks


LOGINS = {"metric": "logins", "smooth": 2.0}


def test_usage_falling_logins_raise_the_risk_and_steady_logins_do_not():
    steady = G.usage(NS(info={"seats": 5}, weeks=_weeks(20, 20)), DAY, LOGINS)
    falling = G.usage(NS(info={"seats": 5}, weeks=_weeks(20, 4)), DAY, LOGINS)
    assert steady.risk == 0.0
    assert falling.risk > 0.9
    assert falling.facts["drop_pct"] > 60
    assert falling.facts["logins_now"] == 4 and falling.facts["logins_before"] == 20


def test_usage_needs_two_complete_recent_weeks():
    a = NS(info={"seats": 5}, weeks={DAY // 7 - 1: {"active_users": 0, "logins": 0, "employees": 5,
                                                    "modules_used": []}})
    assert G.usage(a, DAY, LOGINS).risk == 0.0


def test_overdue_grows_with_days_late_and_names_the_invoice():
    def inv(due, paid=""):
        return {"invoice_id": "FV/1", "due": due, "paid": paid}
    ok = G.overdue(NS(invoices=[inv("2026-02-01", "2026-02-03")]), DAY)
    late = G.overdue(NS(invoices=[inv("2026-01-10")]), DAY)       # unpaid for 51 days on 2 March
    assert ok.risk == 0.0
    assert late.risk == 1.0 and late.facts["max_days_late"] == 51
    assert late.sources == ["FV/1"] and "still unpaid" in late.text


def test_nps_detractor_is_riskier_than_promoter():
    def msgs(score):
        return NS(messages=[{"kind": "nps", "date": "2026-01-15", "nps_score": score, "message_id": "M1"}])
    assert G.nps(msgs(2), DAY).risk > G.nps(msgs(6), DAY).risk > G.nps(msgs(9), DAY).risk == 0.0


def test_bureau_is_context_with_full_weight_only_for_bureau_clients():
    assert G.bureau(NS(info={"channel": "bureau"})).risk == 1.0
    assert G.bureau(NS(info={"channel": "direct"})).risk == 0.0


# --- a real account from the committed data --------------------------------------------------------------------

def test_every_signal_of_a_real_account_is_a_risk_between_0_and_1_with_plain_text():
    from ahr.world import load
    a = load()["A0003"]
    sigs = G.compute(a, DAY, {}, {"topics": {}, "usage": LOGINS, "employees": {}})
    assert set(sigs) <= set(G.SIGNAL_LABELS)
    for name, sig in sigs.items():
        assert sig.name == name and 0.0 <= sig.risk <= 1.0
        assert "  " not in sig.text and "None" not in sig.text and "nan" not in sig.text
