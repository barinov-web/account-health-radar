"""Health score: 100 minus the points each risk signal takes away, with the reason for each point.

Also here: the simple baseline rule (logins down and tickets up) and a logistic model on the same
signals, both used only for comparison in the evals.
"""

from __future__ import annotations

import json
import math
import tomllib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import CONFIG_DIR, RESULTS_DIR
from .signals import SIGNAL_LABELS, Signal, compute, next_renewal, ramp
from .world import AccountData

RISK_SIGNALS = ("usage", "employees", "payroll_quality", "payday_tickets", "open_tickets", "zus_import", "modules",
                "overdue", "nps", "contact_change", "risk_topics", "onboarding", "meetings", "bureau")


@lru_cache(maxsize=4)
def rules(path: str = str(CONFIG_DIR / "health_rules.toml")) -> dict:
    with open(path, "rb") as fh:
        return tomllib.load(fh)


@dataclass
class Score:
    account_id: str
    day: int
    health: float
    band: str
    points: dict                     # signal -> points lost (negative for expansion: points given back)
    signals: dict                    # signal -> Signal
    days_to_renewal: int | None = None
    renewal: dict | None = None
    reasons: list = field(default_factory=list)
    scale: float = 1.0               # points_scale of the rules that made this score

    def top_reasons(self, n: int = 3, causes_only: bool = False) -> list[str]:
        """The biggest point losses. `causes_only` leaves out context that is not a cause the CSM can act on
        (served through an accounting office; the renewal multiplier is never a reason on its own)."""
        skip = ("renewal", "bureau") if causes_only else ("renewal",)
        lost = [(k, v) for k, v in self.points.items() if v > 0.5 and k not in skip]
        return [k for k, _ in sorted(lost, key=lambda kv: -kv[1])[:n]]


def band(health: float, r: dict) -> str:
    if health < r["bands"]["at_risk_below"]:
        return "At-risk"
    if health >= r["bands"]["healthy_from"]:
        return "Healthy"
    return "Neutral"


def score_account(a: AccountData, day: int, tags: dict, r: dict | None = None) -> Score:
    r = r or rules()
    w = r["weights"]
    sigs = compute(a, day, tags, r)
    scale = r.get("points_scale", 1.0)
    w = {k: v * scale for k, v in w.items()}
    points = {k: w[k] * sigs[k].risk for k in RISK_SIGNALS}
    base_lost = math.fsum(points.values())   # exact sum: the same result on every Python version
    dtr, ren = next_renewal(a, day)
    amp = r["renewal_amplify"]
    if dtr is not None:
        prox = ramp(amp["from_days"] - dtr, 0, amp["from_days"] - amp["full_days"])
        extra = min(prox * amp["max_share"] * base_lost, w["renewal"] * 4)
        points["renewal"] = extra
        price = int(ren["price_change_pct"])
        sigs["renewal"] = Signal("renewal", prox, f"Renewal on {ren['renewal_date']}, in {dtr} days"
                                 + (f", with a {ren['price_change_pct']}% price list change." if price else "."),
                                 {"days_to_renewal": dtr, "price_change_pct": int(ren["price_change_pct"])})
    else:
        points["renewal"] = 0.0
    points["expansion"] = -w["expansion"] * sigs["expansion"].risk
    health = float(np.clip(100 - math.fsum(points.values()), 0, 100))
    return Score(a.id, day, round(health, 1), band(health, r), {k: round(v, 2) for k, v in points.items()}, sigs, dtr,
                 ren, scale=scale)


def explain(s: Score, n: int = 4, causes_only: bool = False) -> list[dict]:
    """The biggest point losses as plain sentences, for the card, the CRM and the Slack message."""
    out = []
    for k in s.top_reasons(n, causes_only):
        out.append({"signal": k, "label": SIGNAL_LABELS[k], "points": round(s.points[k], 1), "text": s.signals[k].text,
                    "sources": s.signals[k].sources})
    if s.points.get("renewal", 0) >= 1 and not causes_only:
        out.append({"signal": "renewal", "label": SIGNAL_LABELS["renewal"], "points": round(s.points["renewal"], 1),
                    "text": s.signals["renewal"].text, "sources": []})
    if s.points.get("expansion", 0) <= -0.5:
        out.append({"signal": "expansion", "label": SIGNAL_LABELS["expansion"],
                    "points": round(s.points["expansion"], 1),
                    "text": s.signals["expansion"].text, "sources": s.signals["expansion"].sources})
    return out


# ------------------------------------------------------------------ baseline and logistic model

def baseline(a: AccountData, day: int) -> float:
    """The simple rule many teams start with: logins fell and tickets rose. Returns a ranking value;
    > 1 means the rule fires (logins down at least 30% and more tickets than usual)."""
    w_now = day // 7
    now = [a.weeks[w]["logins"] for w in range(w_now - 4, w_now) if w in a.weeks]
    before = [a.weeks[w]["logins"] for w in range(w_now - 16, w_now - 4) if w in a.weeks]
    if len(now) < 2 or len(before) < 4:
        return 0.0
    l_now, l_before = np.mean(now), np.mean(before)
    drop = 1 - l_now / l_before if l_before > 0 else 0.0
    o = a.t_open
    t_now = np.sum((o >= day - 30) & (o < day))
    t_before = np.sum((o >= day - 120) & (o < day - 30)) / 3
    fires = drop >= 0.3 and t_now > t_before
    return float(fires) + 0.5 * max(drop, 0) + 0.1 * min(t_now / (t_before + 1), 3)


FEATURES = RISK_SIGNALS + ("renewal", "expansion")


def feature_vector(s: Score) -> np.ndarray:
    return np.array([s.signals[k].risk if k in s.signals else 0.0 for k in FEATURES])


def fit_logistic(X: np.ndarray, y: np.ndarray, l2: float = 1.0, iters: int = 200) -> dict:
    """Plain L2 logistic regression (Newton steps). Small and dependency-free on purpose."""
    Xb = np.hstack([np.ones((len(X), 1)), X])
    beta = np.zeros(Xb.shape[1])
    reg = np.full(Xb.shape[1], l2)
    reg[0] = 0.0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-Xb @ beta))
        g = Xb.T @ (p - y) + reg * beta
        H = (Xb * (p * (1 - p))[:, None]).T @ Xb + np.diag(reg)
        step = np.linalg.solve(H, g)
        beta -= step
        if np.max(np.abs(step)) < 1e-8:
            break
    return {"intercept": float(beta[0]), "coef": dict(zip(FEATURES, map(float, beta[1:]), strict=False)), "l2": l2}


def predict_logistic(model: dict, X: np.ndarray) -> np.ndarray:
    coef = np.array([model["coef"][k] for k in FEATURES])
    return 1 / (1 + np.exp(-(model["intercept"] + X @ coef)))


def fit_platt(health: np.ndarray, y: np.ndarray) -> dict:
    """Maps a health score to the chance of a notice in the next 90 days (fitted on calibration only)."""
    m = fit_logistic(((100 - health) / 100)[:, None], y, l2=1e-3)
    return {"a": m["intercept"], "b": list(m["coef"].values())[0]}


def platt(model: dict, health) -> np.ndarray:
    x = (100 - np.asarray(health, dtype=float)) / 100
    return 1 / (1 + np.exp(-(model["a"] + model["b"] * x)))


def load_model(name: str) -> dict:
    return json.loads((RESULTS_DIR / "models" / f"{name}.json").read_text())


def save_model(name: str, model: dict) -> Path:
    p = RESULTS_DIR / "models" / f"{name}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(model, indent=1) + "\n")
    return p
