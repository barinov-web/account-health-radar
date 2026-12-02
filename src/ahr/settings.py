"""Read config/settings.toml."""

from __future__ import annotations

import tomllib
from functools import lru_cache

from . import CONFIG_DIR


def _read(name: str) -> dict:
    with (CONFIG_DIR / name).open("rb") as fh:
        return tomllib.load(fh)


@lru_cache(maxsize=1)
def settings() -> dict:
    return _read("settings.toml")


@lru_cache(maxsize=1)
def playbook_rules() -> dict:
    """The weights and thresholds of the playbook rules (config/playbooks.toml)."""
    return _read("playbooks.toml")
