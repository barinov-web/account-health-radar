"""Build the static demo's data (site/data/) from the saved world, scores and model runs. No model calls."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

from . import RESULTS_DIR, SITE_DIR, TODAY, crm, evals as E, score as S
from .briefs import check as check_brief
from .digest import build as build_digest, markdown as digest_md
from .generator import CSMS
from .pipeline import all_scores
from .playbooks import catalog, choose
from .qbr import check as check_qbr
from .settings import settings
from .signals import CATEGORY_LABELS, ROLE_LABELS, SECTOR_LABELS, SIGNAL_LABELS, TOPIC_LABELS
from .topics import load_tags, run_usage
from .world import d2i, i2d, load

OUT = SITE_DIR / "data"
CSM_NAME = dict(CSMS)
SECTOR_LABEL, CATEGORY_LABEL = SECTOR_LABELS, CATEGORY_LABELS


def _j(out: Path, name: str, obj) -> None:
    p = out / f"{name}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _reasons(s: S.Score) -> list[dict]:
    out = []
    for k, v in sorted(s.points.items(), key=lambda kv: -abs(kv[1])):
        if abs(v) >= 0.5:
            sig = s.signals[k]
            out.append({"signal": k, "label": SIGNAL_LABELS[k], "points": round(-v, 1), "text": sig.text,
                        "sources": sig.sources[:8]})
    return out


def _timeline(a, day: int, tags: dict, back: int = 180) -> list[dict]:
    ev = []
    for t in a.tickets:
        od = d2i(t["opened"])
        if day - back <= od < day:
            closed = t["closed"] if t["closed"] and d2i(t["closed"]) < day else None
            ev.append({"type": "ticket", "id": t["ticket_id"], "date": t["opened"],
                       "title": t["subject_en"], "category": CATEGORY_LABEL[t["category"]],
                       "text_pl": f"{t['subject_pl']}. {t['body_pl']}", "text_en": f"{t['subject_en']}. {t['body_en']}",
                       "closed": closed, "days_open": (d2i(closed) if closed else day) - od,
                       "escalated": bool(t.get("escalated_on") and d2i(t["escalated_on"]) < day),
                       "reminders": [{"date": f["date"], "text_pl": f["text_pl"], "text_en": f["text_en"]}
                                     for f in t["followups"] if d2i(f["date"]) < day]})
    for m in a.messages:
        md = d2i(m["date"])
        if day - back <= md < day and (m["text_pl"] or m["kind"] == "nps"):
            from .privacy import mask
            names = [c["name"] for c in a.contacts]
            ev.append({"type": m["kind"], "id": m["message_id"], "date": m["date"], "from": ROLE_LABELS[m["from_role"]],
                       "title": m["subject_en"], "text_pl": mask(m["text_pl"], names), "text_en": mask(m["text_en"],
                           names),
                       "topics": [TOPIC_LABELS[t] for t in tags.get(m["message_id"], [])],
                       "nps": int(m["nps_score"]) if m["nps_score"] != "" else None})
    for r in a.payroll:
        rd = d2i(r["run_date"])
        if day - back <= rd < day - 5 and (
                int(r["corrections"]) >= 2 or r["status"] != "on_time" or r["zus_status"] == "rejected"):
            what = []
            if r["status"] == "not_run":
                what.append("payroll not run in the system")
            if int(r["corrections"]) >= 2:
                what.append(f"{r['corrections']} corrections after the run")
            if r["status"] == "late":
                what.append("run after the pay date")
            if r["zus_status"] == "rejected":
                what.append("ZUS declaration rejected")
            ev.append({"type": "payroll", "id": f"payroll:{r['period']}", "date": r["run_date"],
                       "title": f"Payroll {r['period']}: " + ", ".join(what)})
    for c in a.contacts:
        if c["start"] and day - back <= d2i(c["start"]) < day and c["role"] == "hr_lead":
            ev.append({"type": "contact", "id": c["contact_id"], "date": c["start"], "title": "New HR/payroll lead"})
    for g in a.meetings:
        gd = d2i(g["date"])
        if day - back <= gd < day:
            ev.append({"type": "meeting", "id": g["meeting_id"], "date": g["date"],
                       "title": f"{'QBR' if g['type'] == 'qbr' else g['type'].replace('_', '-').capitalize()} "
                                f"{g['status']}"})
    for r in a.invoices:
        due = d2i(r["due"])
        if day - back <= due < day:
            late = (d2i(r["paid"]) if r["paid"] and d2i(r["paid"]) < day else day) - due
            if late > 10:
                ev.append({"type": "invoice", "id": r["invoice_id"], "date": r["due"],
                           "title": f"Invoice {r['invoice_id']} "
                           + ("paid" if r["paid"] and d2i(r["paid"]) < day else "unpaid")
                           + f" {late} days after the due date"})
    return sorted(ev, key=lambda e: e["date"], reverse=True)


def _history(scores_by_acc: dict, aid: str, last_day: int) -> list:
    return [[str(i2d(s.day)), s.health] for s in scores_by_acc.get(aid, []) if s.day <= last_day]


def _usage(a, day: int, weeks: int = 52) -> list:
    out = []
    for w in range(day // 7 - weeks, day // 7):
        if w in a.weeks:
            u = a.weeks[w]
            out.append([str(i2d(w * 7)), u["logins"], u["active_users"], u["employees"]])
    return out


def _volume(sc: list, drop_points: float) -> dict:
    """Alerts and At-risk churn per week over the last six months, and accounts flagged in the test period."""
    by_day: dict[int, dict] = {}
    for s in sc:
        by_day.setdefault(s.day, {})[s.account_id] = s
    days = sorted(by_day)
    alerts, entered, at_risk = [], [], []
    for i, d in enumerate(days):
        if i < 4 or i2d(d) < date(2026, 6, 1):
            continue
        now, before, four = by_day[d], by_day[days[i - 1]], by_day[days[i - 4]]
        alerts.append(len(crm.alerts_due(now, before, four, drop_points)))
        entered.append(sum(1 for k, x in now.items()
                           if x.band == "At-risk" and (k not in before or before[k].band != "At-risk")))
        at_risk.append(sum(1 for x in now.values() if x.band == "At-risk"))
    flagged = {s.account_id for s in sc if E.TEST[0] <= i2d(s.day) <= E.TEST[1] and s.band == "At-risk"}
    test_weeks = sum(1 for d in days if E.TEST[0] <= i2d(d) <= E.TEST[1])
    last_year = set(days[-52:])
    year = {s.account_id for s in sc if s.day in last_year and s.band == "At-risk"}
    return {"weeks": len(alerts), "from": "2026-06-01", "alerts_mean": round(float(np.mean(alerts)), 1),
            "alerts_min": min(alerts), "alerts_max": max(alerts), "entered_at_risk_mean": round(float(np.mean(entered)),
                1),
            "at_risk_mean": round(float(np.mean(at_risk)), 1), "accounts_flagged_in_test": len(flagged),
            "test_weeks": test_weeks, "accounts_at_risk_last_52_weeks": len(year),
            "last_52_weeks_from": str(i2d(days[-52]))}


def _topic_sentences() -> dict:
    """How many different sentences the topic test is built from (messages reuse phrase-bank sentences)."""
    from .texts import RISK_TOPICS
    from .topic_eval import truth_topics
    tt = truth_topics()
    ids = [k for k, v in tt.items() if v["split"] == "test" and v["phrase_ids"]]
    trap = lambda i: all(p[0] == "d" and p[1:].isdigit() for p in tt[i]["phrase_ids"])  # noqa: E731
    out = {"messages": len(ids), "sentences": len({p for i in ids for p in tt[i]["phrase_ids"]}),
           "trap_sentences": len({p for i in ids if trap(i) for p in tt[i]["phrase_ids"]}), "by_tagger": {}}
    for run in ("tags-haiku-5-5", "tags-sonnet-5-5", "keywords"):
        tags = load_tags(run)
        wrong = {p for i in ids if sorted(tags.get(i, [])) != sorted(tt[i]["topics"]) for p in tt[i]["phrase_ids"]}
        fooled = {p for i in ids if trap(i) and set(tags.get(i, ())) & set(RISK_TOPICS) for p in tt[i]["phrase_ids"]}
        out["by_tagger"][run] = {"sentences_with_a_wrong_message": len(wrong), "trap_sentences_fooled": len(fooled)}
    return out


def _card(a, s: S.Score, tags, platt, scores_by_acc, brief=None, alert: bool = False, was=None,
          was4=None) -> dict:
    """`alert`: the weekly rule sends this account an alert today; `was`, `was4`: its health 1 and 4 weeks ago."""
    pb = choose(s)
    book = catalog()["playbooks"][pb["main"]]
    chance = float(S.platt(platt, s.health))
    info = a.info
    batch = crm.hubspot_batch([s], {a.id: pb}, {a.id: chance})[0]["inputs"][0]
    slack = crm.slack_message(s, info, pb, CSM_NAME[info["csm"]], was, four_weeks_ago=was4) if alert else None
    return {
        "id": a.id, "name": info["name"], "segment": info["segment"], "sector": SECTOR_LABEL[info["sector"]],
        "city": info["city"], "plan": info["plan"], "seats": int(info["seats"]), "arr": int(info["arr_pln"]),
        "modules": [m for m in info["modules"].split(";") if m], "channel": info["channel"],
        "customer_since": info["customer_since"], "csm": CSM_NAME[info["csm"]],
        "as_of": str(i2d(s.day)), "health": s.health, "band": s.band, "chance_90d": round(100 * chance),
        "renewal": s.renewal["renewal_date"] if s.renewal else None, "days_to_renewal": s.days_to_renewal,
        "price_change": int(s.renewal["price_change_pct"]) if s.renewal else 0,
        "reasons": _reasons(s),
        "playbook": None if s.band == "Healthy" else {"id": pb["main"], **book, "urgent": pb["urgent"]},
        "history": _history(scores_by_acc, a.id, s.day), "usage": _usage(a, s.day),
        "timeline": _timeline(a, s.day, tags), "hubspot": batch, "slack": slack, "brief": brief,
    }


def _saved_briefs(run: str) -> dict:
    d = RESULTS_DIR / "runs" / run
    out = {}
    if not d.exists():
        return out
    meta = json.loads((d / "run.json").read_text()) if (d / "run.json").exists() else {"model": "claude-sonnet-5-5"}
    for p in sorted(d.glob("A*.json")):
        saved = json.loads(p.read_text())
        raw = saved["raw"]
        chk = check_brief(raw, saved["facts"])
        out[saved["key"]] = {"brief": raw, "check": chk, "model": meta["model"],
                             "cost_usd": saved["usage"].get("cost_usd")}
    return out


@dataclass
class _Context:
    """What every output file is built from: the final model, today's scores and the saved model runs."""
    out: Path
    model: dict
    tags: dict
    accs: dict
    by_acc: dict[str, list]      # every weekly score of an account, oldest first
    now: dict[str, S.Score]      # active accounts today
    week_ago: dict[str, S.Score]
    four: dict[str, S.Score]     # four weeks ago
    pbs: dict[str, dict]         # playbook choice per account today
    briefs_today: dict
    company: str
    scores: list
    test: dict                   # the held-out test result (results/evals/test-final.json)
    qbr_dir: Path

    @property
    def drop_points(self) -> float:
        return settings()["alerts"]["drop_points"]


