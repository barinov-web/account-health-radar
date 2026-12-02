"""Account Health Radar: early churn warnings with reasons for a B2B SaaS Customer Success team."""

from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
WORLD_DIR = DATA_DIR / "world"        # what the company's systems would hold (CRM, product, helpdesk, billing)
TRUTH_DIR = DATA_DIR / "truth"        # the hidden answer key of the simulation; only evals read it
RESULTS_DIR = ROOT / "results"
SITE_DIR = ROOT / "site"
WORK_DIR = ROOT / "work"              # local outputs (logs, CRM payloads, Slack messages); not in git

# The simulated period: 104 full weeks, Monday 2 Dec 2024 to Sunday 29 Nov 2026.
START = date(2024, 12, 2)
END = date(2026, 11, 29)
TODAY = date(2026, 11, 30)            # "now" in the demo: the Monday after the last full week

__version__ = "1.1.0"
