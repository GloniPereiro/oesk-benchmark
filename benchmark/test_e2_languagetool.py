#!/usr/bin/env python3
"""Testy przygotowania tekstu i klasyfikacji dopasowań w e2_languagetool.py (bez LanguageTool).
Uruchomienie: python benchmark/test_e2_languagetool.py"""

from e2_languagetool import (fragment_utf16, grupa, liczba_slow, policz_bledy, przygotuj_tekst, slowa_polecen,
                             wczytaj_slownik, wyjatek_pisowni, zadania_wykluczone_k4)


def dop(regula="MORFOLOGIK_RULE_PL_PL", kategoria="TYPOS", typ="misspelling", fragment="x"):
    return {"regula": regula, "kategoria": kategoria, "typ": typ, "fragment": fragment}


PRZYGOTOWANIE = [
    # (wejście, oczekiwane wyjście)
    ("**Temat:** Przerwa serwisowa", "Temat: Przerwa serwisowa"),
    ("## Nagłówek\nTekst akapitu.", "Nagłówek\n\nTekst akapitu."),
    ("- pierwszy punkt\n- drugi punkt", "pierwszy punkt\n\ndrugi punkt"),
    ("1. Krok pierwszy\n2) Krok drugi", "Krok pierwszy\n\nKrok drugi"),
    ("Wpisz `ping 192.168.1.1` w terminalu.", "Wpisz w terminalu."),
    ("Przed\n```json\n{\"a\": 1}\n```\nPo", "Przed\n\nPo"),
    ("Wynik: $\\frac{1}{2}$ oraz \\boxed{południe}.", "Wynik: oraz południe."),
    ("| Kodek | Pasmo |\n|---|---|\n| H.265 | mniejsze |", "Kodek\n\nPasmo\n\nH.265\n\nmniejsze"),
    ("> cytat w bloku", "cytat w bloku"),
    ("To jest *ważne* i 2*3=6.", "To jest ważne i 2*3=6."),
    ("Zobacz https://example.com/a?b=1 teraz.", "Zobacz teraz."),
    ("---\n***\n\n", ""),
    ("Nie jest to „plaża i słońce\" (np. „on”).", 'Nie jest to "plaża i słońce" (np. "on").'),
    ("«cytat» i “cytat”", '"cytat" i "cytat"'),
    ("", ""),
]


def test_przygotowanie():
    for wejscie, oczekiwane in PRZYGOTOWANIE:
        wynik = przygotuj_tekst(wejscie)
        assert wynik == oczekiwane, f"{wejscie!r}: {wynik!r} != {oczekiwane!r}"


def test_slowa():
    assert liczba_slow("Kamera VLAN-u ma 4 Mpx i PoE.") == 6  # liczby nie są słowami
    assert liczba_slow("firmware'u, bitrate’u") == 2
    assert liczba_slow("") == 0


def test_utf16():
    tekst = "Kamera 📷 nagrywa obraz"  # emoji = 2 jednostki UTF-16
    assert fragment_utf16(tekst, 10, 7) == "nagrywa"


def test_grupy():
    assert grupa(dop()) == "pisownia"
    assert grupa(dop("X", "PUNCTUATION", "typographical")) == "interpunkcja"
    assert grupa(dop("X", "REDUNDANCY", "style")) == "leksyka"
    assert grupa(dop("X", "GRAMMAR", "grammar")) == "gramatyka"
    assert grupa(dop("X", "TYPOGRAPHY", "typographical")) == "pominiete"
    assert grupa(dop("X", "SEMANTICS", "style")) == "pominiete"
    assert grupa(dop("COMMA_PARENTHESIS_WHITESPACE", "PUNCTUATION", "whitespace")) == "pominiete"
    assert grupa(dop("UPPERCASE_SENTENCE_START", "CASING", "typographical")) == "pominiete"
    assert grupa(dop("PL_WORD_REPEAT", "STYLE", "style")) == "pominiete"
    assert grupa(dop("X", "NOWA_KATEGORIA", "grammar")) == "gramatyka"
    assert grupa(dop("X", "NOWA_KATEGORIA", "style")) == "pominiete"


def test_wyjatki_pisowni():
    sl = {"hikvision", "uplinku"}
    assert wyjatek_pisowni(dop(fragment="NVR"), sl) == "skrot"
    assert wyjatek_pisowni(dop("NIETYPOWA_KOMBINACJA_DUZYCH_I_MALYCH_LITER", "CASING", fragment="PoE"), sl) == "skrot"
    assert wyjatek_pisowni(dop(fragment="VLAN-u"), sl) == "skrot"
    assert wyjatek_pisowni(dop(fragment="IPv4"), sl) == "cyfra"
    assert wyjatek_pisowni(dop(fragment="rtsp://kamera"), sl) == "identyfikator"
    assert wyjatek_pisowni(dop(fragment="Hikvision"), sl) == "slownik"
    assert wyjatek_pisowni(dop(fragment="Hikvision"), sl, ze_slownikiem=False) is None
    assert wyjatek_pisowni(dop(fragment="NVR"), sl, automatyczne=False) is None
    assert wyjatek_pisowni(dop(fragment="Wogóle"), sl) is None
    assert wyjatek_pisowni(dop(fragment="Suresh"), sl, slowa_polecenia={"suresh"}) == "z_polecenia"
    assert wyjatek_pisowni(dop(fragment="Suresh"), sl, automatyczne=False, slowa_polecenia={"suresh"}) is None
    # wyjątki dotyczą tylko reguł pisowni słownikowej
    assert wyjatek_pisowni(dop("PL_SIMPLE_REPLACE", "PRAWDOPODOBNE_LITEROWKI", fragment="NVR"), sl) is None


def test_liczenie():
    dopasowania = [dop(fragment="NVR"), dop(fragment="Wogóle"), dop("X", "TYPOGRAPHY", "typographical"),
                   dop("X", "PUNCTUATION", "typographical")]
    licznik, policzone = policz_bledy(dopasowania, set())
    assert licznik["pisownia"] == 1 and licznik["interpunkcja"] == 1 and licznik["pominiete"] == 2
    assert [d["fragment"] for d in policzone] == ["Wogóle", "x"]
    licznik, _ = policz_bledy(dopasowania, set(), automatyczne=False)
    assert licznik["pisownia"] == 2


def test_wykluczone_k4():
    wykl = zadania_wykluczone_k4()
    assert sorted(wykl) == ["K4-03", "K4-06", "K4-09", "K4-10", "K4-12", "K4-16", "K4-20"], sorted(wykl)


def test_polecenia_i_slownik():
    polecenia = slowa_polecen()
    assert len(polecenia) == 20 + 15 + 16
    assert "suresh" in polecenia["K6-13"] or any("suresh" in v for v in polecenia.values())
    slownik = wczytaj_slownik()
    assert all(sekcja in {"nazwy", "terminy", "obce"} for sekcja in slownik.values()), set(slownik.values())


if __name__ == "__main__":
    testy = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for nazwa, f in testy:
        f()
        print(f"OK  {nazwa}")
    print(f"{len(testy)} testów przeszło")
