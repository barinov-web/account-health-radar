"""Topics of client e-mails, CSM call notes and NPS comments.

A topic is what the text is about (price, another tool, data export, notice, payroll errors...), never how
the writer feels: the system labels the subject of a message, not people's emotions (EU AI Act, see
ADR 0004). Two taggers:

- keywords: Polish word stems per topic, written from the calibration messages. The baseline.
- model: an LLM reads masked messages in batches of 25 and returns topics as JSON. Its runs are saved
  in results/runs/<run>/ and replayed without a key.

The result of a tagger is a tags file: results/tags/<run>.json {message_id: [topics]}.
"""

from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import RESULTS_DIR
from .brain import Brain
from .privacy import mask
from .texts import TOPICS
from .world import load

TAGS_DIR = RESULTS_DIR / "tags"
PROMPTS = Path(__file__).parent / "prompts"

KEYWORDS = {
    "price": [r"\bcen[aęyi]\b", r"koszt", r"drog[oi]", r"drożej", r"budżet", r"rabat", r"zniżk", r"podwyżk",
              r"taniej", r"oszczędn"],
    "competitor": [r"konkurenc", r"inn(y|ego|ym) (program|system|dostawc|narzędz)", r"system [ab]\b",
                   r"ofert[aęy] (od|innego)", r"przej(ść|dziemy|ście) na"],
    "export": [r"eksport", r"archiwum", r"kopi[aię] (wszystkich )?danych", r"wszystkie dane",
               r"pobra[ćc] (wszystkie )?dane"],
    "cancellation": [r"wypowiedz", r"rezygn", r"nie przedłuż", r"rozwiąz", r"zakończ\w* umow"],
    "payroll_error": [r"błęd", r"\bźle\b", r"nieprawidłow", r"korekt", r"zaniż", r"zawyż", r"pomyłk", r"przelicz"],
    "zus_rejected": [r"\bzus\b", r"\bpue\b", r"ezus", r"e-zla", r"deklaracj", r"odrzuc"],
    "law_change": [r"płac[aęy] minimaln", r"4806", r"\bstaż", r"pit-11", r"pit-4r", r"przepis", r"ustaw[aęy]"],
    "support_delay": [r"bez odpowiedzi", r"czeka(my|m)", r"\bnikt\b", r"eskal", r"ponownie", r"kolejny raz",
                      r"od tygodnia"],
    "contact_change": [r"odchodzi", r"przejm", r"zastęp", r"now[aey] (osob|pracownik|księgow|kierownik)", r"następc",
                       r"odejści"],
    "downsizing": [r"zwolni", r"redukcj", r"zamyka", r"zamknię", r"likwid", r"mniej (pracownik|osób|etat)",
                   r"restruktur"],
    "outsourcing": [r"biur[oaze] rachunkow", r"biur[oaze] księgow", r"outsourc", r"zewnętrzn"],
    "ownership_change": [r"przejęci", r"przejęł", r"\bgrup[aęy]\b", r"właściciel", r"fuzj", r"inwestor", r"centraln"],
    "expansion": [r"nowych pracownik", r"dodatkow", r"rozszerz", r"więcej licencj", r"now[aąej] spółk", r"zatrudni",
                  r"dokup"],
    "praise": [r"dziękuj", r"dzięki", r"świetn", r"polec", r"zadowol", r"sprawnie", r"docenia"],
    "training": [r"szkoleni", r"instrukc", r"pokaz", r"nauczy", r"webinar", r"wdroż"],
    "billing": [r"faktur", r"płatnoś", r"zapłat", r"termin płatn"],
}
_KW = {t: [re.compile(p, re.I) for p in ps] for t, ps in KEYWORDS.items()}


def keyword_topics(text: str) -> list[str]:
    body = _strip_signature(text)
    return [t for t in TOPICS if any(p.search(body) for p in _KW[t])]


def _strip_signature(text: str) -> str:
    """The greeting and the signature are not part of what the client wrote about."""
    parts = text.split("\n\n")
    if len(parts) >= 3 and parts[0].startswith(("Dzień dobry", "Hello")):
        return "\n\n".join(parts[1:-1])
    return text


