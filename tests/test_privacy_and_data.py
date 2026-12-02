import gzip
import json
import re

from ahr import TRUTH_DIR, WORLD_DIR
from ahr.generator import pesel_valid
from ahr.privacy import has_personal_data, mask


def test_mask_contact_data():
    text = "Pozdrawiam,\nAnna Kowalska\nKierownik ds. kadr i płac\ntel. +48 999 123 456\nanna.kowalska@velanex.example"
    out = mask(text, ["Anna Kowalska"])
    assert "Anna" not in out and "999" not in out and "@" not in out
    assert not has_personal_data(out)


def test_mask_polish_case_forms_of_known_contacts():
    names = ["Sylwia Malinowska", "Anna Nowak"]
    out = mask("Rozmawiałam z panią Sylwią Malinowską. Proszę przekazać Annie Nowak dokumenty. "
               "Pani Malinowskiej nie ma. Nie ma Ewy.", names + ["Ewa Lis"])
    assert not any(part in out for part in ("Sylw", "Malinowsk", "Annie", "Nowak", "Ewy"))
    assert mask("Ewidencja czasu pracy.", ["Ewa Lis"]) == "Ewidencja czasu pracy."


def test_amounts_are_not_masked_as_phones():
    assert mask("Faktura na 123 456 789 zł.") == "Faktura na 123 456 789 zł."


def test_mask_id_numbers():
    out = mask("Dotyczy pracownika o numerze PESEL 85010212346, konto PL61 1090 1014 0000 0712 1981 2874")
    assert "85010212346" not in out and "PL61" not in out


def test_every_pesel_in_the_data_is_invalid():
    """Test data must never contain a number that passes the PESEL check digit."""
    with gzip.open(WORLD_DIR / "tickets.jsonl.gz", "rt", encoding="utf-8") as fh:
        found = [n for line in fh for n in re.findall(r"PESEL (\d{11})", line)]
    assert found, "expected some fake PESEL numbers in tickets"
    assert not any(pesel_valid(n) for n in found)


def test_contacts_use_reserved_domains_and_fake_numbers():
    with gzip.open(WORLD_DIR / "contacts.csv.gz", "rt", encoding="utf-8") as fh:
        rows = fh.read().splitlines()[1:]
    assert all(".example" in r and "+48 999 " in r for r in rows)


def test_truth_is_separate_from_the_world():
    assert (TRUTH_DIR / "accounts.jsonl.gz").exists()
    with gzip.open(WORLD_DIR / "accounts.csv.gz", "rt", encoding="utf-8") as fh:
        header = fh.readline()
    for word in ("story", "fate", "notice", "onset"):
        assert word not in header


def test_manifest_lists_every_table():
    m = json.loads((WORLD_DIR / "MANIFEST.json").read_text())
    assert len(m["sha256"]) == 12
