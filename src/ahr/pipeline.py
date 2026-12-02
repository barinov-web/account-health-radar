"""Calibration and the held-out test, as functions the CLI calls.

calibrate(): scores the calibration period, sets the bands (alert budget), fits the probability mapping and
the comparison model, and writes results/evals/calib-<name>.json and results/models/<name>.json.
test(): scores the test period with everything frozen and compares methods at the same alert budget.
"""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache

import numpy as np

from . import RESULTS_DIR, evals as E, score as S
from .topics import load_tags
from .world import d2i, load, scoring_dates

ALL_FIRST, ALL_LAST = date(2025, 3, 3), date(2026, 11, 30)
CALIB_EVENTS = (date(2025, 7, 1), date(2026, 3, 29))


@lru_cache(maxsize=8)
def all_scores(tags_run: str, rules_path: str | None = None, topic_weight_scale: float = 1.0) -> tuple:
    """Weekly scores of every active account, 3 Mar 2025 to 30 Nov 2026 (cached per setup)."""
    r = dict(S.rules(rules_path) if rules_path else S.rules())
    if topic_weight_scale != 1.0:
        r["weights"] = {**r["weights"], "risk_topics": r["weights"]["risk_topics"] * topic_weight_scale}
    tags = load_tags(tags_run) if tags_run != "none" else {}
    accs = load()
    out = []
    for d in scoring_dates(ALL_FIRST, ALL_LAST):
        day = d2i(d)
        for a in accs.values():
            if a.is_scorable(day):
                out.append(S.score_account(a, day, tags, r))
    return tuple(out)


def select(scores, first: date, last: date) -> list:
    lo, hi = d2i(first), d2i(last)
    return [s for s in scores if lo <= s.day <= hi]


def rebanded(scores, bands: dict) -> np.ndarray:
    h = np.array([s.health for s in scores])
    return h < bands["at_risk_below"]


def calibrate(tags_run: str, name: str, rules_path: str | None = None) -> dict:
    sc_all = all_scores(tags_run, rules_path)
    cal = select(sc_all, *E.CALIB)
    y = E.labels(cal)
    h = np.array([s.health for s in cal])
    bands = E.set_bands(cal, y)
    flags = h < bands["at_risk_below"]
    platt = S.fit_platt(h, y.astype(float))
    p = S.platt(platt, h)
    X = np.array([S.feature_vector(s) for s in cal])
    logit = S.fit_logistic(X, y.astype(float), l2=1.0)
    ev_scores = select(sc_all, E.CALIB[0], CALIB_EVENTS[1])
    ev_flags = rebanded(ev_scores, bands)
    evs = E.events(ev_scores, ev_flags, *CALIB_EVENTS)
    rules = S.rules(rules_path) if rules_path else S.rules()
    out = {
        "name": name, "rules": rules["version"], "tags": tags_run,
        "period": [str(E.CALIB[0]), str(E.CALIB[1])], "account_weeks": len(cal), "positives": int(y.sum()),
        "bands": bands,
        "at_risk": E.pr(flags, y),
        "ranking": E.ranking(100 - h, y),
        "baseline_ranking": E.ranking(E.baseline_values(cal), y),
        "probability": E.calibration_error(p, y.astype(float)),
        "events": E.event_summary(evs),
        "false_alarms": E.false_alarms(cal, flags),
        "signal_means": {k: {"leavers": round(float(X[y, i].mean()), 3), "others": round(float(X[~y, i].mean()), 3)}
                         for i, k in enumerate(S.FEATURES)},
    }
    (RESULTS_DIR / "evals").mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "evals" / f"calib-{name}.json").write_text(json.dumps(out, indent=1) + "\n")
    S.save_model(name, {"rules": rules["version"], "tags": tags_run, "bands": bands, "platt": platt,
                        "logistic": logit})
    return out


