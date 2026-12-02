"""Phrase bank access and Polish text helpers used by the generator.

Every customer sentence comes from data/generator/phrasebank.pl.json with known topics. Messages dated
before the calibration/test cut use the "calib" sentences, later messages the "test" sentences, so the
topic tagger is tested on wordings it never saw while it was tuned.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache

from . import DATA_DIR

PHRASEBANK = DATA_DIR / "generator" / "phrasebank.pl.json"

MONTHS_NOM = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień",
              "październik", "listopad", "grudzień"]
MONTHS_GEN = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września",
              "października", "listopada", "grudnia"]
MONTHS_LOC = ["styczniu", "lutym", "marcu", "kwietniu", "maju", "czerwcu", "lipcu", "sierpniu", "wrześniu",
              "październiku", "listopadzie", "grudniu"]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]
MODULES_PL = {"ppk": "PPK", "leave": "urlopy", "e_files": "e-akta", "pit": "PIT-11", "portal": "portal pracownika"}
MODULES_EN = {"ppk": "PPK", "leave": "leave", "e_files": "e-files", "pit": "PIT-11", "portal": "employee portal"}

# after these words a Polish month name takes the genitive ("od początku listopada", "z listopada")
_GENITIVE_BEFORE = ("początku", "końca", "połowy", "z", "od", "do", "zamknięciem", "zamknięciu", "wybraniu")

TOPICS = ("price", "competitor", "export", "cancellation", "payroll_error", "zus_rejected", "law_change",
          "support_delay", "contact_change", "downsizing", "outsourcing", "ownership_change", "expansion",
          "praise", "training", "billing")
RISK_TOPICS = ("price", "competitor", "export", "cancellation", "payroll_error", "zus_rejected",
               "support_delay", "contact_change", "downsizing", "outsourcing", "ownership_change")
PROTECTIVE_TOPICS = ("expansion", "praise")


@lru_cache(maxsize=1)
def phrasebank() -> dict:
    return json.loads(PHRASEBANK.read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def sentences(kind: str, topic: str | None, split: str) -> tuple[dict, ...]:
    """Sentences of one kind ('email' | 'note' | 'distractor') with the topic as their first topic."""
    out = []
    for s in phrasebank()[kind]:
        if s["split"] != split:
            continue
        if topic is None or (s["topics"] and s["topics"][0] == topic):
            out.append(s)
    return tuple(out)


@lru_cache(maxsize=None)
def tickets(category: str, split: str) -> tuple[dict, ...]:
    return tuple(t for t in phrasebank()["ticket"] if t["category"] == category and t["split"] == split)


def fill(text: str, slots: dict, lang: str) -> str:
    """Fill {slots}; Polish month names get the case the preceding word needs."""

    def month_pl(m: re.Match) -> str:
        idx = slots["month_idx"]
        if m.group(1) == "loc":
            return MONTHS_LOC[idx]
        before = text[: m.start()].rstrip().split(" ")[-1].lower() if text[: m.start()].strip() else ""
        return MONTHS_GEN[idx] if before in _GENITIVE_BEFORE else MONTHS_NOM[idx]

    if lang == "pl":
        text = re.sub(r"\{month_(loc|nom)\}", month_pl, text)
        module = MODULES_PL[slots["module"]]
    else:
        text = re.sub(r"\{month_(?:loc|nom)\}", MONTHS_EN[slots["month_idx"]], text)
        module = MODULES_EN[slots["module"]]
    values = {
        "n_emp": str(slots["n_emp"]), "n_less": str(slots["n_less"]), "day": str(slots["day"]),
        # pay is due by the 10th of the next month (Labour Code art. 85); ZUS by the 15th (legal persons) or 20th
        "pay_day": str(1 + (slots["day"] - 1) % 10), "zus_day": str(slots.get("zus_day", 15)),
        "ticket": slots["ticket"], "pct": str(slots["pct"]), "module": module, "amount": _amount(slots["amount"], lang),
    }
    text = re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), text)
    if lang == "pl":   # "w wrześniu" -> "we wrześniu"
        text = re.sub(r"\b([Ww]) (w[^aeiouyąęó\s])", r"\1e \2", text)
    return text


def _amount(value: int, lang: str) -> str:
    s = f"{value:,}"
    return s.replace(",", " ") if lang == "pl" else s