def _context(out: Path) -> _Context:
    """Load everything the output files share, once."""
    model = S.load_model("final")
    tags_run = model["tags"]
    sc = all_scores(tags_run)
    by_acc: dict[str, list] = {}
    for s in sc:
        by_acc.setdefault(s.account_id, []).append(s)
    today = d2i(TODAY)
    now = {s.account_id: s for s in sc if s.day == today}
    return _Context(
        out=out, model=model, tags=load_tags(tags_run), accs=load(), by_acc=by_acc, now=now,
        week_ago={s.account_id: s for s in sc if s.day == today - 7},
        four={s.account_id: s for s in sc if s.day == today - 28},
        pbs={a: choose(s) for a, s in now.items()}, briefs_today=_saved_briefs("briefs-today"),
        company=settings()["company"]["name"], scores=sc,
        test=json.loads((RESULTS_DIR / "evals" / "test-final.json").read_text()),
        qbr_dir=RESULTS_DIR / "runs" / "qbr")


def _qbr_files(c: _Context) -> list[Path]:
    return sorted(c.qbr_dir.glob("A*.json")) if c.qbr_dir.exists() else []


def _write_dashboard(c: _Context) -> tuple[list[dict], set[str]]:
    """dashboard.json: every active account today. Returns the rows and the accounts that get an alert."""
    rows = []
    for aid, s in c.now.items():
        info = c.accs[aid].info
        rows.append({"id": aid, "name": info["name"], "segment": info["segment"],
                     "sector": SECTOR_LABEL[info["sector"]],
                     "arr": int(info["arr_pln"]), "health": s.health,
                     "was": c.week_ago[aid].health if aid in c.week_ago else None,
                     "was4": c.four[aid].health if aid in c.four else None, "band": s.band,
                     "reasons": [SIGNAL_LABELS[k] for k in s.top_reasons(3, causes_only=True)],
                     "renewal_days": s.days_to_renewal,
                     "playbook": None if s.band == "Healthy" else catalog()["playbooks"][c.pbs[aid]["main"]]["title"],
                     "urgent": s.band != "Healthy" and c.pbs[aid]["urgent"], "csm": CSM_NAME[info["csm"]],
                     "new": s.band == "At-risk" and (aid not in c.week_ago or c.week_ago[aid].band != "At-risk"),
                     "card": s.band != "Healthy", "brief": f"{aid}_{TODAY}" in c.briefs_today})
    rows.sort(key=lambda r: r["health"])
    alert_ids = set(crm.alerts_due(c.now, c.week_ago, c.four, c.drop_points))
    _j(c.out, "dashboard", {"company": c.company, "today": str(TODAY), "bands": c.model["bands"], "accounts": rows,
                            "alerts_this_week": len(alert_ids)})
    return rows, alert_ids


