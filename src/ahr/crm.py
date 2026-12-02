"""Outputs for the tools a CS team already uses: HubSpot company properties and Slack / Teams alerts.

Default is a dry run: payloads are written to work/ and nothing is sent. `--send` posts them, with
HUBSPOT_TOKEN (a private app token with crm.objects.companies.write and crm.schemas.companies.write) and
SLACK_WEBHOOK_URL / TEAMS_WEBHOOK_URL from the environment. Nothing ever goes to the client: the alerts
go to the CSM, and the brief and playbook are for the CSM to act on.

The radar writes only its own properties (prefix `radar_`), so it never overwrites a field a person or
HubSpot's own health score keeps.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from . import WORK_DIR
from .playbooks import catalog
from .score import Score, explain
from .world import i2d

PROPERTY_GROUP = "customer_health"
PROPERTIES = [
    {"name": "radar_health_score", "label": "Health score (radar)", "type": "number", "fieldType": "number",
     "groupName": PROPERTY_GROUP,
     "description": "0-100, 100 = no risk signals. Weekly, from product, helpdesk, billing and CRM data."},
    {"name": "radar_health_status", "label": "Health status (radar)", "type": "enumeration", "fieldType": "select",
     "groupName": PROPERTY_GROUP, "options": [
         {"label": "At-risk", "value": "at_risk", "displayOrder": 0},
         {"label": "Neutral", "value": "neutral", "displayOrder": 1},
         {"label": "Healthy", "value": "healthy", "displayOrder": 2}]},
    {"name": "radar_churn_chance_90d", "label": "Chance of notice in 90 days, % (radar)", "type": "number",
     "fieldType": "number", "groupName": PROPERTY_GROUP},
    {"name": "radar_top_reasons", "label": "Health reasons (radar)", "type": "string", "fieldType": "textarea",
     "groupName": PROPERTY_GROUP},
    {"name": "radar_playbook", "label": "Recommended playbook (radar)", "type": "string", "fieldType": "text",
     "groupName": PROPERTY_GROUP},
    {"name": "radar_scored_on", "label": "Health scored on (radar)", "type": "date", "fieldType": "date",
     "groupName": PROPERTY_GROUP},
]
STATUS_VALUE = {"At-risk": "at_risk", "Neutral": "neutral", "Healthy": "healthy"}


def hubspot_company_id(account_id: str) -> str:
    """The demo has no HubSpot portal; a real setup reads the id from the CRM sync."""
    return str(18_000_000_000 + int(account_id[1:]))


def hubspot_batch(scores: list[Score], playbooks: dict, chances: dict) -> list[dict]:
    """Bodies for POST /crm/v3/objects/companies/batch/update (at most 100 inputs each)."""
    inputs = []
    for s in scores:
        reasons = "; ".join(f"{e['label']}: {e['text'].rstrip('.')}"
                            for e in explain(s, 3, causes_only=True) if e["points"] > 0)
        healthy = s.band == "Healthy"
        props = {
            "radar_health_score": round(s.health),
            "radar_health_status": STATUS_VALUE[s.band],
            "radar_churn_chance_90d": round(100 * chances.get(s.account_id, 0.0)),
            "radar_top_reasons": "" if healthy else reasons[:1000],
            # no playbook for Healthy accounts: an empty value clears an old suggestion in HubSpot
            "radar_playbook": "" if healthy else catalog()["playbooks"][playbooks[s.account_id]["main"]]["title"],
            "radar_scored_on": str(i2d(s.day)),
        }
        inputs.append({"id": hubspot_company_id(s.account_id), "properties": props})
    return [{"inputs": inputs[i:i + 100]} for i in range(0, len(inputs), 100)]


def slack_message(s: Score, account: dict, playbook: dict, csm_name: str, previous: float | None,
                  demo_url: str | None = None, four_weeks_ago: float | None = None) -> dict:
    """`previous`: health a week ago; `four_weeks_ago`: health four weeks ago (the drop rule looks at it)."""
    reasons = [e for e in explain(s, 3, causes_only=True) if e["points"] > 0]
    title = catalog()["playbooks"][playbook["main"]]["title"]
    past = [f"{label} {v:.0f}" for label, v in (("a week ago", previous), ("4 weeks ago", four_weeks_ago))
            if v is not None]
    change = f" ({', '.join(past)})" if past else ""
    lines = "\n".join(f"• *{e['label']}* (−{e['points']:.0f}): {e['text']}" for e in reasons)
    renewal = f"Renewal in {s.days_to_renewal} days" if s.days_to_renewal is not None else "No renewal date"
    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"{s.band}: {account['name']}"}},
        {"type": "section", "fields": [
            {"type": "mrkdwn", "text": f"*Health*\n{s.health:.0f}{change}"},
            {"type": "mrkdwn", "text": f"*Renewal*\n{renewal}"},
            {"type": "mrkdwn", "text": f"*ARR*\n{int(account['arr_pln']):,} PLN".replace(",", " ")},
            {"type": "mrkdwn", "text": f"*Owner*\n{csm_name}"}]},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*Why*\n{lines}"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*Suggested playbook:* {title}"
                                     + (" + decision-maker call" if playbook["urgent"] else "")}},
        {"type": "context", "elements": [{"type": "mrkdwn", "text":
            "Suggestion for the account owner. Nothing has been sent to the client."}]},
    ]
    if demo_url:
        blocks.insert(4, {"type": "section", "text": {"type": "mrkdwn", "text": f"<{demo_url}|Open the brief>"}})
    was = "".join(f", {p}" for p in past)
    return {"text": f"{s.band}: {account['name']} (health {s.health:.0f}{was})", "blocks": blocks}


def teams_message(slack: dict) -> dict:
    """The same alert as an Adaptive Card for a Teams Workflows webhook."""
    body = [{"type": "TextBlock", "text": slack["text"], "weight": "Bolder", "size": "Medium", "wrap": True}]
    for b in slack["blocks"][1:]:
        if b["type"] == "section" and "fields" in b:
            body.append({"type": "FactSet", "facts": [
                {"title": f["text"].split("\n")[0].strip("*"), "value": f["text"].split("\n", 1)[1]}
                for f in b["fields"]]})
        elif b["type"] == "section":
            body.append({"type": "TextBlock", "text": b["text"]["text"].replace("*", "**"), "wrap": True})
        elif b["type"] == "context":
            body.append({"type": "TextBlock", "text": b["elements"][0]["text"], "isSubtle": True, "wrap": True})
    return {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive",
                                                 "content": {"type": "AdaptiveCard", "version": "1.4", "body": body}}]}


def alerts_due(now: dict[str, Score], before: dict[str, Score], four_weeks_ago: dict[str, Score],
               drop_points: float) -> list[str]:
    """Accounts that entered At-risk this week, or lost `drop_points` or more in four weeks and are not Healthy."""
    out = []
    for aid, s in now.items():
        entered = s.band == "At-risk" and (aid not in before or before[aid].band != "At-risk")
        dropped = (aid in four_weeks_ago and four_weeks_ago[aid].health - s.health >= drop_points
                   and s.band != "Healthy")
        if entered or dropped:
            out.append(aid)
    return out


def write_outputs(day_str: str, batches: list[dict], slack: dict[str, dict]) -> Path:
    out = WORK_DIR / "outbox" / day_str
    (out / "slack").mkdir(parents=True, exist_ok=True)
    (out / "teams").mkdir(parents=True, exist_ok=True)
    (out / "hubspot_properties.json").write_text(json.dumps(PROPERTIES, indent=1, ensure_ascii=False))
    for i, b in enumerate(batches):
        (out / f"hubspot_batch_{i:02d}.json").write_text(json.dumps(b, indent=1, ensure_ascii=False))
    for aid, msg in slack.items():
        (out / "slack" / f"{aid}.json").write_text(json.dumps(msg, indent=1, ensure_ascii=False))
        (out / "teams" / f"{aid}.json").write_text(json.dumps(teams_message(msg), indent=1, ensure_ascii=False))
    return out


def send(batches: list[dict], slack: dict[str, dict]) -> dict:  # pragma: no cover - needs real accounts
    sent = {"hubspot": 0, "slack": 0, "teams": 0}
    token = os.environ.get("HUBSPOT_TOKEN")
    if token:
        auth = {"Authorization": f"Bearer {token}"}
        # on a new portal the group and the radar_* properties must exist first; 409 = already there
        _post("https://api.hubapi.com/crm/v3/properties/companies/groups",
              {"name": PROPERTY_GROUP, "label": "Customer health (radar)"}, auth, ok_conflict=True)
        for prop in PROPERTIES:
            _post("https://api.hubapi.com/crm/v3/properties/companies", prop, auth, ok_conflict=True)
        for b in batches:
            _post("https://api.hubapi.com/crm/v3/objects/companies/batch/update", b,
                  {"Authorization": f"Bearer {token}"})
            sent["hubspot"] += len(b["inputs"])
    for env, kind, conv in (("SLACK_WEBHOOK_URL", "slack", lambda m: m), ("TEAMS_WEBHOOK_URL", "teams", teams_message)):
        url = os.environ.get(env)
        if url:
            for msg in slack.values():
                _post(url, conv(msg), {})
                sent[kind] += 1
    return sent


def _post(url: str, body: dict, headers: dict, ok_conflict: bool = False) -> None:  # pragma: no cover
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
    except urllib.error.HTTPError as e:
        if not (ok_conflict and e.code == 409):
            raise