def method_rows(test_sc, y, k_per_day, days, flags_rules, evs_scores, ev_flags_rules, model, tags_run, rules_path):
    rows = {}
    h = np.array([s.health for s in test_sc])
    rows["rules"] = _row(flags_rules, 100 - h, y, E.event_summary(E.events(evs_scores, ev_flags_rules, *E.TEST_EVENTS)))
    # baseline at the same alert budget
    bv = E.baseline_values(test_sc)
    fb = E.flag_budget(bv, days, k_per_day)
    bv_ev = E.baseline_values(evs_scores)
    ev_days = np.array([s.day for s in evs_scores])
    k_ev = _k_per_day(evs_scores, ev_flags_rules)
    rows["baseline"] = _row(fb, bv, y, E.event_summary(E.events(evs_scores, E.flag_budget(bv_ev, ev_days, k_ev),
                                                                *E.TEST_EVENTS)))
    # the baseline rule as it is (fires on its own condition, no budget)
    fires = bv >= 1.0
    rows["baseline_rule_as_is"] = _row(fires, bv, y,
                                       E.event_summary(E.events(evs_scores, bv_ev >= 1.0, *E.TEST_EVENTS)))
    # a random list of the same size each week (what any list would catch by chance)
    rng = np.random.default_rng(0)
    rv, rve = rng.random(len(test_sc)), rng.random(len(evs_scores))
    rows["random_list"] = _row(E.flag_budget(rv, days, k_per_day), rv, y,
                               E.event_summary(E.events(evs_scores, E.flag_budget(rve, ev_days, k_ev), *E.TEST_EVENTS)))
    # logistic model on the same signals, trained on calibration
    X = np.array([S.feature_vector(s) for s in test_sc])
    pl = S.predict_logistic(model["logistic"], X)
    fl = E.flag_budget(pl, days, k_per_day)
    Xe = np.array([S.feature_vector(s) for s in evs_scores])
    ple = S.predict_logistic(model["logistic"], Xe)
    rows["logistic"] = _row(fl, pl, y, E.event_summary(E.events(evs_scores, E.flag_budget(ple, ev_days, k_ev),
                                                                *E.TEST_EVENTS)))
    rows["logistic"]["probability"] = E.calibration_error(pl, y.astype(float))
    return rows


def _k_per_day(scores, flags) -> dict:
    k = {}
    for s, f in zip(scores, flags, strict=True):
        k[s.day] = k.get(s.day, 0) + int(f)
    return k


def _row(flags, risk, y, ev) -> dict:
    return {"at_budget": E.pr(flags, y), "ranking": E.ranking(np.asarray(risk, dtype=float), y), "events": ev}


def test(tags_run: str, name: str, model_name: str, rules_path: str | None = None, extra_tags: tuple = ()) -> dict:
    model = S.load_model(model_name)
    bands = model["bands"]
    sc_all = all_scores(tags_run, rules_path)
    test_sc = select(sc_all, *E.TEST)
    y = E.labels(test_sc)
    days = np.array([s.day for s in test_sc])
    flags = rebanded(test_sc, bands)
    k_per_day = _k_per_day(test_sc, flags)
    evs_scores = select(sc_all, date(2025, 12, 1), E.TEST_EVENTS[1])
    ev_flags = rebanded(evs_scores, bands)
    h = np.array([s.health for s in test_sc])
    p = S.platt(model["platt"], h)
    rows = method_rows(test_sc, y, k_per_day, days, flags, evs_scores, ev_flags, model, tags_run, rules_path)
    rows["rules"]["probability"] = E.calibration_error(p, y.astype(float))
    rows["rules"]["false_alarms"] = E.false_alarms(test_sc, flags)
    rows["rules"]["event_list"] = E.events(evs_scores, ev_flags, *E.TEST_EVENTS)
    # same rules, other topic sources (the AI's contribution)
    for alt in extra_tags:
        sc_alt = all_scores(alt, rules_path)
        t_alt = select(sc_alt, *E.TEST)
        e_alt = select(sc_alt, date(2025, 12, 1), E.TEST_EVENTS[1])
        h_alt = np.array([s.health for s in t_alt])
        f_alt = E.flag_budget(100 - h_alt, np.array([s.day for s in t_alt]), k_per_day)
        fe_alt = E.flag_budget(100 - np.array([s.health for s in e_alt]), np.array([s.day for s in e_alt]),
                               _k_per_day(evs_scores, ev_flags))
        rows[f"rules_tags_{alt}"] = _row(f_alt, 100 - h_alt, y,
                                         E.event_summary(E.events(e_alt, fe_alt, *E.TEST_EVENTS)))
    rules = S.rules(rules_path) if rules_path else S.rules()
    out = {"name": name, "rules": rules["version"], "tags": tags_run, "model": model_name, "bands": bands,
           "period": [str(E.TEST[0]), str(E.TEST[1])], "events_period": [str(E.TEST_EVENTS[0]), str(E.TEST_EVENTS[1])],
           "account_weeks": len(test_sc), "positives": int(y.sum()),
           "alerts_per_week": round(float(np.mean(list(k_per_day.values()))), 1),
           "accounts_per_week": round(len(test_sc) / len(k_per_day), 1),
           "methods": rows}
    (RESULTS_DIR / "evals" / f"test-{name}.json").write_text(json.dumps(out, indent=1) + "\n")
    return out