def _write_cards(c: _Context, alert_ids: set[str]) -> None:
    """accounts/<id>.json: every account not Healthy today, plus the QBR accounts."""
    qbr_ids = [p.stem.split("_")[0] for p in _qbr_files(c)]
    for aid, s in c.now.items():
        if s.band != "Healthy" or aid in qbr_ids:
            b = c.briefs_today.get(f"{aid}_{TODAY}")
            _j(c.out, f"accounts/{aid}",
               _card(c.accs[aid], s, c.tags, c.model["platt"], c.by_acc, b, alert=aid in alert_ids,
                     was=c.week_ago[aid].health if aid in c.week_ago else None,
                     was4=c.four[aid].health if aid in c.four else None))


def _write_digest(c: _Context) -> None:
    """digest.json: the weekly digest, as data and as Markdown."""
    dg = build_digest(c.now, c.week_ago, c.accs, c.pbs, c.tags)
    _j(c.out, "digest", {"data": dg, "markdown": digest_md(dg, c.company)})


def _write_qbr(c: _Context) -> list[dict]:
    """qbr.json: the saved QBR drafts with their checks."""
    qbrs = []
    for p in _qbr_files(c):
        saved = json.loads(p.read_text())
        aid = saved["key"].split("_")[0]
        qbrs.append({"id": aid, "name": c.accs[aid].info["name"], "band": c.now[aid].band if aid in c.now else None,
                     "health": c.now[aid].health if aid in c.now else None, "facts": saved["facts"],
                     "draft": saved["raw"], "check": check_qbr(saved["raw"], saved["facts"]),
                     "model": json.loads((c.qbr_dir / "run.json").read_text())["model"]})
    _j(c.out, "qbr", qbrs)
    return qbrs


