from ahr import texts
from ahr.topics import keyword_topics

SLOTS = {"month_idx": 8, "n_emp": 40, "n_less": 10, "day": 3, "ticket": "#40001", "pct": 9, "module": "ppk",
         "amount": 12300}


def test_month_cases():
    assert texts.fill("Lista płac za {month_nom}", SLOTS, "pl") == "Lista płac za wrzesień"
    assert texts.fill("od początku {month_nom}", SLOTS, "pl") == "od początku września"
    assert texts.fill("W {month_loc} był błąd", SLOTS, "pl") == "We wrześniu był błąd"
    assert texts.fill("in {month_nom}", SLOTS, "en") == "in September"


def test_amount_format():
    assert texts.fill("{amount} zł", SLOTS, "pl") == "12 300 zł"


def test_keyword_tagger_falls_for_a_trap():
    # a routine bank export is not a data export, but the keyword rules cannot tell (that is the baseline)
    assert "export" in keyword_topics("Jak zrobić eksport przelewów do banku?")


def test_signature_is_not_tagged():
    assert keyword_topics("Dzień dobry,\n\nDziękuję.\n\nPozdrawiam,\nAnna Nowak\nWłaściciel") == ["praise"]
