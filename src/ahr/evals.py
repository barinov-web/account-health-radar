"""Time-split evaluation: tune on the past, test on the future, never the other way round.

- Calibration period: scores every Monday from 3 Mar 2025 to 29 Dec 2025; outcomes (notices) up to 29 Mar 2026.
- Test period: scores every Monday from 6 Apr 2026 to 31 Aug 2026; outcomes up to 29 Nov 2026.
  The label windows do not overlap, so no outcome used for tuning is used for testing.
- Label of an account-week: the account gives notice in the next 90 days.
- Events: every notice from 6 Apr to 29 Nov 2026, looking at the frozen radar's weekly scores from 1 Dec 2025
  up to the notice. Detected = At-risk at the last score before the notice (at most 14 days before); the lead
  time counts from the start of that uninterrupted At-risk run (one missed week allowed), so it can start
  before April. The lenient "At-risk at any time in the 120 days before" is kept as `ever_flagged_120d`.

Only this module (and the reason check) reads the hidden truth, and only for outcomes and stories.
"""

from __future__ import annotations

import gzip
import json
from collections import Counter, defaultdict
from datetime import date

import numpy as np

from . import TRUTH_DIR, score as S
from .playbooks import STORY_PLAYBOOK, choose
from .world import d2i, i2d, load

CALIB = (date(2025, 3, 3), date(2025, 12, 29))
TEST = (date(2026, 4, 6), date(2026, 8, 31))
TEST_EVENTS = (date(2026, 4, 6), date(2026, 11, 29))
HORIZON = 90
LOOKBACK = 120
ALERT_SHARE = 0.07          # alert budget used to set the At-risk band on calibration
WATCH_SHARE = 0.20          # At-risk + Neutral


def truth_accounts() -> dict:
    with gzip.open(TRUTH_DIR / "accounts.jsonl.gz", "rt", encoding="utf-8") as fh:
        return {r["account_id"]: r for r in map(json.loads, fh)}


def labels(scores: list[S.Score], horizon: int = HORIZON) -> np.ndarray:
    accs = load()
    y = []
    for s in scores:
        n = accs[s.account_id].notice_day
        y.append(n is not None and s.day <= n < s.day + horizon)
    return np.array(y, dtype=bool)


def baseline_values(scores: list[S.Score]) -> np.ndarray:
    accs = load()
    return np.array([S.baseline(accs[s.account_id], s.day) for s in scores])


def flag_budget(values: np.ndarray, days: np.ndarray, k_per_day: dict) -> np.ndarray:
    """Flag the k highest-risk accounts on each scoring day (same alert count for every method)."""
    flags = np.zeros(len(values), dtype=bool)
    for day in np.unique(days):
        idx = np.flatnonzero(days == day)
        k = k_per_day.get(int(day), 0)
        if k:
            top = idx[np.argsort(-values[idx], kind="stable")[:k]]
            flags[top] = True
    return flags


def pr(flags: np.ndarray, y: np.ndarray) -> dict:
    tp = int(np.sum(flags & y))
    return {"flagged": int(flags.sum()), "precision": round(tp / max(flags.sum(), 1), 3),
            "recall": round(tp / max(y.sum(), 1), 3)}