def _write_hindsight(c: _Context) -> list[dict]:
    """hindsight.json: every test notice with its weekly health in the 180 days before and the brief at the first
    flag, plus false alarms (accounts flagged in the test period that did not leave)."""
    briefs_ref = _saved_briefs("briefs-reference")
    truth = E.truth_accounts()
    cases = []
    for e in c.test["methods"]["rules"]["event_list"]:
        a = c.accs[e["account_id"]]
        n = d2i(e["notice"])
        hist = [[str(i2d(s.day)), s.health] for s in c.by_acc.get(a.id, []) if n - 182 <= s.day <= n]
        key_day = d2i(e["first_flag"]) if e["detected"] else (c.by_acc[a.id][-1].day if c.by_acc.get(a.id) else n)
        sk = next((s for s in c.by_acc.get(a.id, []) if s.day == key_day), None)
        t = truth[a.id]
        cases.append({"id": a.id, "name": a.info["name"], "segment": a.info["segment"],
                      "sector": SECTOR_LABEL[a.info["sector"]],
                      "arr": int(a.info["arr_pln"]), "notice": e["notice"], "detected": e["detected"],
                      "first_flag": e.get("first_flag"), "lead_days": e.get("lead_days"), "story": t["story"],
                      "onset": t["onset"], "episodes": t["episodes"], "history": hist,
                      "playbook": e.get("playbook_at_flag"), "playbook_right": e.get("playbook_right"),
                      "reasons": _reasons(sk) if sk else [], "as_of": str(i2d(key_day)),
                      "timeline": _timeline(a, n, c.tags, back=200),
                      "brief": briefs_ref.get(f"{a.id}_{i2d(key_day)}")})
    false_alarms = []
    for key, b in briefs_ref.items():
        aid, d = key.split("_")
        if truth[aid]["fate"] == "stay":
            a = c.accs[aid]
            day = d2i(d)
            sk = next((s for s in c.by_acc.get(aid, []) if s.day == day), None)
            if sk is None or sk.band != "At-risk":
                continue
            history = [[str(i2d(s.day)), s.health] for s in c.by_acc.get(aid, []) if day - 182 <= s.day <= day + 120]
            false_alarms.append({"id": aid, "name": a.info["name"], "segment": a.info["segment"],
                                 "sector": SECTOR_LABEL[a.info["sector"]], "arr": int(a.info["arr_pln"]), "as_of": d,
                                 "health": sk.health, "episodes": truth[aid]["episodes"], "reasons": _reasons(sk),
                                 "history": history, "timeline": _timeline(a, day, c.tags), "brief": b})
    titles = {k: v["title"] for k, v in catalog()["playbooks"].items()}
    _j(c.out, "hindsight", {"cases": cases, "false_alarms": false_alarms, "playbooks": titles})
    return cases


