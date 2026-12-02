"""The weekly digest must render for the first scored week, when an account has no score a week earlier."""
from ahr.digest import markdown


def _digest(health_week_ago):
    row = {"name": "Testowa sp. z o.o.", "health": 61.0, "health_week_ago": health_week_ago, "arr_pln": 12000,
           "days_to_renewal": None, "reasons": ["Logins"], "playbook": "Adoption plan", "urgent": False}
    return {"week_of": "2026-02-02", "accounts": 1, "bands": {"At-risk": 1}, "bands_week_ago": {},
            "arr_by_band_pln": {"At-risk": 12000, "Neutral": 0}, "new_at_risk": [row], "left_at_risk": 0,
            "renewals_open_for_notice_not_healthy": [], "urgent_topics_7d": [], "top_reasons_at_risk": []}


def test_no_score_a_week_ago():
    md = markdown(_digest(None), "Test")
    assert "| Testowa sp. z o.o. | 61 |" in md and "was" not in md


def test_score_a_week_ago():
    assert "61 (was 80)" in markdown(_digest(80.0), "Test")