def ranking(risk: np.ndarray, y: np.ndarray) -> dict:
    order = np.argsort(-risk, kind="stable")
    n = len(risk)
    base = y.mean()
    top10, top20 = order[: n // 10], order[: n // 5]
    return {"base_rate": round(float(base), 4), "lift_top10": round(float(y[top10].mean() / base), 2) if base else 0,
            "recall_top20": round(float(y[top20].sum() / max(y.sum(), 1)), 3),
            "precision_top20": round(float(y[top20].mean()), 3)}


def calibration_error(p: np.ndarray, y: np.ndarray, bins: int = 10) -> dict:
    """Expected calibration error over equal-count bins, Brier score, and the Brier of always saying the base rate."""
    order = np.argsort(p, kind="stable")  # ties in a fixed order on every platform
    ece = 0.0
    table = []
    for chunk in np.array_split(order, bins):
        if len(chunk) == 0:
            continue
        pm, ym = float(p[chunk].mean()), float(y[chunk].mean())
        ece += len(chunk) / len(p) * abs(pm - ym)
        table.append({"predicted": round(pm, 4), "observed": round(ym, 4), "n": int(len(chunk))})
    brier = float(np.mean((p - y) ** 2))
    brier_base = float(np.mean((y.mean() - y) ** 2))
    return {"ece": round(ece, 4), "brier": round(brier, 5), "brier_base_rate": round(brier_base, 5), "bins": table}


def events(scores: list[S.Score], flags: np.ndarray, first: date, last: date) -> list[dict]:
    """Every notice in [first, last]. Detected = the account was At-risk at its last score before the notice
    (within 14 days). Lead time = days from the start of that uninterrupted At-risk run (one missed week
    allowed) to the notice. `ever_flagged_120d` is the lenient version, kept for reference: a random list of
    the same size flags most accounts at least once in 17 weeks."""
    accs, truth = load(), truth_accounts()
    by_acc = defaultdict(list)
    for s, f in zip(scores, flags, strict=True):
        by_acc[s.account_id].append((s.day, bool(f), s))
    out = []
    for a in accs.values():
        n = a.notice_day
        if n is None or not (d2i(first) <= n <= d2i(last)):
            continue
        weeks = sorted([(d, f, s) for d, f, s in by_acc.get(a.id, []) if n - LOOKBACK <= d <= n], key=lambda x: x[0])
        t = truth[a.id]
        ev = {"account_id": a.id, "notice": str(i2d(n)), "story": t["story"], "weeks_scored": len(weeks),
              "ever_flagged_120d": any(f for _, f, _ in weeks), "arr_pln": int(a.info["arr_pln"]), "detected": False}
        if weeks and n - weeks[-1][0] <= 14 and weeks[-1][1]:
            i = len(weeks) - 1
            start = i
            while i > 0:
                if weeks[i - 1][1]:
                    start = i = i - 1
                elif i > 1 and weeks[i - 2][1]:          # one missed week inside the run
                    start = i = i - 2
                else:
                    break
            d0, _, s0 = weeks[start]
            ev.update({"detected": True, "first_flag": str(i2d(d0)), "lead_days": int(n - d0),
                       "reasons_at_flag": s0.top_reasons(3), "playbook_at_flag": choose(s0)["main"]})
            ev["playbook_right"] = ((STORY_PLAYBOOK.get(t["story"]) == ev["playbook_at_flag"])
                                    if t["story"] in STORY_PLAYBOOK else None)
        out.append(ev)
    return out


def event_summary(evs: list[dict]) -> dict:
    n = len(evs)
    det = [e for e in evs if e["detected"]]
    leads = sorted(e["lead_days"] for e in det)
    early = [e for e in det if e["lead_days"] >= 30]
    non_silent = [e for e in evs if e["story"] != "silent"]
    pb = [e for e in det if e.get("playbook_right") is not None]
    by_story = {}
    for st in sorted({e["story"] for e in evs}):
        es = [e for e in evs if e["story"] == st]
        ds = [e for e in es if e["detected"]]
        by_story[st] = {"notices": len(es), "detected": len(ds),
                        "median_lead_days": int(np.median([e["lead_days"] for e in ds])) if ds else None}
    return {
        "notices": n, "detected": len(det), "detected_share": round(len(det) / max(n, 1), 3),
        "ever_flagged_120d_share": round(sum(e["ever_flagged_120d"] for e in evs) / max(n, 1), 3),
        "detected_30d_share": round(len(early) / max(n, 1), 3),
        "detected_share_excl_silent": round(len([e for e in non_silent if e["detected"]]) / max(len(non_silent), 1), 3),
        "detected_30d_share_excl_silent": round(len([e for e in non_silent if e["detected"] and e["lead_days"] >= 30])
                                                / max(len(non_silent), 1), 3),
        "median_lead_days": int(np.median(leads)) if leads else None,
        "arr_noticed_pln": int(sum(e["arr_pln"] for e in evs)),
        "arr_detected_30d_pln": int(sum(e["arr_pln"] for e in early)),
        "playbook_matches_cause": f"{sum(e['playbook_right'] for e in pb)}/{len(pb)}",
        "by_story": by_story,
    }


def false_alarms(scores: list[S.Score], flags: np.ndarray) -> dict:
    """At-risk flags on accounts that did not give notice within 180 days: what was going on (from the truth)."""
    accs, truth = load(), truth_accounts()
    y180 = labels(scores, 180)
    kinds = Counter()
    accounts = set()
    for s, f, y in zip(scores, flags, y180, strict=True):
        if not f or y:
            continue
        accounts.add(s.account_id)
        t = truth[s.account_id]
        eps = [e["kind"] for e in t["episodes"] if -60 <= s.day - d2i(e["date"]) <= 150]
        if t["fate"] == "churn" and accs[s.account_id].notice_day is None:
            kinds["leaves later (notice after the data ends)"] += 1
        elif t["fate"] == "churn":
            kinds["gives notice 6+ months later"] += 1
        elif eps:
            kinds[eps[0]] += 1
        else:
            kinds["no episode (noise)"] += 1
    total = int(sum(kinds.values()))
    return {"flags_without_notice_180d": total, "share_of_flags": round(total / max(int(flags.sum()), 1), 3),
            "accounts": len(accounts), "why": dict(kinds.most_common())}


def set_bands(scores: list[S.Score], y: np.ndarray, share: float = ALERT_SHARE, watch: float = WATCH_SHARE) -> dict:
    """At-risk: the lowest `share` of scores in the calibration period (the alert budget, about 10 accounts per
    CSM). Neutral: the next part up to `watch` (a watch list). Healthy: the rest."""
    h = np.array([s.health for s in scores])
    return {"at_risk_below": float(np.round(np.quantile(h, share), 1)),
            "healthy_from": float(np.round(np.quantile(h, watch), 1))}