def _write_quality(c: _Context) -> None:
    """quality.json: the evaluation page (test result, calibration, topic taggers, briefs, cost, volume)."""
    def ev(name: str):
        path = RESULTS_DIR / "evals" / f"{name}.json"
        return json.loads(path.read_text()) if path.exists() else None

    test = c.test
    quality = {
        "test": {k: v for k, v in test.items() if k != "methods"},
        "methods": {k: {kk: vv for kk, vv in v.items() if kk != "event_list"} for k, v in test["methods"].items()},
        "calib": {n: ev(f"calib-{n}") for n in ("r1", "r2")},
        "topics": {r: ev(f"topics-{r}-test") for r in ("tags-haiku-5-5", "tags-sonnet-5-5", "keywords")},
        "topics_calib": {r: ev(f"topics-{r}-calib-sample") for r in ("calib-tags-r1-sonnet", "calib-tags-r1-haiku",
                                                                       "calib-tags-r2-sonnet", "calib-tags-r2-haiku",
                                                                       "keywords")},
        "topic_cost": {r: run_usage(r) for r in ("tags-haiku-5-5", "tags-sonnet-5-5")},
        "briefs": ev("briefs-reference"), "briefs_today": ev("briefs-today"),
        "briefs_calib": {r: ev(r) for r in ("calib-briefs-r1", "calib-briefs-r2")},
        "qbr": ev("qbr"),
        "model": {"bands": c.model["bands"], "logistic": c.model["logistic"], "platt": c.model["platt"]},
        "weights": S.rules()["weights"], "points_scale": S.rules().get("points_scale", 1),
        "lead_days": sorted(e["lead_days"] for e in test["methods"]["rules"]["event_list"] if e["detected"]),
        "volume": _volume(c.scores, c.drop_points),
        "topic_sentences": _topic_sentences(),
    }
    _j(c.out, "quality", quality)


def _write_meta(c: _Context) -> None:
    """meta.json: `built` is the data's as-of date (not the wall clock), so the same data builds the same file."""
    _j(c.out, "meta", {"company": c.company, "today": str(TODAY), "built": str(TODAY),
                       "accounts_total": len(c.accs), "active_today": len(c.now),
                       "segments": Counter(c.accs[a].info["segment"] for a in c.now)})


def build(out: Path | None = None) -> None:
    """Rebuild the demo's data files into `out` (default: site/data), replacing what is there."""
    out = OUT if out is None else Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    c = _context(out)
    rows, alert_ids = _write_dashboard(c)
    _write_cards(c, alert_ids)
    _write_digest(c)
    qbrs = _write_qbr(c)
    cases = _write_hindsight(c)
    _write_quality(c)
    _write_meta(c)
    print(f"site data: {len(rows)} accounts, {sum(1 for r in rows if r['card'])} cards, {len(cases)} cases, "
          f"{len(qbrs)} QBR drafts -> {out}")
