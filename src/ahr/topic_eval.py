"""Topic tagger quality against the generator's answer key (per topic precision / recall / F1)."""

from __future__ import annotations

import gzip
import json

import numpy as np

from . import TRUTH_DIR
from .texts import RISK_TOPICS, TOPICS


def truth_topics() -> dict:
    with gzip.open(TRUTH_DIR / "message_topics.jsonl.gz", "rt", encoding="utf-8") as fh:
        return {r["message_id"]: r for r in map(json.loads, fh)}


def sample(split: str, n_risk: int, n_other: int, seed: int = 7) -> list[str]:
    """A fixed sample of message ids from one split: messages with a risk topic and the rest (traps included)."""
    tt = {k: v for k, v in truth_topics().items() if v["split"] == split and v["phrase_ids"]}
    rng = np.random.default_rng(seed)
    risk = sorted(k for k, v in tt.items() if set(v["topics"]) & set(RISK_TOPICS))
    other = sorted(k for k, v in tt.items() if k not in set(risk))
    return sorted(list(rng.choice(risk, min(n_risk, len(risk)), replace=False))
                  + list(rng.choice(other, min(n_other, len(other)), replace=False)))


def score_tags(tags: dict, ids: list[str]) -> dict:
    tt = truth_topics()
    per = {}
    tp_all = fp_all = fn_all = 0
    for t in TOPICS:
        tp = sum(1 for i in ids if t in tags.get(i, ()) and t in tt[i]["topics"])
        fp = sum(1 for i in ids if t in tags.get(i, ()) and t not in tt[i]["topics"])
        fn = sum(1 for i in ids if t not in tags.get(i, ()) and t in tt[i]["topics"])
        p = tp / (tp + fp) if tp + fp else None
        r = tp / (tp + fn) if tp + fn else None
        f = 2 * p * r / (p + r) if p and r else (0.0 if (tp + fn) else None)
        per[t] = {"tp": tp, "fp": fp, "fn": fn, "precision": _r(p), "recall": _r(r), "f1": _r(f)}
        tp_all += tp
        fp_all += fp
        fn_all += fn
    risk_f1 = [per[t]["f1"] for t in RISK_TOPICS if per[t]["f1"] is not None]
    exact = sum(1 for i in ids if sorted(tags.get(i, [])) == sorted(tt[i]["topics"]))
    # traps: messages with only distractor sentences
    traps = [i for i in ids
             if tt[i]["phrase_ids"] and all(p[0] == "d" and p[1:].isdigit() for p in tt[i]["phrase_ids"])]
    trap_fp = sum(1 for i in traps if set(tags.get(i, ())) & set(RISK_TOPICS))
    p_all = tp_all / max(tp_all + fp_all, 1)
    r_all = tp_all / max(tp_all + fn_all, 1)
    return {"messages": len(ids), "micro_precision": _r(p_all), "micro_recall": _r(r_all),
            "micro_f1": _r(2 * p_all * r_all / max(p_all + r_all, 1e-9)),
            "macro_f1_risk_topics": _r(float(np.mean(risk_f1))) if risk_f1 else None,
            "exact_match": _r(exact / max(len(ids), 1)),
            "trap_messages": len(traps), "traps_tagged_with_a_risk_topic": trap_fp, "per_topic": per}


def _r(x):
    return None if x is None else round(float(x), 3)
