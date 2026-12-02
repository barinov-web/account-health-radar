"""Smoke test of the demo build: it writes the main files into a given folder, they parse, and the build date
is the data's as-of date (so the same data gives the same files)."""

import json

import pytest

from ahr import TODAY, score as S, site_build
from ahr.world import d2i, load


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("site") / "data"
    mp = pytest.MonkeyPatch()
    # the full weekly history takes ~15 s to score; the build only needs three Mondays for this check
    def few_scores(tags_run, *args, **kwargs):
        tags = site_build.load_tags(tags_run)
        today = d2i(TODAY)
        accs = load()
        return tuple(S.score_account(a, day, tags) for day in (today - 28, today - 7, today)
                     for a in accs.values() if a.is_scorable(day))
    mp.setattr(site_build, "all_scores", few_scores)
    mp.setattr(site_build, "_volume", lambda *a, **k: {})
    site_build.build(out)
    yield out
    mp.undo()


def test_the_main_files_exist_and_parse(built):
    for name in ("dashboard", "digest", "qbr", "hindsight", "quality", "meta"):
        assert json.loads((built / f"{name}.json").read_text(encoding="utf-8")) is not None, name
    assert list((built / "accounts").glob("A*.json"))


def test_meta_built_is_the_data_date_not_the_wall_clock(built):
    meta = json.loads((built / "meta.json").read_text(encoding="utf-8"))
    assert meta["built"] == meta["today"] == str(TODAY)


def test_dashboard_lists_every_active_account_and_each_card_has_a_file(built):
    dash = json.loads((built / "dashboard.json").read_text(encoding="utf-8"))
    meta = json.loads((built / "meta.json").read_text(encoding="utf-8"))
    assert len(dash["accounts"]) == meta["active_today"]
    carded = [r["id"] for r in dash["accounts"] if r["card"]]
    assert carded and all((built / "accounts" / f"{aid}.json").exists() for aid in carded)


def test_the_default_output_folder_is_unchanged():
    assert site_build.OUT.parts[-2:] == ("site", "data")


def test_an_alert_shows_the_four_week_drop_that_triggered_it(built):
    # A0863 sat at 0 a week ago too; the alert fires on the 4-week drop, so the card must show it
    card = json.loads((built / "accounts" / "A0863.json").read_text(encoding="utf-8"))
    assert "4 weeks ago 58" in card["slack"]["blocks"][1]["fields"][0]["text"]
