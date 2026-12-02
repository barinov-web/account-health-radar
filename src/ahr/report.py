"""The weekly run (scores, CRM fields, alerts, digest) and the AI write-ups (briefs, QBR drafts).

Logs written here are masked and kept `log_retention_days` (`ahr purge`).
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import numpy as np

from . import RESULTS_DIR, TODAY, WORK_DIR, briefs as B, crm, digest, evals as E, qbr, score as S
from .brain import Brain
from .generator import CSMS
from .playbooks import choose
from .privacy import has_personal_data
from .settings import settings
from .topics import load_tags
from .world import d2i, i2d, load

CSM_NAME = dict(CSMS)


def _scores_on(day: int, tags: dict) -> dict[str, S.Score]:
    return {a.id: S.score_account(a, day, tags) for a in load().values() if a.is_scorable(day)}


def _model() -> dict:
    return S.load_model("final")


def log(event: str, **fields) -> None:
    """Pipeline log: one JSON line per event, checked for personal data before writing."""
    d = WORK_DIR / "logs"
    d.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **fields}, ensure_ascii=False)
    if has_personal_data(line):
        line = json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event,
                           "note": "fields dropped: personal data"})
    with open(d / f"{date.today()}.jsonl", "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def weekly(d: date, send: bool = False) -> dict:
    tags = load_tags(settings()["topics"]["source"])
    day = d2i(d)
    now = _scores_on(day, tags)
    before = _scores_on(day - 7, tags)
    four = _scores_on(day - 28, tags)
    accs = load()
    pbs = {a: choose(s) for a, s in now.items()}
    platt = _model()["platt"]
    chances = {a: float(S.platt(platt, s.health)) for a, s in now.items()}
    batches = crm.hubspot_batch(list(now.values()), pbs, chances)
    alert_ids = crm.alerts_due(now, before, four, settings()["alerts"]["drop_points"])
    slack = {a: crm.slack_message(now[a], accs[a].info, pbs[a], CSM_NAME[accs[a].info["csm"]],
                                  before[a].health if a in before else None,
                                  four_weeks_ago=four[a].health if a in four else None) for a in alert_ids}
    out_dir = crm.write_outputs(str(d), batches, slack)
    dg = digest.build(now, before, accs, pbs, tags)
    (out_dir / "digest.json").write_text(json.dumps(dg, indent=1, ensure_ascii=False))
    (out_dir / "digest.md").write_text(digest.markdown(dg, settings()["company"]["name"]))
    sent = crm.send(batches, slack) if send else None
    log("weekly", date=str(d), accounts=len(now), alerts=len(alert_ids), sent=sent)
    return {"date": str(d), "accounts": len(now), "bands": dg["bands"], "alerts": len(alert_ids),
            "outbox": str(out_dir), "sent": sent}


def one_brief(account_id: str, d: date, brain: Brain, version: str = "v3") -> dict:
    tags = load_tags(settings()["topics"]["source"])
    a = load()[account_id]
    s = S.score_account(a, d2i(d), tags)
    fx = B.facts(a, s, tags, float(S.platt(_model()["platt"], s.health)))
    raw, usage = B.write_brief(brain, fx, version, key=f"{account_id}_{d}")
    chk = B.check(raw, fx)
    log("brief", account=account_id, date=str(d), passed=chk["passed"], cost_usd=usage.get("cost_usd"))
    return {"brief": raw, "check": chk, "usage": usage}


def reference_set(n_churn: int = 30, n_false: int = 10, n_other: int = 10, seed: int = 11) -> list[tuple[str, int]]:
    """50 (account, day) pairs from the test period: leavers at their first flag, flags on accounts that did
    not leave, and Neutral/Healthy accounts. Picked from the frozen test results, before any brief was written."""
    test = json.loads((RESULTS_DIR / "evals" / "test-final.json").read_text())
    rng = np.random.default_rng(seed)
    evs = [e for e in test["methods"]["rules"]["event_list"] if e["detected"]]
    evs = sorted(evs, key=lambda e: e["account_id"])
    pick = [evs[i] for i in sorted(rng.choice(len(evs), min(n_churn, len(evs)), replace=False))]
    out = [(e["account_id"], d2i(e["first_flag"])) for e in pick]
    tags = load_tags(test["tags"])
    from .pipeline import all_scores, select
    sc = select(all_scores(test["tags"]), *E.TEST)
    y180 = E.labels(sc, 180)
    bands = test["bands"]
    fa = [s for s, y in zip(sc, y180, strict=True) if s.health < bands["at_risk_below"] and not y]
    seen = {a for a, _ in out}
    fa_acc = sorted({s.account_id for s in fa} - seen)
    for aid in rng.choice(fa_acc, min(n_false, len(fa_acc)), replace=False):
        cands = [s for s in fa if s.account_id == aid]
        out.append((aid, cands[0].day))
        seen.add(aid)
    others = sorted({s.account_id for s in sc if s.health >= bands["at_risk_below"]} - seen)
    for aid in rng.choice(others, n_other, replace=False):
        cands = [s for s in sc if s.account_id == aid]
        out.append((aid, cands[int(rng.integers(0, len(cands)))].day))
    del tags
    return out


def calib_set(n: int = 12, seed: int = 5) -> list[tuple[str, int]]:
    """Briefs used to tune the brief prompt: At-risk accounts in the calibration period (2025)."""
    from .pipeline import all_scores, select
    model = _model()
    sc = [s for s in select(all_scores(model["tags"]), *E.CALIB) if s.health < model["bands"]["at_risk_below"]]
    rng = np.random.default_rng(seed)
    accs = sorted({s.account_id for s in sc})
    out = []
    for aid in rng.choice(accs, n, replace=False):
        c = [s for s in sc if s.account_id == aid]
        out.append((aid, c[int(rng.integers(0, len(c)))].day))
    return out


def today_set(n: int | None = None) -> list[tuple[str, int]]:
    """Every account At-risk today, largest first (n limits it)."""
    tags = load_tags(settings()["topics"]["source"])
    day = d2i(TODAY)
    now = _scores_on(day, tags)
    accs = load()
    risky = [s for s in now.values() if s.band == "At-risk"]
    risky.sort(key=lambda s: -int(accs[s.account_id].info["arr_pln"]))
    return [(s.account_id, day) for s in risky[:n]]


def many_briefs(which: str, brain: Brain, run: str, version: str, workers: int = 3) -> dict:
    tags = load_tags(settings()["topics"]["source"])
    pairs = {"reference": reference_set, "today": today_set, "calib": calib_set}[which]()
    accs = load()
    platt = _model()["platt"]

    def one(pair):
        aid, day = pair
        s = S.score_account(accs[aid], day, tags)
        fx = B.facts(accs[aid], s, tags, float(S.platt(platt, s.health)))
        key = f"{aid}_{i2d(day)}"
        path = RESULTS_DIR / "runs" / run / f"{key}.json"
        if brain.name == "replay":
            # check what the model actually saw; and that today's code still builds the same facts
            saved = json.loads((RESULTS_DIR / "runs" / brain.dir.name / f"{key}.json").read_text())
            raw, usage = saved["raw"], saved["usage"]
            # any change to the facts (a number, a quote, a sentence) means the saved brief is out of date
            drift = json.loads(json.dumps(fx)) != saved["facts"]
            fx = saved["facts"]
        elif path.exists():
            saved = json.loads(path.read_text())
            raw, usage = saved["raw"], saved["usage"]
        else:
            for attempt in range(3):
                try:
                    raw, usage = B.write_brief(brain, fx, version, key)
                    break
                except Exception:  # noqa: BLE001
                    if attempt == 2:
                        raise
                    time.sleep(5)
            if brain.name != "replay":
                B.save(run, key, fx, raw, usage)
        return {"account_id": aid, "date": str(i2d(day)), "band": s.band, "health": s.health,
                "check": B.check(json.loads(json.dumps(raw)), fx), "usage": usage,
                "facts_drift": bool(brain.name == "replay" and drift)}

    with ThreadPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(one, pairs))
    if brain.name != "replay":
        (RESULTS_DIR / "runs" / run).mkdir(parents=True, exist_ok=True)
        (RESULTS_DIR / "runs" / run / "run.json").write_text(json.dumps(
            {"brain": brain.name, "model": brain.model, "prompt": version, "set": which, "pairs": len(pairs)},
            indent=1))
    n_num = sum(r["check"]["numbers"] for r in rows)
    n_num_ok = sum(r["check"]["numbers_found"] for r in rows)
    n_q = sum(r["check"]["quotes"] for r in rows)
    n_q_ok = sum(r["check"]["quotes_found"] for r in rows)
    lat = sorted(r["usage"].get("latency_s", 0) for r in rows)
    summary = {
        "set": which, "run": run, "briefs": len(rows),
        "numbers": n_num, "numbers_found_in_data": n_num_ok, "numbers_share": round(n_num_ok / max(n_num, 1), 4),
        "quotes": n_q, "quotes_found_word_for_word": n_q_ok, "quotes_share": round(n_q_ok / max(n_q, 1), 4),
        "briefs_with_unknown_sources": sum(1 for r in rows if r["check"]["unknown_sources"]),
        "briefs_with_emotion_words": sum(1 for r in rows if r["check"]["emotion_words"]),
        "briefs_with_internal_codes": sum(1 for r in rows if r["check"].get("code_words")),
        "briefs_passed_all_checks": sum(1 for r in rows if r["check"]["passed"]),
        "cost_usd_per_brief": round(float(np.mean([r["usage"].get("cost_usd", 0) for r in rows])), 4),
        "median_seconds": round(lat[len(lat) // 2], 1) if lat else 0,
        "facts_changed_since_the_run": sum(1 for r in rows if r.get("facts_drift")),
    }
    name = run if brain.name != "replay" else f"replay-check-{run}"
    (RESULTS_DIR / "evals").mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "evals" / f"{name}.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1) + "\n")
    return {"summary": summary, "rows": rows}


QBR_ACCOUNTS = 8


def qbr_set() -> list[tuple[str, int]]:
    """Eight mid and large accounts on TODAY: four Healthy, two Neutral, two At-risk (by ARR)."""
    tags = load_tags(settings()["topics"]["source"])
    day = d2i(TODAY)
    now = _scores_on(day, tags)
    accs = load()
    out = []
    for b, n in (("Healthy", 4), ("Neutral", 2), ("At-risk", 2)):
        c = [s for s in now.values() if s.band == b and accs[s.account_id].info["segment"] != "small"
             and day - accs[s.account_id].first_day > 300]
        c.sort(key=lambda s: -int(accs[s.account_id].info["arr_pln"]))
        out += [(s.account_id, day) for s in c[:n]]
    return out


def qbrs(brain: Brain, run: str, version: str) -> dict:
    tags = load_tags(settings()["topics"]["source"])
    accs = load()
    rows = []
    for aid, day in qbr_set():
        fx = qbr.facts(accs[aid], day, tags)
        key = f"{aid}_{i2d(day)}"
        path = RESULTS_DIR / "runs" / run / f"{key}.json"
        drift = False
        if brain.name == "replay":
            saved = json.loads((RESULTS_DIR / "runs" / brain.dir.name / f"{key}.json").read_text())
            drift = json.loads(json.dumps(fx)) != saved["facts"]
        if brain.name != "replay" and path.exists():
            saved = json.loads(path.read_text())
            raw, usage = saved["raw"], saved["usage"]
        else:
            raw, u = brain.complete_json(qbr.system_prompt(version), qbr.user_message(fx), qbr.SCHEMA, key=key)
            usage = u.__dict__
            if brain.name != "replay":
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"key": key, "facts": fx, "raw": raw, "usage": usage}, ensure_ascii=False,
                                           indent=1))
        rows.append({"account_id": aid, "date": str(i2d(day)), "check": qbr.check(raw, fx), "usage": usage,
                     "facts_drift": drift})
    if brain.name != "replay":
        (RESULTS_DIR / "runs" / run / "run.json").write_text(json.dumps(
            {"brain": brain.name, "model": brain.model, "prompt": version, "drafts": len(rows)}, indent=1))
    n = sum(r["check"]["numbers"] for r in rows)
    ok = sum(r["check"]["numbers_found"] for r in rows)
    summary = {"drafts": len(rows), "numbers": n, "numbers_found_in_data": ok,
               "numbers_share": round(ok / max(n, 1), 4),
               "drafts_passed_all_checks": sum(1 for r in rows if r["check"]["passed"]),
               "cost_usd_per_draft": round(float(np.mean([r["usage"].get("cost_usd", 0) for r in rows])), 4),
               "facts_changed_since_the_run": sum(1 for r in rows if r["facts_drift"])}
    name = "qbr" if brain.name != "replay" else "replay-check-qbr"
    (RESULTS_DIR / "evals" / f"{name}.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1) + "\n")
    return {"summary": summary, "rows": rows}


def purge(today: date) -> int:
    keep = settings()["privacy"]["log_retention_days"]
    n = 0
    for sub in ("logs", "outbox"):
        d = WORK_DIR / sub
        if not d.exists():
            continue
        for p in sorted(d.iterdir()):
            stem = p.stem if p.is_file() else p.name
            try:
                when = date.fromisoformat(stem[:10])
            except ValueError:
                continue
            if when < today - timedelta(days=keep):
                if p.is_dir():
                    for f in sorted(p.rglob("*"), reverse=True):
                        f.unlink() if f.is_file() else f.rmdir()
                    p.rmdir()
                else:
                    p.unlink()
                n += 1
    return n
