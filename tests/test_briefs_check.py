from ahr.briefs import check, numbers_in

FX = {
    "as_of": "2026-06-01",
    "account": {"id": "A0001", "arr_pln": 14400, "employees_on_payroll": 84},
    "score": {"id": "score", "health": 41.5, "reasons": [{"label": "Payroll runs", "points_lost": 10.0,
              "fact": "2 of the last 3 payroll runs had problems", "sources": ["payroll:2026-04"]}]},
    "tickets": [{"id": "#40100",
                 "text": "Błędne nadgodziny. Dodatek za nadgodziny nie został doliczony części pracowników.",
                 "reminders": []}],
    "messages": [{"id": "M00010", "text": "Dostaliśmy ofertę od innego dostawcy na przyszły rok."}],
    "payroll runs": [{"id": "payroll:2026-04"}],
    "late invoices": [],
    "contacts": [{"id": "A0001-C1"}],
}


def brief(**over):
    b = {"headline": "Health 41.5: payroll problems in 2 of the last 3 runs.",
         "situation": [{"text": "2 of the last 3 payroll runs had problems.", "sources": ["payroll:2026-04"]}],
         "client_words": [{"source": "M00010", "quote": "Dostaliśmy ofertę od innego dostawcy",
                           "meaning": "They got an offer from another provider.", "why_it_matters": "Renewal risk."}],
         "questions_for_the_call": ["What happened with the April payroll?"],
         "playbook_note": "Payroll problems come first.", "avoid": ["Do not discuss price first."]}
    b.update(over)
    return b


def test_clean_brief_passes():
    r = check(brief(), FX)
    assert r["passed"], r


def test_invented_number_is_caught():
    r = check(brief(headline="Health 41.5: 5 payroll runs failed."), FX)
    assert r["numbers_missing"] == ["5"] and not r["passed"]


def test_changed_quote_is_caught():
    b = brief(client_words=[{"source": "M00010", "quote": "Dostaliśmy tańszą ofertę od innego dostawcy",
                             "meaning": "", "why_it_matters": ""}])
    assert not check(b, FX)["passed"]


def test_unknown_source_is_caught():
    b = brief(situation=[{"text": "A ticket was escalated.", "sources": ["#77777"]}])
    assert check(b, FX)["unknown_sources"] == ["#77777"]


def test_emotion_words_are_caught():
    assert check(brief(headline="The client is frustrated with payroll."), FX)["emotion_words"] == ["frustrated"]


def test_numbers_ignore_ids():
    assert numbers_in("Ticket #40100 and M00010 on 2026-04-03: 12 300 PLN") == ["2026-04-03", "12300"]


def test_month_periods_are_one_number():
    assert numbers_in("The 2026-05 payroll run and 2026-05-15") == ["2026-05", "2026-05-15"]


def test_internal_field_names_are_caught():
    r = check(brief(headline="Health 41.5, chance_of_notice_90d_pct rising; e-mail from hr_lead."), FX)
    assert r["code_words"] == ["chance_of_notice_90d_pct", "hr_lead"] and not r["passed"]
