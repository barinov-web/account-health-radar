"""Synthetic world of a Polish payroll SaaS: ~1,200 client companies over 104 weeks, with a hidden truth.

Every account is decided first (the "truth"): at each yearly renewal it either renews or gives notice,
and a leaver has one of eight churn stories with a start date. Then the observable data is drawn from
that truth with noise: weekly product usage, payroll runs and ZUS filings, support tickets, e-mails,
CSM call notes, NPS answers, invoices, meetings, contact changes. Some customers who stay have episodes
that look like risk (a payroll error month, a new contact, a price question, seasonal staff), so the
score has false alarms to deal with; some leavers show nothing.

The observable tables go to data/world/, the answer key to data/truth/. Only the evals read the truth.
The same seed always gives the same world (tests check the file hashes).
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from . import END, START, TRUTH_DIR, WORLD_DIR, texts

SEED = 20261201
N_DAYS = (END - START).days + 1          # 728
N_WEEKS = N_DAYS // 7                    # 104
CUT = date(2026, 4, 6)                   # calibration / test cut (texts after it use unseen wordings)
N_INITIAL = 1200
NEW_PER_MONTH = 10
PRICE_LIST_CHANGE = date(2026, 1, 1)     # renewals from this date get the new price list
PRICE_LIST_UPLIFT = 9                    # percent

STORIES = ("payroll_errors", "contact_change", "downsizing", "price", "low_adoption", "support",
           "outsourcing", "silent")
STORY_SHARE = {"payroll_errors": 0.15, "contact_change": 0.15, "downsizing": 0.12, "price": 0.15,
               "low_adoption": 0.0, "support": 0.12, "outsourcing": 0.08, "silent": 0.13}
# low_adoption is used for first renewals of new accounts (see _story)

SECTORS = [  # id, Polish name, share, seasonal amplitude of headcount (peak in July)
    ("manufacturing", "Produkcja", 0.20, 0.0),
    ("retail", "Handel", 0.14, 0.06),
    ("logistics", "Transport i logistyka", 0.12, 0.05),
    ("construction", "Budownictwo", 0.10, 0.12),
    ("hospitality", "Hotele i gastronomia", 0.08, 0.28),
    ("agriculture", "Rolnictwo i przetwórstwo", 0.05, 0.32),
    ("healthcare", "Opieka zdrowotna", 0.08, 0.0),
    ("it_services", "IT i usługi dla firm", 0.10, 0.0),
    ("education", "Edukacja niepubliczna", 0.05, -0.08),
    ("professional", "Biura i usługi profesjonalne", 0.08, 0.0),
]
SECTOR_WORD = {"manufacturing": ["Produkcja", "Zakłady", "Fabryka"], "retail": ["Handel", "Sklepy", "Market"],
               "logistics": ["Logistyka", "Transport", "Spedycja"],
               "construction": ["Budownictwo", "Bud", "Inwestycje"],
               "hospitality": ["Hotele", "Gastro", "Resort"], "agriculture": ["Agro", "Sady", "Przetwórnia"],
               "healthcare": ["Med", "Clinic", "Opieka"], "it_services": ["Soft", "Systems", "IT"],
               "education": ["Edukacja", "Akademia", "Szkoły"], "professional": ["Consulting", "Biuro", "Partners"]}
CITIES = ["Warszawa", "Kraków", "Wrocław", "Poznań", "Gdańsk", "Łódź", "Katowice", "Lublin", "Białystok",
          "Rzeszów", "Szczecin", "Bydgoszcz", "Toruń", "Kielce", "Opole", "Olsztyn", "Zielona Góra", "Gliwice",
          "Częstochowa", "Radom", "Płock", "Tarnów", "Legnica", "Elbląg", "Nowy Sącz", "Koszalin"]
SYL1 = ["Vel", "Kor", "Mir", "Tal", "Bren", "Dor", "Sol", "Kal", "Ner", "Wil", "Rav", "Jas", "Lum", "Tor", "Zel",
        "Fen", "Gal", "Hel", "Ost", "Pra", "Mar", "Lin", "Sar", "Bor", "Kel", "Dav", "Ril", "Tam", "Vor", "Wen"]
SYL2 = ["a", "e", "i", "o", "u", "ar", "en", "or", "il", "an"]
SYL3 = ["nex", "lia", "mar", "tis", "dor", "vik", "ran", "lis", "pol", "ten", "ris", "nia", "bor", "sta", "vel",
        "dex", "mon", "rin"]

FIRST_F = ["Anna", "Katarzyna", "Małgorzata", "Agnieszka", "Barbara", "Ewa", "Magdalena", "Joanna", "Monika",
           "Aleksandra", "Natalia", "Karolina", "Justyna", "Dorota", "Beata", "Iwona", "Marta", "Paulina", "Sylwia",
           "Renata", "Izabela", "Edyta", "Patrycja", "Weronika"]
FIRST_M = ["Piotr", "Krzysztof", "Tomasz", "Paweł", "Michał", "Marcin", "Jakub", "Adam", "Łukasz", "Grzegorz",
           "Mateusz", "Rafał", "Dariusz", "Marek", "Bartosz", "Wojciech"]
SURN_SKI = ["Lewandowsk", "Zielińsk", "Szymańsk", "Woźniak", "Kozłowsk", "Jankowsk", "Mazurkiewicz",
            "Kwiatkowsk", "Kaczmarczyk", "Piotrowsk", "Grabowsk", "Pawłowsk", "Michalsk", "Królikowsk",
            "Wieczorkowsk", "Jabłońsk", "Majewsk", "Olszewsk", "Stępniewsk", "Malinowsk"]
SURN_PLAIN = ["Nowak", "Wójcik", "Kowalczyk", "Kamińsk", "Mazur", "Krawczyk", "Kaczmarek", "Zając", "Król",
              "Wieczorek", "Wróbel", "Dudek", "Adamczyk", "Pawlak", "Sikora", "Baran", "Szewczyk", "Ostrowsk"]
CSMS = [("CSM-1", "Ola W."), ("CSM-2", "Marek T."), ("CSM-3", "Ewelina K."), ("CSM-4", "Bartek S."),
        ("CSM-5", "Kinga P."), ("CSM-6", "Daniel R."), ("CSM-7", "Zuzanna M."), ("CSM-8", "Igor L.")]
MODULES = ("ppk", "leave", "e_files", "portal")
TICKET_CATS = {"how_to": 0.24, "payroll_calc": 0.07, "zus": 0.07, "import": 0.10, "pit": 0.06, "access": 0.10,
               "leave": 0.10, "ppk": 0.07, "integration": 0.08, "bug": 0.11}
ONBOARDING_STEPS = ["company_data", "employee_import", "pay_components", "first_payroll", "zus_connection",
                    "ppk_setup", "leave_setup", "portal_invites"]
NPS_WAVES = [date(2025, 3, 10), date(2025, 9, 8), date(2026, 3, 9), date(2026, 9, 7)]
ROLE_PL = {"hr_lead": "Kierownik ds. kadr i płac", "finance": "Główna księgowa", "owner": "Właściciel",
           "office": "Office manager"}
ROLE_EN = {"hr_lead": "HR and payroll lead", "finance": "Chief accountant", "owner": "Owner",
           "office": "Office manager"}


def d2i(d: date) -> int:
    return (d - START).days


def i2d(i: int) -> date:
    return START + timedelta(days=int(i))


def _fold(s: str) -> str:
    s = s.replace("ł", "l").replace("Ł", "L")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def fake_pesel(rng) -> str:
    """An 11-digit number shaped like a PESEL whose check digit is deliberately wrong."""
    yy, mm, dd = rng.integers(60, 99), rng.integers(1, 13), rng.integers(1, 29)
    body = f"{yy:02d}{mm:02d}{dd:02d}{rng.integers(0, 10000):04d}"
    w = [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]
    check = (10 - sum(int(c) * k for c, k in zip(body, w, strict=False)) % 10) % 10
    return body + str((check + 1 + rng.integers(0, 8)) % 10)


def pesel_valid(s: str) -> bool:
    if len(s) != 11 or not s.isdigit():
        return False
    w = [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]
    return (10 - sum(int(c) * k for c, k in zip(s[:10], w, strict=False)) % 10) % 10 == int(s[10])


# ---------------------------------------------------------------- data classes

@dataclass
class Contact:
    id: str
    role: str
    name: str
    female: bool
    email: str
    phone: str
    start: int
    end: int | None = None


@dataclass
class Account:
    id: str
    name: str
    slug: str
    sector: str
    city: str
    segment: str
    employees0: int
    seats: int
    plan: str
    channel: str
    modules: list
    price_per_emp: float
    base_fee: int
    contract_start: date
    joined: int                        # day index when it became a customer (<= 0 for existing ones)
    csm: str
    contacts: list = field(default_factory=list)
    # truth
    churn_renewal: int | None = None   # day index of the renewal it does not renew
    notice: int | None = None          # day index of the formal notice (may be after END)
    story: str | None = None
    onset: int | None = None
    episodes: list = field(default_factory=list)
    expansion: bool = False

    @property
    def end_day(self) -> int:          # last day it is a customer (exclusive)
        return min(self.churn_renewal, N_DAYS) if self.churn_renewal is not None else N_DAYS


class World:
    """Collects rows for all tables; ids are sequential and stable for a given seed."""

    def __init__(self):
        self.rows = {k: [] for k in ("accounts", "contacts", "usage_weekly", "payroll_runs", "tickets", "messages",
                                     "invoices", "meetings", "renewals", "onboarding")}
        self.truth_messages = []
        self.truth_accounts = []
        self.seq = {"T": 40000, "M": 0, "I": 0, "G": 0}

    def next_id(self, kind: str) -> str:
        self.seq[kind] += 1
        n = self.seq[kind]
        return {"T": f"#{n}", "M": f"M{n:05d}", "I": f"FV/{n:06d}", "G": f"G{n:05d}"}[kind]


# ---------------------------------------------------------------- accounts and truth

# random syllables that happen to spell a real company or brand (found in the privacy review)
REAL_NAME_SWAP = {"Mirantis": "Mirotis", "Solutis": "Solovis", "Marista": "Marosta"}


def _company_name(rng, used: set, sector: str) -> tuple[str, str]:
    while True:
        root = rng.choice(SYL1) + rng.choice(SYL2) + rng.choice(SYL3)
        if root in used:
            continue
        used.add(root)
        root = REAL_NAME_SWAP.get(root, root)      # no extra random draws, so the rest of the world is unchanged
        word = rng.choice(SECTOR_WORD[sector])
        form = rng.choice(["sp. z o.o.", "sp. z o.o.", "sp. z o.o.", "S.A.", "sp.j.", "sp. k."])
        return f"{root} {word} {form}", _fold(root)


def _person(rng, female: bool | None = None) -> tuple[str, bool]:
    female = bool(rng.random() < 0.72) if female is None else female
    first = rng.choice(FIRST_F if female else FIRST_M)
    sur = rng.choice(SURN_SKI + SURN_PLAIN)
    if sur.endswith("sk") or sur.endswith("ck"):
        sur += "a" if female else "i"
    elif sur in ("Kamińsk", "Ostrowsk"):
        sur += "a" if female else "i"
    return f"{first} {sur}", female


def _contact(rng, acc: Account, role: str, start: int, n: int) -> Contact:
    name, female = _person(rng, None if role != "owner" else bool(rng.random() < 0.35))
    first, last = name.split(" ", 1)
    email = f"{_fold(first)}.{_fold(last)}@{acc.slug}.example"
    phone = f"+48 999 {rng.integers(100, 1000)} {rng.integers(100, 1000)}"
    return Contact(f"{acc.id}-C{n}", role, name, female, email, phone, start)


def make_accounts(rng) -> list[Account]:
    accounts, used = [], set()
    sector_ids = [s[0] for s in SECTORS]
    sector_p = np.array([s[2] for s in SECTORS])
    sector_p = sector_p / sector_p.sum()
    joined_days = [0] * N_INITIAL
    # new customers spread over the period
    for m in range(24):
        first = d2i(date(2024 + (11 + m) // 12, (11 + m) % 12 + 1, 1))
        for _ in range(NEW_PER_MONTH):
            joined_days.append(max(1, first + int(rng.integers(0, 28))))
    for i, joined in enumerate(joined_days):
        sector = str(rng.choice(sector_ids, p=sector_p))
        r = rng.random()
        if r < 0.45:
            segment, emp = "small", int(np.clip(rng.lognormal(np.log(22), 0.45), 10, 49))
            seats, plan, rate = int(rng.integers(1, 3)), "Start", 9.0
        elif r < 0.85:
            segment, emp = "mid", int(np.clip(rng.lognormal(np.log(110), 0.45), 50, 249))
            seats, plan, rate = int(rng.integers(2, 6)), "Pro", 7.0
        else:
            segment, emp = "large", int(np.clip(rng.lognormal(np.log(520), 0.6), 250, 2000))
            seats, plan, rate = int(rng.integers(4, 13)), "Enterprise", 5.5
        name, slug = _company_name(rng, used, sector)
        if joined <= 0:
            cs = date(2019, 1, 1) + timedelta(days=int(rng.integers(0, (date(2024, 11, 30) - date(2019, 1, 1)).days)))
        else:
            cs = i2d(joined)
        mods = [m for m, p in zip(MODULES, {"small": (0.55, 0.5, 0.2, 0.3), "mid": (0.85, 0.75, 0.45, 0.55),
                                            "large": (0.95, 0.9, 0.7, 0.8)}[segment], strict=False)
                if rng.random() < p]
        channel = "bureau" if (segment == "small" and rng.random() < 0.25) else "direct"
        csm = CSMS[int(rng.integers(0, len(CSMS)))][0]
        acc = Account(f"A{i + 1:04d}", name, slug, sector, str(rng.choice(CITIES)), segment, emp, seats, plan,
                      channel, mods, rate, 99, cs, joined, csm)
        acc.contacts.append(_contact(rng, acc, "hr_lead", min(joined, 0) - 400, 1))
        acc.contacts.append(_contact(rng, acc, "owner" if segment == "small" else "finance", min(joined, 0) - 400, 2))
        accounts.append(acc)
    return accounts


def _end_leads_at(acc: Account, day: int) -> None:
    """A hand-over on `day` ends every HR lead in office then, so there is one lead at a time. No random draws."""
    for c in acc.contacts:
        if c.role == "hr_lead" and c.start <= day and (c.end is None or c.end > day):
            c.end = day


def _one_lead_at_a_time(acc: Account) -> None:
    """An episode and a story can both add an HR lead; each lead then ends when the next one starts."""
    leads = sorted((c for c in acc.contacts if c.role == "hr_lead"), key=lambda c: c.start)
    for cur, nxt in zip(leads, leads[1:], strict=False):
        if cur.end is None or cur.end > nxt.start:
            cur.end = nxt.start


def renewals_of(acc: Account, until: date = date(2027, 3, 1)) -> list[int]:
    """Day indexes of the yearly renewals between the start of the data and `until`.

    The fate of each account is drawn only for renewals up to early 2027 (later notices would fall after the
    data ends). The renewals table lists one more year, so every client today has its next renewal date."""
    out = []
    for y in range(2024, 2029):
        try:
            r = acc.contract_start.replace(year=y)
        except ValueError:                       # 29 February
            r = date(y, 2, 28)
        if r > acc.contract_start and START < r <= until:
            out.append(d2i(r))
    return out


def decide_truth(acc: Account, rng) -> None:
    base = {"small": 0.13, "mid": 0.085, "large": 0.05}[acc.segment]
    for r in renewals_of(acc):
        if r < d2i(date(2025, 3, 1)):
            continue                              # notices for these came before the data starts
        first_renewal = (i2d(r) - acc.contract_start).days < 400
        p = base * (1.6 if first_renewal and acc.joined > 0 else 1.0)
        if rng.random() < p:
            acc.churn_renewal = r
            acc.notice = r - int(rng.integers(30, 91))
            acc.story = _story(acc, rng, first_renewal)
            acc.onset = _onset(acc, rng)
            return


def _story(acc: Account, rng, first_renewal: bool) -> str:
    if first_renewal and acc.joined > 0 and rng.random() < 0.55:
        return "low_adoption"
    names = [s for s in STORIES if STORY_SHARE[s] > 0]
    p = np.array([STORY_SHARE[s] * (1.8 if s == "outsourcing" and acc.segment == "small" else 1.0) for s in names])
    return str(rng.choice(names, p=p / p.sum()))


def _onset(acc: Account, rng) -> int:
    ranges = {"payroll_errors": (60, 150), "contact_change": (50, 170), "downsizing": (60, 160),
              "price": (20, 90), "support": (80, 180), "outsourcing": (40, 120), "silent": (0, 25)}
    lo, hi = ranges.get(acc.story, (0, 0))
    if acc.story == "low_adoption":
        return max(acc.joined, 0)
    return max(acc.notice - int(rng.integers(lo, hi + 1)), max(acc.joined, 0) + 14)


def plan_episodes(acc: Account, rng) -> None:
    """Things that look like risk but do not end in churn (for customers in a year they renew)."""
    alive_end = acc.notice if acc.notice is not None else acc.end_day
    start = max(acc.joined, 0) + 30
    for kind, per_year in (("one_off_error", 0.08), ("contact_handover", 0.07), ("price_question", 0.06),
                           ("support_spike", 0.05), ("late_payment", 0.06), ("downsize_stay", 0.02),
                           ("competitor_stay", 0.025)):
        n = rng.poisson(per_year * max(alive_end - start, 0) / 365)
        for _ in range(int(n)):
            if alive_end - start < 60:
                break
            day = int(rng.integers(start, alive_end - 30))
            if acc.onset is not None and day > acc.onset - 30:
                continue                          # keep episodes apart from a real churn story
            acc.episodes.append({"kind": kind, "day": day})
    acc.expansion = acc.churn_renewal is None and rng.random() < 0.15


# ---------------------------------------------------------------- simulation helpers

def ramp(day: int, a: int, b: int) -> float:
    if day <= a:
        return 0.0
    if day >= b:
        return 1.0
    return (day - a) / max(b - a, 1)


def season(day: int) -> float:
    """+1 in mid July, -1 in mid January."""
    d = i2d(day)
    return float(np.cos(2 * np.pi * (d.timetuple().tm_yday - 196) / 365.25))


def in_payroll_window(d: date) -> bool:
    return d.day >= 25 or d.day <= 5


class Sim:
    """Simulates one account. Factors are per day; tables are written into the World."""

    def __init__(self, acc: Account, world: World, rng):
        self.a, self.w, self.rng = acc, world, rng
        self.start = max(acc.joined, 0)
        self.end = acc.end_day
        n = N_DAYS
        self.act = np.ones(n)                  # active-user multiplier
        self.emp = np.ones(n)                  # headcount multiplier (story part)
        self.mod_drop = np.zeros(n)            # modules switched off
        self.tix = np.ones(n)                  # ticket-rate multiplier
        self.slow = np.ones(n)                 # ticket resolution-time multiplier
        self.cat_boost: dict[int, dict] = {}   # day -> extra ticket categories
        self.err_months: set = set()
        self.zus_reject_months: set = set()
        self.skip_payroll_months: set = set()
        self.late_pay: dict = {}               # (y, m) -> days late
        self.nps_bad = np.zeros(n, dtype=bool)
        self.meet_decline = np.zeros(n, dtype=bool)
        self.emails: list = []                 # (day, [topics], role) planned e-mails
        self.note_topics = np.empty(n, dtype=object)
        self.onboard_done = 8
        self.base_active = float(np.clip(rng.beta(9, 3), 0.35, 0.98))

    # ---- planning
    def plan(self):
        a, rng = self.a, self.rng
        if a.expansion:
            g0 = int(rng.integers(self.start + 60, max(self.start + 61, N_DAYS - 120)))
            self.emp[g0:] *= 1 + float(rng.uniform(0.15, 0.4)) * np.clip((np.arange(N_DAYS - g0)) / 120, 0, 1)
            self.emails.append((g0 + int(rng.integers(0, 30)), ["expansion"], "hr_lead"))
            if rng.random() < 0.6:
                self.emails.append((g0 + int(rng.integers(40, 120)), ["expansion"], "finance"))
        for ep in a.episodes:
            self._episode(ep["kind"], ep["day"])
        if a.story:
            getattr(self, f"_story_{a.story}")()
        _one_lead_at_a_time(a)
        if a.joined > 0 and a.story != "low_adoption":
            self.onboard_done = int(rng.choice([6, 7, 8, 8, 8]))

    def _sched(self, frac: float, topics: list, role: str = "hr_lead", prob: float = 1.0, jitter: int = 6):
        a = self.a
        if self.rng.random() > prob:
            return
        day = int(a.onset + frac * (a.notice - a.onset)) + int(self.rng.integers(-jitter, jitter + 1))
        day = min(max(day, a.onset, self.start + 1), a.notice - 1)
        self.emails.append((day, topics, role))

    def _month_of(self, day: int) -> tuple:
        d = i2d(day)
        return (d.year, d.month)

    def _story_payroll_errors(self):
        a, rng = self.a, self.rng
        m1 = a.onset + int(rng.integers(0, 20))
        months = [self._month_of(m1), self._month_of(m1 + 31)]
        if rng.random() < 0.4:
            months.append(self._month_of(m1 + 62))
        self.err_months.update(months)
        if rng.random() < 0.6:
            zm = months[int(rng.integers(0, 2))]
            self.zus_reject_months.add(zm)
            if rng.random() < 0.5:
                self.emails.append((d2i(date(zm[0] + (zm[1] == 12), zm[1] % 12 + 1, 1)) + int(rng.integers(10, 20)),
                                    ["zus_rejected"], "hr_lead"))
        self.act[a.onset:] *= 1 - 0.25 * np.array([ramp(d, a.onset + 40, a.notice) for d in range(a.onset, N_DAYS)])
        self.nps_bad[a.onset:] = True
        self.meet_decline[a.onset + 30:] = rng.random() < 0.5
        self._sched(0.15, ["payroll_error"])
        self._sched(0.45, ["payroll_error", "support_delay"] if rng.random() < 0.5 else ["payroll_error"])
        self._sched(0.65, ["competitor"], prob=0.55)
        self._sched(0.85, ["export"], prob=0.45)
        self._sched(0.97, ["cancellation"], role="owner" if a.segment == "small" else "finance", prob=0.5, jitter=3)

    def _story_contact_change(self):
        a, rng = self.a, self.rng
        _end_leads_at(a, a.onset)
        new = _contact(rng, a, "hr_lead", a.onset, len(a.contacts) + 1)
        a.contacts.append(new)
        a.contacts[0], a.contacts[-1] = a.contacts[-1], a.contacts[0]   # keep the current lead first
        dip = np.array([0.45 + 0.2 * ramp(d, a.onset + 30, a.onset + 90) - 0.2 * ramp(d, a.onset + 90, a.notice)
                        for d in range(a.onset, N_DAYS)])
        self.act[a.onset:] *= dip
        self.mod_drop[a.onset + 21:] += 1 + (rng.random() < 0.4)
        self.meet_decline[a.onset:] = rng.random() < 0.6
        if rng.random() < 0.3:                   # a hand-over e-mail exists even in some churn cases
            self.emails.append((a.onset - int(rng.integers(3, 15)), ["contact_change"], "old_lead"))
        self._sched(0.1, ["contact_change"], prob=0.6)
        self._sched(0.5, ["competitor"], prob=0.6)
        self._sched(0.8, ["export"], prob=0.5)
        self._sched(0.97, ["cancellation"], prob=0.4, jitter=3)

    def _story_downsizing(self):
        a, rng = self.a, self.rng
        cut = float(rng.uniform(0.3, 0.6))
        span = int(rng.integers(56, 112))
        self.emp[a.onset:] *= 1 - cut * np.array([ramp(d, a.onset, a.onset + span) for d in range(a.onset, N_DAYS)])
        self.act[a.onset:] *= 0.85
        self.mod_drop[a.onset + span // 2:] += (rng.random() < 0.5)
        self._sched(0.2, ["downsizing"], role="owner" if a.segment == "small" else "hr_lead", prob=0.7)
        self._sched(0.6, ["price"], role="finance" if a.segment != "small" else "owner", prob=0.5)
        self._sched(0.97, ["cancellation"], prob=0.4, jitter=3)
        if rng.random() < 0.3:
            for k in range(2):
                self.late_pay[self._month_of(a.onset + 40 + 31 * k)] = int(rng.integers(15, 45))
        self.nps_bad[a.onset + 30:] = rng.random() < 0.5

    def _story_price(self):
        a, rng = self.a, self.rng
        fin = "owner" if a.segment == "small" else "finance"
        self._sched(0.1, ["price"], role=fin, prob=0.9)
        self._sched(0.45, ["competitor"], role=fin, prob=0.65)
        self._sched(0.7, ["price"], role=fin, prob=0.4)
        self._sched(0.97, ["cancellation"], role=fin, prob=0.45, jitter=3)
        if rng.random() < 0.25:
            self.late_pay[self._month_of(a.onset + 20)] = int(rng.integers(10, 35))
        self.meet_decline[a.onset:] = rng.random() < 0.4

    def _story_low_adoption(self):
        a, rng = self.a, self.rng
        self.onboard_done = int(rng.integers(2, 5))
        self.base_active = float(rng.uniform(0.3, 0.5))
        self.act[self.start:] *= np.array([1 - 0.5 * ramp(d, self.start + 60, a.notice)
                                           for d in range(self.start, N_DAYS)])
        self.mod_drop[self.start:] += max(len(a.modules) - int(rng.integers(0, 2)), 0)
        self.tix[self.start:] *= 0.5
        self.meet_decline[self.start + 90:] = True
        if rng.random() < 0.4:
            self.emails.append((self.start + int(rng.integers(20, 60)), ["training"], "hr_lead"))
        self._sched(0.8, ["price"], role="owner" if a.segment == "small" else "finance", prob=0.3)
        self._sched(0.97, ["cancellation"], prob=0.4, jitter=3)

    def _story_support(self):
        a, rng = self.a, self.rng
        self.tix[a.onset:] *= 1.8
        self.slow[a.onset:] *= float(rng.uniform(3.5, 6.0))
        self.act[a.onset:] *= 1 - 0.2 * np.array([ramp(d, a.onset + 60, a.notice) for d in range(a.onset, N_DAYS)])
        if rng.random() < 0.4:
            self.err_months.add(self._month_of(a.onset + int(rng.integers(20, 60))))
        self.nps_bad[a.onset:] = True
        self._sched(0.25, ["support_delay"])
        self._sched(0.4, ["law_change"], prob=0.6)
        self._sched(0.6, ["support_delay"], prob=0.8)
        self._sched(0.75, ["competitor"], prob=0.4)
        self._sched(0.97, ["cancellation"], prob=0.35, jitter=3)

    def _story_outsourcing(self):
        a, rng = self.a, self.rng
        role = "owner" if a.segment == "small" else "finance"
        self._sched(0.05, ["outsourcing"], role=role, prob=0.75)
        self._sched(0.5, ["export"], prob=0.7)
        self._sched(0.97, ["cancellation"], role=role, prob=0.5, jitter=3)
        switch = int(a.onset + 0.45 * (a.notice - a.onset))
        self.act[switch:] *= 0.25
        self.mod_drop[switch:] += 2
        for k in range(int(rng.integers(1, 3))):
            self.skip_payroll_months.add(self._month_of(switch + 31 * k + 15))

    def _story_silent(self):
        a, rng = self.a, self.rng
        if rng.random() < 0.35:
            self.emails.append((max(a.notice - int(rng.integers(3, 25)), self.start + 1), ["ownership_change"],
                                "owner"))

    def _episode(self, kind: str, day: int):
        rng, a = self.rng, self.a
        if kind == "one_off_error":
            self.err_months.add(self._month_of(day))
            if rng.random() < 0.5:
                self.emails.append((day + int(rng.integers(1, 6)), ["payroll_error"], "hr_lead"))
        elif kind == "contact_handover":
            _end_leads_at(a, day)
            new = _contact(rng, a, "hr_lead", day, len(a.contacts) + 1)
            a.contacts.append(new)
            a.contacts[0], a.contacts[-1] = a.contacts[-1], a.contacts[0]
            self.emails.append((day - int(rng.integers(3, 15)), ["contact_change"], "old_lead"))
            if rng.random() < 0.7:
                self.emails.append((day + int(rng.integers(3, 20)), ["training"], "hr_lead"))
            self.act[day:day + 21] *= 0.75
        elif kind == "price_question":
            self.emails.append((day, ["price"], "finance" if a.segment != "small" else "owner"))
            if rng.random() < 0.4:
                self.emails.append((day + int(rng.integers(20, 60)), ["praise"], "hr_lead"))
        elif kind == "support_spike":
            self.slow[day:day + 35] *= 4
            self.tix[day:day + 35] *= 1.5
            if rng.random() < 0.4:
                self.emails.append((day + int(rng.integers(7, 30)), ["support_delay"], "hr_lead"))
        elif kind == "late_payment":
            self.late_pay[self._month_of(day)] = int(rng.integers(20, 60))
            if rng.random() < 0.5:
                self.emails.append((day + int(rng.integers(0, 10)), ["billing"], "finance"))
        elif kind == "downsize_stay":
            self.emp[day:] *= 1 - float(rng.uniform(0.15, 0.3)) * np.clip(np.arange(N_DAYS - day) / 60, 0, 1)
            if rng.random() < 0.5:
                self.emails.append((day + int(rng.integers(0, 20)), ["downsizing"], "hr_lead"))
        elif kind == "competitor_stay":
            self.emails.append((day, ["competitor"], "finance" if a.segment != "small" else "owner"))

    # ---- drawing the observable data
    def run(self):
        self.plan()
        self._contacts_rows()
        self._usage()
        self._payroll()
        self._tickets()
        self._invoices()
        self._meetings_and_notes()
        self._emails()
        self._nps()
        self._renewal_rows()
        self._onboarding()

    def alive(self, day: int) -> bool:
        return self.start <= day < self.end

    def _contacts_rows(self):
        for c in self.a.contacts:
            self.w.rows["contacts"].append({
                "contact_id": c.id, "account_id": self.a.id, "role": c.role, "name": c.name, "email": c.email,
                "phone": c.phone, "start": str(i2d(c.start)) if c.start > 0 else "",
                "end": str(i2d(c.end)) if c.end is not None else ""})

    def _employees(self, day: int) -> int:
        amp = dict((s[0], s[3]) for s in SECTORS)[self.a.sector]
        growth = 1 + 0.04 * day / 365
        return max(3, int(round(self.a.employees0 * growth * (1 + amp * season(day)) * self.emp[day])))

    def _usage(self):
        rng, a = self.rng, self.a
        for wk in range(N_WEEKS):
            d0 = wk * 7
            if not self.alive(d0):
                continue
            mult = float(np.mean(self.act[d0:d0 + 7]))
            month_end = any(in_payroll_window(i2d(d)) for d in range(d0, d0 + 7))
            p = np.clip(self.base_active * mult * (1.1 if month_end else 0.9) + rng.normal(0, 0.05), 0.02, 1)
            active = int(rng.binomial(a.seats, p))
            logins = int(rng.poisson(active * (9 if month_end else 4) * max(mult, 0.2))) if active else 0
            if month_end and mult > 0.3:
                # whoever runs payroll logs in during the payroll week (no extra random draw, so the rest of
                # the account's data stays the same)
                active, logins = max(active, 1), max(logins, 2)
            used = []
            drop = int(self.mod_drop[d0])
            for m in a.modules:
                if rng.random() < (0.92 if month_end else 0.75) * min(mult + 0.1, 1):
                    used.append(m)
            used = used[: max(len(used) - drop, 0)]
            self.w.rows["usage_weekly"].append({
                "account_id": a.id, "week_start": str(i2d(d0)), "active_users": active, "logins": logins,
                "employees": self._employees(d0 + 3), "modules_used": ";".join(used)})

    def _payroll(self):
        rng, a = self.rng, self.a
        payday_type = "next_10" if rng.random() < 0.4 else "month_end"
        d = date(START.year, START.month, 1)
        while d <= END:
            ym = (d.year, d.month)
            if payday_type == "month_end":
                nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
                pay = nxt - timedelta(days=1)
            else:
                pay = date(d.year + (d.month == 12), d.month % 12 + 1, 10)
            run = pay - timedelta(days=int(rng.integers(1, 4)))
            nxt_month = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
            zus_day = nxt_month + timedelta(days=int(rng.integers(5, 14)))
            if self.alive(d2i(run)) and run <= END:
                status, corrections = "on_time", 0
                if ym in self.skip_payroll_months:
                    status = "not_run"
                elif ym in self.err_months:
                    corrections = int(rng.integers(2, 9))
                    status = "late" if rng.random() < 0.35 else "on_time"
                elif rng.random() < 0.03:
                    corrections = 1
                zus = "not_sent" if status == "not_run" else (
                    "rejected" if ym in self.zus_reject_months or rng.random() < 0.01 else "accepted")
                self.w.rows["payroll_runs"].append({
                    "account_id": a.id, "period": f"{d.year}-{d.month:02d}", "run_date": str(run), "pay_date": str(pay),
                    "status": status, "corrections": corrections,
                    "zus_sent": str(zus_day) if zus != "not_sent" and zus_day <= END else "",
                    "zus_status": zus if zus_day <= END else "pending"})
                if corrections >= 2:
                    for _ in range(int(rng.integers(1, 4))):
                        self.cat_boost.setdefault(d2i(run) + int(rng.integers(0, 4)), {})["payroll_calc"] = 1
                if zus == "rejected" and zus_day <= END:
                    self.cat_boost.setdefault(d2i(zus_day) + 1, {})["zus"] = 1
            d = nxt_month

    def _ticket_text(self, cat: str, day: int, ticket_no: str):
        split = "calib" if i2d(day) < CUT else "test"
        t = self.rng.choice(texts.tickets(cat, split))
        slots = self._slots(day, ticket_no)
        subj_pl, subj_en = texts.fill(t["subject_pl"], slots, "pl"), texts.fill(t["subject_en"], slots, "en")
        body_pl, body_en = texts.fill(t["body_pl"], slots, "pl"), texts.fill(t["body_en"], slots, "en")
        if "Termin mija na koniec stycznia." in body_pl and i2d(day).month not in (1, 12):   # the deadline has passed
            body_pl = body_pl.replace("Termin mija na koniec stycznia.",
                                      "Termin już minął, a deklaracja nadal nie jest wysłana.")
            body_en = body_en.replace("The deadline is at the end of January.",
                                      "The deadline has passed and the declaration is still not sent.")
        if "do końca lutego." in body_pl and i2d(day).month > 2:    # PIT-11 is due by the end of February
            body_pl = body_pl.replace("Chcemy je udostępnić do końca lutego.", "Chcemy je udostępnić jak najszybciej.")
            body_en = body_en.replace("We want to make it available by the end of February.",
                                      "We want to make it available as soon as possible.")
        if cat in ("payroll_calc", "zus") and self.rng.random() < 0.08:
            pes = fake_pesel(self.rng)
            body_pl += f" Dotyczy pracownika o numerze PESEL {pes}."
            body_en += f" It concerns the employee with PESEL number {pes}."
        return t["id"], subj_pl, subj_en, body_pl, body_en

    def _slots(self, day: int, ticket_no: str = "#40001") -> dict:
        d = i2d(day)
        prev = (d.month - 2) % 12 if d.day < 15 else d.month - 1
        rng = self.rng
        emp = self._employees(min(day, N_DAYS - 1))
        return {"month_idx": prev, "n_emp": emp, "n_less": max(2, int(emp * rng.uniform(0.15, 0.5))),
                "day": int(rng.integers(1, 29)), "ticket": ticket_no, "pct": int(rng.choice([5, 8, 9, 10, 12, 15])),
                "module": str(rng.choice(self.a.modules or ["ppk"])),
                "zus_day": 15 if self.a.name.endswith(("sp. z o.o.", "S.A.")) else 20,
                "amount": int(round(self.a.price_per_emp * emp * 12 / 100) * 100)}

    def _tickets(self):
        rng, a = self.rng, self.a
        weekly = ({"small": 0.12, "mid": 0.3, "large": 0.7}[a.segment]
                  * (a.employees0 / {"small": 22, "mid": 110, "large": 520}[a.segment]) ** 0.3)
        days = np.arange(N_DAYS)
        rate = np.full(N_DAYS, weekly / 7) * self.tix
        for d in range(N_DAYS):
            dd = i2d(d)
            if in_payroll_window(dd):
                rate[d] *= 1.6
            if (dd.month == 1 and dd.day >= 2) or dd.month == 2:
                rate[d] *= 1.4
        counts = rng.poisson(rate)
        cats = list(TICKET_CATS)
        cp = np.array(list(TICKET_CATS.values()))
        cp = cp / cp.sum()
        for d in days:
            if not self.alive(int(d)):
                continue
            todo = [str(rng.choice(cats, p=cp)) for _ in range(int(counts[d]))]
            dd = i2d(int(d))
            todo = ["pit" if (c == "how_to" and dd.month in (1, 2) and rng.random() < 0.5) else c for c in todo]
            todo += list(self.cat_boost.get(int(d), {}).keys())
            for cat in todo:
                self._one_ticket(int(d), cat)

    def _one_ticket(self, day: int, cat: str):
        rng, a = self.rng, self.a
        no = self.w.next_id("T")
        tid, spl, sen, bpl, ben = self._ticket_text(cat, day, no)
        prio = "high" if cat in ("payroll_calc", "zus") and in_payroll_window(i2d(day)) else (
            "normal" if rng.random() < 0.85 else "high")
        res = float(rng.lognormal(np.log(1.2), 0.8)) * self.slow[day] * (1.4 if prio == "normal" else 0.8)
        closed = day + res
        escalated = bool(res > 7 and rng.random() < 0.5) or bool(res > 3 and prio == "high" and rng.random() < 0.3)
        esc_day = day + int(min(res, 7) * rng.uniform(0.5, 1.0)) if escalated else None
        followups = []
        if res > 3 and rng.random() < 0.55:
            fday = day + int(rng.integers(3, max(4, min(int(res), 9))))
            if fday < min(closed, N_DAYS, self.end):
                split = "calib" if i2d(fday) < CUT else "test"
                f = rng.choice(texts.tickets("followup", split))
                slots = self._slots(fday, no)
                f_pl, f_en = texts.fill(f["body_pl"], slots, "pl"), texts.fill(f["body_en"], slots, "en")
                if fday - day < 7:                       # "a week ago" only when a week has passed
                    f_pl = f_pl.replace("tydzień temu", "kilka dni temu")
                    f_en = f_en.replace("a week ago", "a few days ago")
                followups.append({"date": str(i2d(fday)), "text_pl": f_pl, "text_en": f_en, "phrase_id": f["id"]})
        closed_day = int(np.ceil(closed))
        csat = ""
        if closed_day < N_DAYS and rng.random() < 0.4:
            csat = int(np.clip(round(5.2 - 0.35 * res + rng.normal(0, 0.6)), 1, 5))
        self.w.rows["tickets"].append({
            "ticket_id": no, "account_id": a.id, "opened": str(i2d(day)),
            "closed": str(i2d(closed_day)) if closed_day < N_DAYS else "", "category": cat, "priority": prio,
            "escalated": escalated,
            "escalated_on": str(i2d(esc_day)) if esc_day is not None and esc_day < N_DAYS else "",
            "subject_pl": spl, "subject_en": sen, "body_pl": bpl, "body_en": ben,
            "followups": followups, "csat": csat, "phrase_id": tid})

    def _invoices(self):
        rng, a = self.rng, self.a
        d = date(START.year, START.month, 1)
        while d <= END:
            if self.alive(d2i(d)):
                due = d + timedelta(days=14)
                ym = (d.year, d.month)
                if ym in self.late_pay:
                    late = self.late_pay[ym]
                elif rng.random() < 0.08:
                    late = int(rng.integers(1, 11))
                else:
                    late = int(min(0, rng.normal(-3, 3)))
                paid = due + timedelta(days=late)
                emp = self._employees(d2i(d))
                amount = round(a.base_fee + a.price_per_emp * emp, 2)
                self.w.rows["invoices"].append({
                    "invoice_id": self.w.next_id("I"), "account_id": a.id, "issued": str(d), "due": str(due),
                    "paid": str(paid) if paid <= END else "", "amount_pln": amount})
            d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)

    def _meetings_and_notes(self):
        rng, a = self.rng, self.a
        every = {"large": 91, "mid": 182, "small": 540}[a.segment]
        day = self.start + int(rng.integers(10, every))
        while day < min(self.end, N_DAYS):
            kind = "qbr" if a.segment != "small" and rng.random() < 0.6 else "check_in"
            declined = bool(self.meet_decline[day]) and rng.random() < 0.8
            mid = self.w.next_id("G")
            self.w.rows["meetings"].append({"meeting_id": mid, "account_id": a.id, "date": str(i2d(day)),
                                            "type": kind, "status": "declined" if declined else "held"})
            if not declined and rng.random() < 0.75:
                self._note(day, kind)
            day += every + int(rng.integers(-20, 21))
        if a.joined > 0:
            for k, off in enumerate((7, 21, 45)):
                if self.start + off < N_DAYS:
                    self.w.rows["meetings"].append({"meeting_id": self.w.next_id("G"), "account_id": a.id,
                                                    "date": str(i2d(self.start + off)), "type": "onboarding",
                                                    "status": "held" if (k == 0 or self.onboard_done >= 5)
                                                    else "declined"})

    def _note_topics(self, day: int) -> list:
        a, rng = self.a, self.rng
        if a.story and a.onset is not None and a.onset <= day < (a.notice or N_DAYS):
            story_topics = {"payroll_errors": ["payroll_error", "competitor"],
                            "contact_change": ["contact_change", "competitor"],
                            "downsizing": ["downsizing", "price"], "price": ["price", "competitor"],
                            "low_adoption": ["training", "price"], "support": ["support_delay", "law_change"],
                            "outsourcing": ["outsourcing", "export"], "silent": []}[a.story]
            if story_topics and rng.random() < 0.8:
                return [str(rng.choice(story_topics))]
        recent = [t for (d, t, _) in self.emails if day - 60 <= d <= day]
        if recent and rng.random() < 0.5:
            return [recent[-1][0]]
        return [str(rng.choice(["praise", "expansion", "training", "law_change", "billing"],
                               p=[0.35, 0.2, 0.2, 0.15, 0.1]))]

    def _note(self, day: int, kind: str):
        topics = self._note_topics(day)
        split = "calib" if i2d(day) < CUT else "test"
        s = self.rng.choice(texts.sentences("note", topics[0], split))
        slots = self._slots(day)
        title_pl = "Notatka z QBR" if kind == "qbr" else "Notatka z rozmowy"
        title_en = "QBR note" if kind == "qbr" else "Call note"
        self._add_message(day, "note", "csm", None, [s], f"{title_pl}", f"{title_en}", slots)

    def _emails(self):
        rng = self.rng
        # everyday traffic: questions, invoices, praise, keyword traps
        n = rng.poisson(0.11 * (self.end - self.start) / 30)
        for _ in range(int(n)):
            day = int(rng.integers(self.start + 1, max(self.start + 2, min(self.end, N_DAYS))))
            r = rng.random()
            if r < 0.3:
                self.emails.append((day, ["_distractor"], "hr_lead"))
            else:
                dd = i2d(day)
                law_season = date(2025, 12, 1) <= dd <= date(2026, 2, 28) or dd.month in (1, 2)
                pool = ["training", "billing", "praise", "expansion", "law_change"]
                p = [0.3, 0.2, 0.2, 0.1, 0.2 if law_season else 0.05]
                p = np.array(p) / sum(p)
                self.emails.append((day, [str(rng.choice(pool, p=p))], "hr_lead" if rng.random() < 0.7 else "finance"))
        for day, topics, role in sorted(self.emails, key=lambda e: e[0]):
            if not (self.start < day < min(self.end, N_DAYS)):
                continue
            split = "calib" if i2d(day) < CUT else "test"
            sents = []
            for t in topics:
                if t == "_distractor":
                    sents.append(rng.choice(texts.sentences("distractor", None, split)))
                else:
                    sents.append(rng.choice(texts.sentences("email", t, split)))
            if rng.random() < 0.15 and topics[0] != "_distractor":    # a second, unrelated sentence
                sents.append(rng.choice(texts.sentences("distractor", None, split)))
            contact = self._contact_for(role, day)
            self._add_message(day, "email", role if role != "old_lead" else "hr_lead", contact, sents, "", "",
                              self._slots(day))

    def _contact_for(self, role: str, day: int) -> Contact:
        cs = self.a.contacts
        if role == "old_lead":
            olds = [c for c in cs if c.role == "hr_lead" and c.start <= day and c.end is not None and c.end >= day]
            if olds:
                return olds[0]
            role = "hr_lead"
        for c in cs:
            if c.role == role and c.start <= day and (c.end is None or c.end > day):
                return c
        for c in cs:
            if c.start <= day and (c.end is None or c.end > day):
                return c
        return cs[0]

    def _add_message(self, day, kind, role, contact, sents, title_pl, title_en, slots, nps=None):
        a = self.a
        # plans ("we will close the hall in {month}") name next month; reports name the last closed month
        future = {**slots, "month_idx": i2d(day).month % 12}
        body_pl = " ".join(texts.fill(s["pl"], future if s["id"] in _FUTURE_MONTH else slots, "pl") for s in sents)
        body_en = " ".join(texts.fill(s["en"], future if s["id"] in _FUTURE_MONTH else slots, "en") for s in sents)
        body_pl, body_en = _wage_year(body_pl, body_en, i2d(day))
        topics = sorted({t for s in sents for t in s["topics"]})
        if kind == "email":
            subj_pl, subj_en = _subject(topics, self.rng)
            text_pl = (f"Dzień dobry,\n\n{body_pl}\n\nPozdrawiam,\n{contact.name}\n{ROLE_PL[contact.role]}\n"
                       f"tel. {contact.phone}")
            text_en = (f"Hello,\n\n{body_en}\n\nBest regards,\n{contact.name}\n{ROLE_EN[contact.role]}\n"
                       f"tel. {contact.phone}")
        else:
            subj_pl, subj_en, text_pl, text_en = title_pl, title_en, body_pl, body_en
        mid = self.w.next_id("M")
        self.w.rows["messages"].append({
            "message_id": mid, "account_id": a.id, "date": str(i2d(day)), "kind": kind,
            "from": contact.id if contact else "csm", "from_role": contact.role if contact else "csm",
            "subject_pl": subj_pl, "subject_en": subj_en, "text_pl": text_pl, "text_en": text_en,
            "nps_score": "" if nps is None else nps})
        self.w.truth_messages.append({"message_id": mid, "topics": topics, "phrase_ids": [s["id"] for s in sents],
                                      "split": "calib" if i2d(day) < CUT else "test"})

    def _nps(self):
        rng, a = self.rng, self.a
        for wave in NPS_WAVES:
            day = d2i(wave) + int(rng.integers(0, 10))
            if not self.alive(day) or day >= N_DAYS or day - self.start < 60 or rng.random() > 0.35:
                continue
            if a.notice is not None and day >= a.notice:
                continue
            bad = bool(self.nps_bad[day]) and rng.random() < 0.7
            if bad:
                score = int(rng.integers(0, 7))
            else:
                score = int(rng.choice([10, 9, 8, 7, 6, 5, 3], p=[0.25, 0.22, 0.2, 0.15, 0.08, 0.06, 0.04]))
            sents = []
            if rng.random() < 0.5:
                split = "calib" if i2d(day) < CUT else "test"
                if bad and a.story:
                    t = {"payroll_errors": "payroll_error", "contact_change": "training", "downsizing": "price",
                         "price": "price", "low_adoption": "training", "support": "support_delay",
                         "outsourcing": "outsourcing", "silent": "praise"}[a.story]
                elif score >= 9:
                    t = "praise"
                elif score <= 6:
                    t = str(rng.choice(["support_delay", "price", "training"]))
                else:
                    t = str(rng.choice(["training", "law_change", "praise"]))
                sents = [rng.choice(texts.sentences("email", t, split))]
            contact = self._contact_for("hr_lead", day)
            if sents:
                self._add_message(day, "nps", contact.role, contact, sents, "Ankieta NPS", "NPS survey",
                                  self._slots(day), nps=score)
            else:
                mid = self.w.next_id("M")
                self.w.rows["messages"].append({
                    "message_id": mid, "account_id": a.id, "date": str(i2d(day)), "kind": "nps", "from": contact.id,
                    "from_role": contact.role, "subject_pl": "Ankieta NPS", "subject_en": "NPS survey",
                    "text_pl": "", "text_en": "", "nps_score": score})
                self.w.truth_messages.append({"message_id": mid, "topics": [], "phrase_ids": [],
                                              "split": "calib" if i2d(day) < CUT else "test"})

    def _renewal_rows(self):
        a = self.a
        for r in renewals_of(a, until=date(2027, 12, 31)):
            if r <= self.start:
                continue
            churn = a.churn_renewal == r
            uplift = PRICE_LIST_UPLIFT if i2d(r) >= PRICE_LIST_CHANGE else 0
            notice = a.notice if churn else None
            if notice is not None and notice > N_DAYS - 1:
                notice = None
            status = "notice_given" if notice is not None else ("renewed" if r < N_DAYS else "upcoming")
            self.w.rows["renewals"].append({
                "account_id": a.id, "renewal_date": str(i2d(r)), "price_change_pct": uplift,
                "notice_date": str(i2d(notice)) if notice is not None else "", "status": status})
            if churn:
                break

    def _onboarding(self):
        a, rng = self.a, self.rng
        if a.joined <= 0:
            return
        for k, step in enumerate(ONBOARDING_STEPS):
            done = ""
            if k < self.onboard_done:
                day = self.start + 3 + int(k * rng.uniform(5, 11))
                if day < N_DAYS:
                    done = str(i2d(day))
            self.w.rows["onboarding"].append({"account_id": a.id, "step": step, "order": k + 1, "completed": done})


SUBJECTS = {
    "price": [("Odnowienie umowy", "Contract renewal"), ("Oferta na kolejny rok", "Offer for next year")],
    "competitor": [("Pytanie", "Question"), ("Organizacja kadr i płac", "Organising HR and payroll")],
    "export": [("Dane po zakończeniu umowy", "Data after the contract"), ("Prośba", "Request")],
    "cancellation": [("Umowa", "Contract"), ("Sprawa umowy", "About the contract")],
    "payroll_error": [("Lista płac", "Payroll"), ("Pilne: wynagrodzenia", "Urgent: salaries")],
    "zus_rejected": [("ZUS", "ZUS"), ("Deklaracje", "Declarations")],
    "law_change": [("Pytanie o zmiany 2026", "Question about 2026 changes"), ("Pytanie", "Question")],
    "support_delay": [("Zgłoszenie bez odpowiedzi", "Ticket without an answer"),
                      ("Prośba o kontakt", "Please contact us")],
    "contact_change": [("Zmiana osoby kontaktowej", "Change of contact person"), ("Informacja", "Information")],
    "downsizing": [("Zmiany w firmie", "Changes in the company"), ("Informacja", "Information")],
    "outsourcing": [("Organizacja płac", "Organising payroll"), ("Informacja", "Information")],
    "ownership_change": [("Zmiany właścicielskie", "Ownership changes"), ("Informacja", "Information")],
    "expansion": [("Nowi pracownicy", "New employees"), ("Rozszerzenie", "Extension")],
    "praise": [("Podziękowanie", "Thank you"), ("Informacja zwrotna", "Feedback")],
    "training": [("Szkolenie", "Training"), ("Prośba o pomoc", "Request for help")],
    "billing": [("Faktura", "Invoice"), ("Płatność", "Payment")],
}


_FUTURE_MONTH = {   # phrase-bank sentences about a plan, so their month must lie ahead
    "cancellation-e07", "downsizing-e03", "downsizing-e08", "downsizing-e17", "outsourcing-e14", "outsourcing-e20",
    "expansion-e09", "expansion-e16", "downsizing-n04", "outsourcing-n10",
}

_WAGE_PHRASES = (   # (pl, en) phrase-bank sentences written for the turn of 2025/2026
    ("Czy system uwzględnia już płacę minimalną 4806 zł od 1 stycznia 2026?",
     "Does the system already handle the minimum wage of 4806 zł from 1 January 2026?"),
    ("Czy macie już zaktualizowaną płacę minimalną na 2026 rok?",
     "Do you already have the minimum wage updated for 2026?"),
    ("Według właściciela firma chce wiedzieć, czy minimalne wynagrodzenie 2026 jest już w programie.",
     "According to the owner, the company wants to know whether the 2026 minimum wage is already in the program."),
)


def _wage_year(pl: str, en: str, d: date) -> tuple[str, str]:
    """Minimum-wage questions follow the calendar: from September a client asks about next year's wage, from
    January to March about this year's, and from April to August, before it is set, whether it will be added
    once announced. No random draws, so the rest of the data stays the same."""
    if "2026" not in pl:
        return pl, en
    year = d.year + 1 if d.month >= 9 else d.year
    for i, (p, e) in enumerate(_WAGE_PHRASES):
        if p not in pl:
            continue
        if 4 <= d.month <= 8:
            nxt = d.year + 1
            if i == 2:
                p2 = (f"Według właściciela firma chce wiedzieć, czy minimalne wynagrodzenie na {nxt} rok trafi do "
                      f"programu zaraz po ogłoszeniu.")
                e2 = (f"According to the owner, the company wants to know whether the {nxt} minimum wage will be in "
                      f"the program as soon as it is announced.")
            else:
                p2 = f"Czy system uwzględni płacę minimalną na {nxt} rok, gdy zostanie ogłoszona?"
                e2 = f"Will the system include the minimum wage for {nxt} once it is announced?"
        elif i == 0 and year != 2026:
            p2 = f"Czy system uwzględnia już nową płacę minimalną od 1 stycznia {year}?"
            e2 = f"Does the system already handle the new minimum wage from 1 January {year}?"
        else:
            p2, e2 = p.replace("2026", str(year)), e.replace("2026", str(year))
        pl, en = pl.replace(p, p2), en.replace(e, e2)
    return pl, en


def _subject(topics, rng):
    if not topics:
        return ("Pytanie", "Question")
    return SUBJECTS[topics[0]][int(rng.integers(0, 2))]


# ---------------------------------------------------------------- writing

def _account_row(a: Account) -> dict:
    return {"account_id": a.id, "name": a.name, "sector": a.sector, "city": a.city, "segment": a.segment,
            "plan": a.plan, "seats": a.seats, "modules": ";".join(a.modules), "channel": a.channel,
            "employees_at_signup": a.employees0, "price_per_employee_pln": a.price_per_emp,
            "base_fee_pln": a.base_fee, "contract_start": str(a.contract_start),
            "customer_since": str(a.contract_start), "csm": a.csm,
            "arr_pln": int(round(12 * (a.base_fee + a.price_per_emp * a.employees0), -2))}


def generate(seed: int = SEED) -> World:
    master = np.random.default_rng(seed)
    accounts = make_accounts(master)
    world = World()
    for i, acc in enumerate(accounts):
        rng = np.random.default_rng([seed, i])
        decide_truth(acc, rng)
        plan_episodes(acc, rng)
        Sim(acc, world, rng).run()
        world.rows["accounts"].append(_account_row(acc))
        world.truth_accounts.append({
            "account_id": acc.id, "fate": "churn" if acc.churn_renewal is not None else "stay",
            "story": acc.story, "renewal_lost": str(i2d(acc.churn_renewal)) if acc.churn_renewal is not None else None,
            "notice": str(i2d(acc.notice)) if acc.notice is not None else None,
            "onset": str(i2d(acc.onset)) if acc.onset is not None else None,
            "episodes": [{"kind": e["kind"], "date": str(i2d(e["day"]))} for e in acc.episodes],
            "expansion": acc.expansion})
    return world


CSV_TABLES = ("accounts", "contacts", "usage_weekly", "payroll_runs", "invoices", "meetings", "renewals", "onboarding")
JSONL_TABLES = ("tickets", "messages")


def write(world: World, world_dir: Path = WORLD_DIR, truth_dir: Path = TRUTH_DIR) -> dict:
    world_dir.mkdir(parents=True, exist_ok=True)
    truth_dir.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for name in CSV_TABLES:
        rows = world.rows[name]
        buf = io.StringIO()
        wr = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)
        hashes[f"{name}.csv.gz"] = _write_gz(world_dir / f"{name}.csv.gz", buf.getvalue())
    for name in JSONL_TABLES:
        content = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in world.rows[name])
        hashes[f"{name}.jsonl.gz"] = _write_gz(world_dir / f"{name}.jsonl.gz", content)
    content = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in world.truth_messages)
    hashes["truth/message_topics.jsonl.gz"] = _write_gz(truth_dir / "message_topics.jsonl.gz", content)
    content = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in world.truth_accounts)
    hashes["truth/accounts.jsonl.gz"] = _write_gz(truth_dir / "accounts.jsonl.gz", content)
    (world_dir / "MANIFEST.json").write_text(json.dumps({"seed": SEED, "sha256": hashes}, indent=1) + "\n")
    return hashes


def _write_gz(path: Path, text: str) -> str:
    data = text.encode("utf-8")
    with open(path, "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0, filename="") as gz:
            gz.write(data)
    return hashlib.sha256(data).hexdigest()
