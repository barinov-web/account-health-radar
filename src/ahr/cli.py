"""Command line: `ahr <command>`. Every command that calls a model also works with --brain replay (no key)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from . import RESULTS_DIR, TODAY, WORK_DIR


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ahr", description="Account Health Radar")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="rebuild the synthetic world from the seed")
    g.add_argument("--check", action="store_true", help="only check that the committed data matches the seed")

    t = sub.add_parser("tag", help="label message topics (keywords, or a model in batches)")
    t.add_argument("--tagger", choices=["keywords", "model"], default="model")
    t.add_argument("--brain", default="replay", help="api | cli | replay")
    t.add_argument("--model", default=None)
    t.add_argument("--run", default="tags-replay-check")
    t.add_argument("--replay-from", default="tags-haiku-5-5")
    t.add_argument("--prompt", default="v2")
    t.add_argument("--workers", type=int, default=4)

    te = sub.add_parser("topics-eval", help="topic tagger quality against the answer key")
    te.add_argument("--run", required=True)
    te.add_argument("--split", choices=["calib", "test"], default="test")
    te.add_argument("--sample", action="store_true", help="the fixed 300-message calibration sample only")

    c = sub.add_parser("calibrate", help="set bands and fit the probability mapping on the calibration period")
    c.add_argument("--tags", default=None)
    c.add_argument("--name", default="final")
    c.add_argument("--rules", default=None)

    x = sub.add_parser("test", help="held-out test on the future period with everything frozen")
    x.add_argument("--tags", default=None)
    x.add_argument("--name", default="final")
    x.add_argument("--model", default="final")
    x.add_argument("--rules", default=None)
    x.add_argument("--compare-tags", nargs="*", default=["keywords", "tags-sonnet-5-5", "none"])
    x.add_argument("--min-recall-30d", type=float, default=None,
                   help="quality gate: share of notices flagged 30+ days ahead")
    x.add_argument("--min-lift", type=float, default=None, help="quality gate: lift in the riskiest 10%")
    x.add_argument("--check-against", default=None, help="compare with a committed results/evals/test-<name>.json")

    s = sub.add_parser("score", help="score all accounts on a date; write CRM payloads, alerts and the digest")
    s.add_argument("--date", default=str(TODAY))
    s.add_argument("--send", action="store_true", help="post to HubSpot / Slack / Teams (needs tokens in .env)")

    b = sub.add_parser("brief", help="pre-call brief for one account")
    b.add_argument("account")
    b.add_argument("--date", default=str(TODAY))
    b.add_argument("--brain", default="cli")
    b.add_argument("--model", default=None)
    b.add_argument("--prompt", default="v3", help="brief prompt version (src/ahr/prompts/brief-<v>.md)")

    bs = sub.add_parser("briefs", help="briefs for the reference set or today's At-risk list, with checks")
    bs.add_argument("--set", choices=["calib", "reference", "today"], default="reference")
    bs.add_argument("--brain", default="replay")
    bs.add_argument("--model", default=None)
    bs.add_argument("--run", default=None)
    bs.add_argument("--replay-from", default=None)
    bs.add_argument("--prompt", default="v3")
    bs.add_argument("--workers", type=int, default=3)

    q = sub.add_parser("qbr", help="QBR drafts for the demo accounts, with checks")
    q.add_argument("--brain", default="replay")
    q.add_argument("--model", default=None)
    q.add_argument("--run", default=None)
    q.add_argument("--replay-from", default=None)
    q.add_argument("--prompt", default="v3")

    sub.add_parser("build-site", help="rebuild the static demo data from saved results")
    p = sub.add_parser("purge", help="delete local logs and outbox files past their retention period")
    p.add_argument("--today", default=None)

    a = ap.parse_args(argv)
    return COMMANDS[a.cmd](a)


def cmd_generate(a) -> int:
    from . import WORLD_DIR, generator
    w = generator.generate()
    if a.check:
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            h = generator.write(w, Path(tmp) / "world", Path(tmp) / "truth")
        committed = json.loads((WORLD_DIR / "MANIFEST.json").read_text())["sha256"]
        bad = [k for k in h if committed.get(k) != h[k]]
        print("data matches the seed" if not bad else f"MISMATCH: {bad}")
        return 1 if bad else 0
    h = generator.write(w)
    print(json.dumps({k: len(v) for k, v in w.rows.items()}))
    return 0


def cmd_tag(a) -> int:
    from . import topics
    from .brain import make_brain
    if a.tagger == "keywords":
        tags = topics.run_keywords()
        print(f"keywords: {len(tags)} messages tagged -> results/tags/keywords.json")
        return 0
    brain = make_brain(a.brain, a.model, a.replay_from)
    msgs = topics.taggable_messages()
    tags = topics.run_model(brain, a.run if a.brain != "replay" else a.replay_from, msgs, a.prompt,
                            workers=a.workers)
    topics.save_tags(a.run, tags, {"tagger": "model", "model": brain.model, "prompt": a.prompt,
                                    "messages": len(msgs),
                                    "replayed_from": a.replay_from if a.brain == "replay" else None})
    if a.brain == "replay":
        orig = topics.load_tags(a.replay_from)
        same = sum(1 for k in orig if orig[k] == tags.get(k))
        print(f"replayed {len(tags)} messages; identical to {a.replay_from}: {same}/{len(orig)}")
        return 0 if same == len(orig) else 1
    print(json.dumps(topics.run_usage(a.run)))
    return 0


def cmd_topics_eval(a) -> int:
    from . import topic_eval as TE, topics
    tags = topics.load_tags(a.run)
    if a.sample:
        ids = TE.sample("calib", 180, 120)
    else:
        tt = TE.truth_topics()
        ids = sorted(k for k, v in tt.items() if v["split"] == a.split and v["phrase_ids"])
    r = TE.score_tags(tags, ids)
    name = f"topics-{a.run}-{'calib-sample' if a.sample else a.split}"
    (RESULTS_DIR / "evals").mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "evals" / f"{name}.json").write_text(json.dumps(r, indent=1) + "\n")
    print(json.dumps({k: v for k, v in r.items() if k != "per_topic"}))
    return 0


def _default_tags() -> str:
    from .settings import settings
    return settings()["topics"]["source"]


def cmd_calibrate(a) -> int:
    from . import pipeline
    out = pipeline.calibrate(a.tags or _default_tags(), a.name, a.rules)
    print(json.dumps({k: out[k] for k in ("bands", "at_risk", "ranking", "baseline_ranking")}, indent=1))
    ev = {k: v for k, v in out["events"].items() if k != "by_story"}
    print(json.dumps(ev))
    return 0


def cmd_test(a) -> int:
    from . import pipeline
    tags = a.tags or _default_tags()
    out = pipeline.test(tags, a.name, a.model, a.rules, tuple(t for t in a.compare_tags if t != tags))
    m = out["methods"]
    print(f"{'method':32s} {'precision':>9s} {'recall':>7s} {'lift10':>7s} {'events':>7s} {'30d+':>6s} {'lead':>5s}")
    for k, r in m.items():
        e = r["events"]
        print(f"{k:32s} {r['at_budget']['precision']:9.3f} {r['at_budget']['recall']:7.3f} "
              f"{r['ranking']['lift_top10']:7.2f} {e['detected_share']:7.3f} {e['detected_30d_share']:6.3f} "
              f"{str(e['median_lead_days']):>5s}")
    ok = True
    rules = m["rules"]
    if a.min_recall_30d is not None and rules["events"]["detected_30d_share"] < a.min_recall_30d:
        print(f"FAIL: notices flagged 30+ days ahead {rules['events']['detected_30d_share']} < {a.min_recall_30d}")
        ok = False
    if a.min_lift is not None and rules["ranking"]["lift_top10"] < a.min_lift:
        print(f"FAIL: lift in the riskiest 10% {rules['ranking']['lift_top10']} < {a.min_lift}")
        ok = False
    if a.check_against:
        ref = json.loads((RESULTS_DIR / "evals" / f"test-{a.check_against}.json").read_text())
        diffs = _differences(ref["methods"], json.loads(json.dumps(m)))
        if diffs:
            print(f"FAIL: results differ from the committed test-{a.check_against}.json")
            for d in diffs[:20]:
                print("  " + d)
            ok = False
        else:
            print(f"matches the committed test-{a.check_against}.json (floats to 1e-9)")
    return 0 if ok else 1


def _differences(ref, new, path: str = "", rel: float = 1e-9) -> list[str]:
    """Paths where two results differ. Floats may differ in the last bits between Linux and macOS
    (different maths libraries), so they are compared to a relative 1e-9; everything else exactly."""
    if isinstance(ref, dict) and isinstance(new, dict):
        out = [f"{path}/{k}: missing" for k in ref.keys() ^ new.keys()]
        for k in ref.keys() & new.keys():
            out += _differences(ref[k], new[k], f"{path}/{k}", rel)
        return out
    if isinstance(ref, list) and isinstance(new, list):
        if len(ref) != len(new):
            return [f"{path}: length {len(ref)} != {len(new)}"]
        return [d for i, (x, y) in enumerate(zip(ref, new, strict=True))
                for d in _differences(x, y, f"{path}[{i}]", rel)]
    if isinstance(ref, float) or isinstance(new, float):
        if isinstance(ref, (int, float)) and isinstance(new, (int, float)) and \
                abs(ref - new) <= rel * max(1.0, abs(ref), abs(new)):
            return []
    elif ref == new:
        return []
    return [f"{path}: {ref!r} != {new!r}"]


def cmd_score(a) -> int:
    from . import report
    out = report.weekly(date.fromisoformat(a.date), send=a.send)
    print(json.dumps(out, indent=1))
    return 0


def cmd_brief(a) -> int:
    from . import report
    from .brain import make_brain
    res = report.one_brief(a.account, date.fromisoformat(a.date), make_brain(a.brain, a.model), a.prompt)
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


def cmd_briefs(a) -> int:
    from . import report
    from .brain import make_brain
    run = a.run or (a.replay_from if a.brain == "replay" else f"briefs-{a.set}")
    brain = make_brain(a.brain, a.model, a.replay_from or run)
    out = report.many_briefs(a.set, brain, run, a.prompt, a.workers)
    print(json.dumps(out["summary"], indent=1))
    if a.brain == "replay":
        ref = json.loads((RESULTS_DIR / "evals" / f"{run}.json").read_text())["summary"]
        keys = ("briefs", "numbers", "numbers_found_in_data", "quotes", "quotes_found_word_for_word",
                "briefs_passed_all_checks")
        same = all(ref[k] == out["summary"][k] for k in keys) and not out["summary"]["facts_changed_since_the_run"]
        print("identical to the committed results" if same else f"FAIL: differs from results/evals/{run}.json")
        return 0 if same else 1
    return 0


def cmd_qbr(a) -> int:
    from . import report
    from .brain import make_brain
    run = a.run or (a.replay_from if a.brain == "replay" else "qbr")
    brain = make_brain(a.brain, a.model, a.replay_from or run)
    out = report.qbrs(brain, run, a.prompt)
    print(json.dumps(out["summary"], indent=1))
    if a.brain == "replay":
        ref = json.loads((RESULTS_DIR / "evals" / f"{run}.json").read_text())["summary"]
        keys = ("drafts", "numbers", "numbers_found_in_data", "drafts_passed_all_checks")
        same = all(ref[k] == out["summary"][k] for k in keys) and not out["summary"]["facts_changed_since_the_run"]
        print("identical to the committed results" if same else f"FAIL: differs from results/evals/{run}.json")
        return 0 if same else 1
    return 0


def cmd_build_site(a) -> int:
    from . import site_build
    site_build.build()
    return 0


def cmd_purge(a) -> int:
    from . import report
    n = report.purge(date.fromisoformat(a.today) if a.today else date.today())
    print(f"deleted {n} files from {WORK_DIR}")
    return 0


COMMANDS = {"generate": cmd_generate, "tag": cmd_tag, "topics-eval": cmd_topics_eval, "calibrate": cmd_calibrate,
            "test": cmd_test, "score": cmd_score, "brief": cmd_brief, "briefs": cmd_briefs, "qbr": cmd_qbr,
            "build-site": cmd_build_site, "purge": cmd_purge}

if __name__ == "__main__":
    sys.exit(main())
