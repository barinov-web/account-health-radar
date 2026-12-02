"""Load the observable data (data/world/) into per-account structures for fast "as of date" queries.

Nothing here reads data/truth/. Day numbers are days since START (2 Dec 2024).
"""

from __future__ import annotations

import csv
import gzip
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import END, START, WORLD_DIR

N_DAYS = (END - START).days + 1


def d2i(d: date | str) -> int:
    if isinstance(d, str):
        d = date.fromisoformat(d)
    return (d - START).days


def i2d(i: int) -> date:
    return START + timedelta(days=int(i))


def read_csv(name: str, base: Path = WORLD_DIR) -> list[dict]:
    with gzip.open(base / f"{name}.csv.gz", "rt", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def read_jsonl(name: str, base: Path = WORLD_DIR) -> list[dict]:
    with gzip.open(base / f"{name}.jsonl.gz", "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


@dataclass
class AccountData:
    info: dict
    contacts: list = field(default_factory=list)
    weeks: dict = field(default_factory=dict)          # week index -> usage row (ints)
    payroll: list = field(default_factory=list)
    tickets: list = field(default_factory=list)
    messages: list = field(default_factory=list)
    invoices: list = field(default_factory=list)
    meetings: list = field(default_factory=list)
    renewals: list = field(default_factory=list)
    onboarding: list = field(default_factory=list)
    # derived numpy arrays (built in finalize)
    t_open: np.ndarray | None = None
    t_close: np.ndarray | None = None
    t_window: np.ndarray | None = None
    t_esc: np.ndarray | None = None
    t_cat: np.ndarray | None = None
    followups: np.ndarray | None = None
    first_day: int = 0
    notice_day: int | None = None

    @property
    def id(self) -> str:
        return self.info["account_id"]

    def finalize(self) -> None:
        self.tickets.sort(key=lambda t: t["opened"])
        self.t_open = np.array([d2i(t["opened"]) for t in self.tickets], dtype=int)
        self.t_close = np.array([d2i(t["closed"]) if t["closed"] else 10**6 for t in self.tickets], dtype=int)
        self.t_esc = np.array([d2i(t["escalated_on"]) if t.get("escalated_on") else 10**6 for t in self.tickets],
                              dtype=int)
        win = []
        for t in self.tickets:
            d = date.fromisoformat(t["opened"])
            win.append(d.day >= 25 or d.day <= 5)
        self.t_window = np.array(win, dtype=bool)
        self.t_cat = np.array([t["category"] for t in self.tickets])
        self.followups = np.array(sorted(d2i(f["date"]) for t in self.tickets for f in t["followups"]), dtype=int)
        self.messages.sort(key=lambda m: m["date"])
        self.payroll.sort(key=lambda r: r["run_date"])
        self.invoices.sort(key=lambda r: r["due"])
        self.meetings.sort(key=lambda r: r["date"])
        self.renewals.sort(key=lambda r: r["renewal_date"])
        weeks = sorted(self.weeks)
        self.first_day = weeks[0] * 7 if weeks else 0
        notices = [r["notice_date"] for r in self.renewals if r["notice_date"]]
        self.notice_day = d2i(notices[0]) if notices else None

    def is_scorable(self, day: int) -> bool:
        """A customer for at least 4 weeks, still active, and has not given notice before `day`."""
        if day - self.first_day < 28:
            return False
        if self.notice_day is not None and self.notice_day < day:
            return False
        last_week = max(self.weeks) if self.weeks else -1
        return (day // 7) - 1 <= last_week


@lru_cache(maxsize=2)
def load(base: str = str(WORLD_DIR)) -> dict[str, AccountData]:
    base_p = Path(base)
    accs = {r["account_id"]: AccountData(r) for r in read_csv("accounts", base_p)}
    for r in read_csv("contacts", base_p):
        accs[r["account_id"]].contacts.append(r)
    for r in read_csv("usage_weekly", base_p):
        w = d2i(r["week_start"]) // 7
        accs[r["account_id"]].weeks[w] = {
            "active_users": int(r["active_users"]), "logins": int(r["logins"]), "employees": int(r["employees"]),
            "modules_used": [m for m in r["modules_used"].split(";") if m]}
    for r in read_csv("payroll_runs", base_p):
        accs[r["account_id"]].payroll.append(r)
    for r in read_jsonl("tickets", base_p):
        accs[r["account_id"]].tickets.append(r)
    for r in read_jsonl("messages", base_p):
        accs[r["account_id"]].messages.append(r)
    for r in read_csv("invoices", base_p):
        accs[r["account_id"]].invoices.append(r)
    for r in read_csv("meetings", base_p):
        accs[r["account_id"]].meetings.append(r)
    for r in read_csv("renewals", base_p):
        accs[r["account_id"]].renewals.append(r)
    for r in read_csv("onboarding", base_p):
        accs[r["account_id"]].onboarding.append(r)
    for a in accs.values():
        a.finalize()
    return accs


@lru_cache(maxsize=1)
def _sector_changes() -> dict:
    """For each sector and week: the median 13-week change in employees across that sector's accounts.
    Uses only weeks that ended before the scoring week, like the signals themselves."""
    by = defaultdict(lambda: defaultdict(list))
    for a in load().values():
        for w in a.weeks:
            if w - 13 in a.weeks and a.weeks[w - 13]["employees"] > 0:
                by[a.info["sector"]][w + 1].append(a.weeks[w]["employees"] / a.weeks[w - 13]["employees"] - 1)
    return {sec: {w: float(np.median(v)) for w, v in ws.items() if len(v) >= 5} for sec, ws in by.items()}


def sector_change(sector: str, w_now: int) -> float:
    """Median 13-week employee change of the sector, as seen in the week before `w_now`."""
    return _sector_changes().get(sector, {}).get(w_now, 0.0)


def scoring_dates(first: date, last: date) -> list[date]:
    """Mondays from `first` to `last` (inclusive)."""
    d = first + timedelta(days=(7 - first.weekday()) % 7)
    out = []
    while d <= last:
        out.append(d)
        d += timedelta(days=7)
    return out

