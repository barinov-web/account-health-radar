"""The evaluation helpers: stable groups for tied predictions, flag budget, precision/recall, event summary."""

import numpy as np

from ahr import evals as E


def _table(p, y):
    return E.calibration_error(np.array(p, dtype=float), np.array(y, dtype=float), bins=4)


def test_calibration_groups_are_the_same_on_every_call_for_tied_predictions():
    p = [0.1, 0.1, 0.1, 0.1, 0.4, 0.4, 0.4, 0.4, 0.4, 0.4, 0.9, 0.9]
    y = [0, 0, 1, 0, 0, 1, 0, 1, 0, 0, 1, 1]
    assert _table(p, y) == _table(p, y)


def test_calibration_groups_do_not_depend_on_input_order_when_ties_agree():
    # tied predictions with the same outcome: any order of the rows gives the same groups
    p = [0.1] * 4 + [0.4] * 4 + [0.9] * 4
    y = [0] * 4 + [0] * 4 + [1] * 4
    base = _table(p, y)
    rng = np.random.default_rng(7)
    for _ in range(5):
        order = rng.permutation(len(p))
        assert _table(np.array(p)[order], np.array(y)[order]) == base


def test_calibration_equal_count_bins_cover_every_row_and_sort_by_predicted_chance():
    p = list(np.linspace(0.05, 0.95, 10))
    y = [0, 0, 0, 0, 0, 1, 0, 1, 1, 1]
    out = _table(p, y)
    sizes = [b["n"] for b in out["bins"]]
    assert sum(sizes) == 10 and max(sizes) - min(sizes) <= 1
    predicted = [b["predicted"] for b in out["bins"]]
    assert predicted == sorted(predicted)


def test_calibration_of_a_perfectly_calibrated_case_has_zero_error():
    out = E.calibration_error(np.array([0.0] * 5 + [1.0] * 5), np.array([0.0] * 5 + [1.0] * 5), bins=2)
    assert out["ece"] == 0.0 and out["brier"] == 0.0


def test_flag_budget_flags_the_k_highest_per_day_and_breaks_ties_by_row_order():
    values = np.array([5.0, 5.0, 5.0, 1.0, 9.0, 2.0])
    days = np.array([1, 1, 1, 1, 2, 2])
    flags = E.flag_budget(values, days, {1: 2, 2: 1})
    assert flags.tolist() == [True, True, False, False, True, False]


def test_precision_and_recall():
    flags = np.array([True, True, False, False])
    y = np.array([True, False, True, False])
    assert E.pr(flags, y) == {"flagged": 2, "precision": 0.5, "recall": 0.5}


def _event(story, detected, lead=None, arr=1000, right=None):
    e = {"story": story, "detected": detected, "ever_flagged_120d": detected, "arr_pln": arr}
    if detected:
        e.update({"lead_days": lead, "playbook_right": right})
    return e


def test_event_summary_on_a_tiny_case():
    evs = [_event("price", True, 60, 1000, True), _event("support", True, 10, 2000, False),
           _event("silent", False, arr=500), _event("downsizing", False, arr=500)]
    out = E.event_summary(evs)
    assert out["notices"] == 4 and out["detected"] == 2 and out["detected_share"] == 0.5
    assert out["detected_30d_share"] == 0.25                    # only the 60-day lead counts
    assert out["median_lead_days"] == 35
    assert out["arr_noticed_pln"] == 4000 and out["arr_detected_30d_pln"] == 1000
    assert out["playbook_matches_cause"] == "1/2"
    assert out["detected_share_excl_silent"] == 0.667           # 2 of the 3 non-silent notices
    assert out["by_story"]["silent"] == {"notices": 1, "detected": 0, "median_lead_days": None}


def test_event_summary_of_nothing_does_not_divide_by_zero():
    out = E.event_summary([])
    assert out["notices"] == 0 and out["median_lead_days"] is None