def taggable_messages() -> list[dict]:
    out = []
    for a in load().values():
        names = [c["name"] for c in a.contacts]
        for m in a.messages:
            if m["text_pl"]:
                out.append({"id": m["message_id"], "kind": m["kind"], "date": m["date"],
                            "text": mask(_strip_signature(m["text_pl"]), names)})
    return out


def run_keywords() -> dict:
    tags = {}
    for a in load().values():
        for m in a.messages:
            if m["text_pl"]:
                tags[m["message_id"]] = keyword_topics(m["text_pl"])
    save_tags("keywords", tags, {"tagger": "keywords"})
    return tags


SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "string"},
                       "topics": {"type": "array", "items": {"type": "string", "enum": list(TOPICS)}}},
        "required": ["id", "topics"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}


def tag_prompt(version: str) -> str:
    return (PROMPTS / f"topics-{version}.md").read_text(encoding="utf-8")


def run_model(brain: Brain, run: str, messages: list[dict], prompt_version: str, batch: int = 25,
              workers: int = 4) -> dict:
    """Tags messages with a model in batches; saves every raw output for replay."""
    out_dir = RESULTS_DIR / "runs" / run
    out_dir.mkdir(parents=True, exist_ok=True)
    system = tag_prompt(prompt_version)
    batches = [messages[i:i + batch] for i in range(0, len(messages), batch)]

    def one(k_b):
        k, b = k_b
        key = f"B{k:04d}"
        path = out_dir / f"{key}.json"
        if path.exists() and brain.name != "replay":
            return json.loads(path.read_text())["raw"]
        user = json.dumps([{"id": m["id"], "kind": m["kind"], "text": m["text"]} for m in b], ensure_ascii=False)
        for attempt in range(3):
            try:
                raw, usage = brain.complete_json(system, user, SCHEMA, key=key)
                break
            except Exception:  # noqa: BLE001 - retried, then raised
                if attempt == 2:
                    raise
                time.sleep(5 * (attempt + 1))
        if brain.name != "replay":
            path.write_text(json.dumps({"batch": key, "ids": [m["id"] for m in b], "raw": raw,
                                        "usage": usage.__dict__}, ensure_ascii=False, indent=1))
        return raw

    tags = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for raw in ex.map(one, enumerate(batches)):
            for it in raw["items"]:
                tags[it["id"]] = sorted(set(t for t in it["topics"] if t in TOPICS))
    for m in messages:
        tags.setdefault(m["id"], [])
    meta = {"tagger": "model", "brain": brain.name, "model": brain.model, "prompt": prompt_version,
            "messages": len(messages), "batch": batch}
    if brain.name != "replay":
        (out_dir / "run.json").write_text(json.dumps(meta, indent=1))
    return tags


def save_tags(run: str, tags: dict, meta: dict) -> Path:
    TAGS_DIR.mkdir(parents=True, exist_ok=True)
    p = TAGS_DIR / f"{run}.json"
    p.write_text(json.dumps({"meta": meta, "tags": dict(sorted(tags.items()))}, ensure_ascii=False) + "\n")
    return p


def load_tags(run: str) -> dict:
    if run == "keywords" and not (TAGS_DIR / "keywords.json").exists():
        return run_keywords()
    return json.loads((TAGS_DIR / f"{run}.json").read_text())["tags"]


def run_usage(run: str) -> dict:
    """Tokens, cost and time of a saved model run."""
    d = RESULTS_DIR / "runs" / run
    files = [json.loads(p.read_text()) for p in sorted(d.glob("B*.json"))]
    n_msgs = sum(len(f["ids"]) for f in files)
    cost = sum(f["usage"]["cost_usd"] for f in files)
    lat = sorted(f["usage"]["latency_s"] for f in files)
    return {"batches": len(files), "messages": n_msgs, "cost_usd": round(cost, 4),
            "cost_per_1000_messages": round(1000 * cost / max(n_msgs, 1), 3),
            "median_batch_s": round(lat[len(lat) // 2], 1) if lat else 0.0}
