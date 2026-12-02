"""Masking personal data of client contacts before any model call and in every log.

Contacts at client companies are people, even in B2B: their names, e-mails and phone numbers are masked;
ID numbers that may appear in tickets (PESEL, NIP, bank account) too. Names are matched from the
account's contact list (what the CRM knows), also in their Polish case forms ("Sylwia Malinowska" ->
"Panią Sylwią Malinowską"), and, as a fallback, a common Polish first name in any case form followed by a
capitalised word. It is pattern matching, not a model: a name mentioned alone in an unusual form can slip
through.
"""

from __future__ import annotations

import re

FIRST_NAMES = {
    "Anna", "Katarzyna", "Małgorzata", "Agnieszka", "Barbara", "Ewa", "Magdalena", "Joanna", "Monika", "Aleksandra",
    "Natalia", "Karolina", "Justyna", "Dorota", "Beata", "Iwona", "Marta", "Paulina", "Sylwia", "Renata", "Izabela",
    "Edyta", "Patrycja", "Weronika", "Zofia", "Maria", "Ania", "Kasia", "Gosia", "Ola", "Piotr", "Krzysztof", "Tomasz",
    "Paweł", "Michał", "Marcin", "Jakub", "Adam", "Łukasz", "Grzegorz", "Mateusz", "Rafał", "Dariusz", "Marek",
    "Bartosz", "Wojciech", "Jan", "Andrzej", "Kamil", "Robert",
}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\d)(\+?48[\s-]?)?\d{3}[\s-]?\d{3}[\s-]?\d{3}(?!\d)(?!\s?(zł|PLN|złotych|EUR))")
_PESEL = re.compile(r"(?<!\d)\d{11}(?!\d)")
_NIP = re.compile(r"(?<!\d)\d{3}-?\d{3}-?\d{2}-?\d{2}(?!\d)")
_IBAN = re.compile(r"\bPL\s?\d{2}(\s?\d{4}){6}\b")
_W = "[a-ząćęłńóśźż]"
_UP = "[A-ZĄĆĘŁŃÓŚŹŻ]"


def _stem(word: str) -> str:
    """The part of a Polish name that stays the same in every case: Malinowska -> Malinowsk, Sylwia -> Sylwi."""
    return word[:-1] if len(word) > 3 and word[-1] in "aeiouy" else word


_NAME = re.compile(r"\b(" + "|".join(re.escape(_stem(n)) for n in sorted(FIRST_NAMES, key=len, reverse=True))
                   + _W + r"{0,3})\s+" + _UP + _W + "+")
_HONORIFIC = r"(?:Pan|Pani|Panią|Panem|Panu|Pana|Panie)"


def _contact_patterns(name: str) -> list[re.Pattern]:
    parts = name.split()
    if len(parts) < 2:
        return [re.compile(r"\b" + re.escape(_stem(name)) + _W + r"{0,4}\b")]
    first, last = _stem(parts[0]), _stem(parts[-1])
    pats = [re.compile(r"\b" + re.escape(first) + _W + r"{0,4}\s+" + re.escape(last) + _W + r"{0,4}\b"),
            re.compile(r"\b" + _HONORIFIC + r"\s+" + re.escape(last) + _W + r"{0,4}\b")]
    if len(last) >= 5:                                  # the surname alone, when it is distinctive enough
        pats.append(re.compile(r"\b" + re.escape(last) + _W + r"{0,4}\b"))
    # the first name alone in any case form (Ewa -> Ewy, Ewie, Ewą): stem without the last vowel
    short = parts[0][:-1] if parts[0][-1] in "aeiouy" else parts[0]
    if len(short) >= 2:
        pats.append(re.compile(r"\b" + re.escape(short) + _W + r"{0,3}\b"))
    return pats


def mask(text: str, names: list[str] | tuple = ()) -> str:
    if not text:
        return text
    for n in sorted(names, key=len, reverse=True):
        if n:
            text = text.replace(n, "[CONTACT]")
            for p in _contact_patterns(n):
                text = p.sub("[CONTACT]", text)
    text = _EMAIL.sub("[EMAIL]", text)
    text = _IBAN.sub("[IBAN]", text)
    text = _PESEL.sub("[ID-NUMBER]", text)
    text = _PHONE.sub("[PHONE]", text)
    text = _NIP.sub("[ID-NUMBER]", text)
    text = _NAME.sub("[CONTACT]", text)
    return text


def has_personal_data(text: str) -> bool:
    return bool(_EMAIL.search(text) or _PHONE.search(text) or _PESEL.search(text) or _NAME.search(text))
