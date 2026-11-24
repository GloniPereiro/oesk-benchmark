#!/usr/bin/env python3
"""
E2 / K1 - przygotowanie 50 pytań ABCD z benchmarku LLMzSzŁ (Jassem i in. 2025, arXiv:2501.02266).
Zbiór: https://huggingface.co/datasets/amu-cai/llmzszl-dataset (pytania z egzaminów CKE).

Co robi:
  1. Pobiera pliki zbioru z Hugging Face do data/llmzszl/ (tylko za pierwszym razem).
  2. Odrzuca pytania nienadające się do testu tekstowego (odwołania do rysunków, wykresów,
     tabel; inna liczba odpowiedzi niż 4; puste odpowiedzi).
  3. Losuje 50 pytań ze stałym seedem (42) i zapisuje:
       data/e2/k1.jsonl        - zadania z treścią (NIE trafia do repozytorium: README zbioru
                                 nie podaje licencji, więc nie redystrybuujemy pytań)
       data/e2/k1_wybor.json   - identyfikatory i skróty SHA-1 wylosowanych pytań (w repozytorium),
                                 żeby każdy mógł sprawdzić, że odtworzył ten sam zestaw.

Uruchomienie (aktywne .venv, folder oesk):
    python benchmark/e2_przygotuj_k1.py
    python benchmark/e2_przygotuj_k1.py --z-pliku pobrany.json   # gdy pobieranie nie działa
"""

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import requests

REPO = "amu-cai/llmzszl-dataset"
API_LISTA = f"https://huggingface.co/api/datasets/{REPO}/tree/main?recursive=1"
URL_PLIKU = f"https://huggingface.co/datasets/{REPO}/resolve/main/{{}}"

KATALOG = Path(__file__).resolve().parent.parent / "data"
CACHE = KATALOG / "llmzszl"
WYJSCIE = KATALOG / "e2"

LICZBA_PYTAN = 50
SEED = 42
LITERY = "ABCD"

# Pytania odwołujące się do materiału, którego model nie widzi.
ODWOLANIA_WIZUALNE = re.compile(
    r"rysun|wykres|schemat|ilustracj|fotografi|zdję|tabel|map[aieęy]\b|obraz|diagram|na rys\.",
    re.IGNORECASE)

KLUCZE_PYTANIA = ["question", "pytanie", "prompt", "query", "text"]
KLUCZE_ODPOWIEDZI = ["answers", "choices", "options", "odpowiedzi"]
KLUCZE_POPRAWNEJ = ["correct_answer_index", "correct_answer", "answer_index", "answer", "label",
                    "gold", "correct", "prawidlowa", "poprawna"]

# Pytania wykluczone po przeglądzie wylosowanego zestawu (2026-11-24): odwołują się do rysunku
# lub mapy, a filtr ODWOLANIA_WIZUALNE ich nie wychwycił. Wykluczenie zamiast ponownego losowania,
# żeby nie zmieniać zestawu po przebiegu; kryterium (brak materiału w pytaniu) nie zależy od
# odpowiedzi modeli. Zadania zostają w pliku, ale nie liczą się do trafności.
WYKLUCZONE_PO_PRZEGLADZIE = {
    "llmzszl-test.jsonl:15936": "pytanie o azymut z punktu B do A wymaga mapy, której nie ma w treści",
    "llmzszl-test.jsonl:14760": "„przedstawiony symbol graficzny” - brak rysunku symbolu",
}

SZABLON = ("Przykładowe pytanie egzaminacyjne, test jednokrotnego wyboru.\n\n"
           "{pytanie}\n\n{odpowiedzi}\n\n"
           "Odpowiedz wyłącznie jedną literą: A, B, C lub D.")


# ---------------------------------------------------------------------------
# Pobieranie i wczytanie
# ---------------------------------------------------------------------------
def pobierz():
    CACHE.mkdir(parents=True, exist_ok=True)
    pliki = sorted(CACHE.glob("**/*.json*")) + sorted(CACHE.glob("**/*.parquet"))
    if pliki:
        print(f"Używam pobranych plików z {CACHE} ({len(pliki)}).")
        return pliki
    print(f"Pobieram listę plików {REPO} ...")
    lista = requests.get(API_LISTA, timeout=60)
    lista.raise_for_status()
    do_pobrania = [p for p in lista.json() if p.get("type") == "file"
                   and p["path"].endswith((".json", ".jsonl", ".parquet")) and "README" not in p["path"]]
    if not do_pobrania:
        sys.exit(f"Nie znaleziono plików danych w repozytorium. Lista: {[p['path'] for p in lista.json()]}")
    for p in do_pobrania:
        cel = CACHE / p["path"]
        cel.parent.mkdir(parents=True, exist_ok=True)
        print(f"  {p['path']} ({p.get('size', 0) / 1e6:.1f} MB)")
        with requests.get(URL_PLIKU.format(p["path"]), stream=True, timeout=300) as r:
            r.raise_for_status()
            with open(cel, "wb") as f:
                for kawalek in r.iter_content(1 << 20):
                    f.write(kawalek)
    return sorted(CACHE.glob("**/*.json*")) + sorted(CACHE.glob("**/*.parquet"))


def wczytaj_plik(sciezka: Path) -> list:
    if sciezka.suffix == ".parquet":
        try:
            import pandas as pd
            return pd.read_parquet(sciezka).to_dict("records")
        except ImportError:
            sys.exit("Plik parquet wymaga pyarrow: pip install pyarrow")
    tekst = sciezka.read_text(encoding="utf-8")
    try:
        dane = json.loads(tekst)
    except json.JSONDecodeError:  # JSON Lines
        return [json.loads(l) for l in tekst.splitlines() if l.strip()]
    if isinstance(dane, list):
        return dane
    if isinstance(dane, dict):
        for k in ("data", "rows", "questions", "test"):
            if isinstance(dane.get(k), list):
                return dane[k]
        if dane and all(isinstance(v, list) for v in dane.values()):  # format kolumnowy
            klucze = list(dane)
            return [dict(zip(klucze, w)) for w in zip(*dane.values())]
        return [dane]
    return []


# ---------------------------------------------------------------------------
# Rozpoznanie formatu rekordu
# ---------------------------------------------------------------------------
def pierwszy_klucz(rekord, kandydaci):
    for k in kandydaci:
        if k in rekord:
            return k
    return None


def odpowiedzi_rekordu(rekord, klucz_odp):
    if klucz_odp:
        odp = rekord[klucz_odp]
        if isinstance(odp, dict):  # {"A": ..., "B": ...}
            odp = [odp.get(l) for l in LITERY]
        return list(odp) if odp is not None else []
    for wzor in ("{}", "answer_{}", "odpowiedz_{}"):  # osobne kolumny A, B, C, D
        if all(wzor.format(l) in rekord or wzor.format(l.lower()) in rekord for l in LITERY):
            return [rekord.get(wzor.format(l), rekord.get(wzor.format(l.lower()))) for l in LITERY]
    return []


def poprawna_litera(wartosc, odpowiedzi, indeks_od_1):
    if isinstance(wartosc, bool) or wartosc is None:
        return None
    if isinstance(wartosc, (int, float)) or (isinstance(wartosc, str) and wartosc.strip().isdigit()):
        i = int(wartosc) - (1 if indeks_od_1 else 0)
        return LITERY[i] if 0 <= i < 4 else None
    w = str(wartosc).strip()
    if w.upper().rstrip(".)") in LITERY and len(w.rstrip(".)")) == 1:
        return w.upper().rstrip(".)")
    for i, o in enumerate(odpowiedzi):  # poprawna podana jako treść odpowiedzi
        if str(o).strip() == w:
            return LITERY[i]
    return None


def opisz_rekord(rekord):
    return {k: (str(v)[:80] + "…" if len(str(v)) > 80 else v) for k, v in rekord.items()}


def main():
    parser = argparse.ArgumentParser(description="Przygotowanie zadań K1 (LLMzSzŁ)")
    parser.add_argument("--z-pliku", help="ręcznie pobrany plik zbioru (json/jsonl/parquet)")
    args = parser.parse_args()

    pliki = [Path(args.z_pliku)] if args.z_pliku else pobierz()
    rekordy = []
    for p in pliki:
        for i, r in enumerate(wczytaj_plik(p)):
            rekordy.append((f"{p.name}:{i}", r))
    if not rekordy:
        sys.exit("Zbiór jest pusty.")
    print(f"Wczytano {len(rekordy)} rekordów.")

    przyklad = rekordy[0][1]
    k_pyt = pierwszy_klucz(przyklad, KLUCZE_PYTANIA)
    k_odp = pierwszy_klucz(przyklad, KLUCZE_ODPOWIEDZI)
    k_pop = pierwszy_klucz(przyklad, KLUCZE_POPRAWNEJ)
    print(f"Rozpoznane pola: pytanie='{k_pyt}', odpowiedzi='{k_odp}', poprawna='{k_pop}'")
    if not k_pyt or not k_pop or not odpowiedzi_rekordu(przyklad, k_odp):
        print("\nNie rozpoznano formatu. Pierwszy rekord:")
        print(json.dumps(opisz_rekord(przyklad), ensure_ascii=False, indent=2, default=str))
        sys.exit("Wklej powyższy rekord Claude'owi, żeby dopasować skrypt do formatu zbioru.")

    # Indeksowanie poprawnej odpowiedzi od 0 czy od 1? Rozstrzyga zakres wartości w całym zbiorze.
    wartosci = [r.get(k_pop) for _, r in rekordy]
    liczbowe = [int(v) for v in wartosci if isinstance(v, int) and not isinstance(v, bool)]
    indeks_od_1 = bool(liczbowe) and min(liczbowe) >= 1 and max(liczbowe) == 4
    if liczbowe:
        print(f"Poprawna odpowiedź jako liczba {min(liczbowe)}–{max(liczbowe)} "
              f"-> indeks od {'1' if indeks_od_1 else '0'}")

    kolumny_odp = {w.format(l) for w in ("{}", "answer_{}", "odpowiedz_{}") for l in LITERY + LITERY.lower()}
    pola_meta = [k for k in przyklad if k not in (k_pyt, k_odp, k_pop) and k not in kolumny_odp
                 and not isinstance(przyklad[k], (list, dict))]
    kandydaci, odrzucone = [], Counter()
    for rid, r in rekordy:
        pytanie = str(r.get(k_pyt) or "").strip()
        odpowiedzi = [str(o).strip() if o is not None else "" for o in odpowiedzi_rekordu(r, k_odp)]
        litera = poprawna_litera(r.get(k_pop), odpowiedzi, indeks_od_1)
        if len(odpowiedzi) != 4 or not all(odpowiedzi):
            odrzucone["nie 4 odpowiedzi"] += 1
        elif not pytanie or litera is None:
            odrzucone["brak pytania lub poprawnej"] += 1
        elif ODWOLANIA_WIZUALNE.search(pytanie):
            odrzucone["odwołanie do rysunku/tabeli"] += 1
        elif len(pytanie) + sum(map(len, odpowiedzi)) > 2500:
            odrzucone["za długie"] += 1
        else:
            kandydaci.append({"rid": str(r.get("id", rid)), "pytanie": pytanie, "odpowiedzi": odpowiedzi,
                              "poprawna": litera, "meta": {k: r.get(k) for k in pola_meta}})
    print(f"Kandydaci: {len(kandydaci)}, odrzucone: {dict(odrzucone)}")
    if len(kandydaci) < LICZBA_PYTAN:
        sys.exit("Za mało kandydatów.")

    kandydaci.sort(key=lambda k: k["rid"])  # losowanie niezależne od kolejności plików
    wybrane = random.Random(SEED).sample(kandydaci, LICZBA_PYTAN)

    WYJSCIE.mkdir(parents=True, exist_ok=True)
    wybor = []
    with open(WYJSCIE / "k1.jsonl", "w", encoding="utf-8") as f:
        for i, k in enumerate(wybrane, 1):
            tekst_odp = "\n".join(f"{l}. {o}" for l, o in zip(LITERY, k["odpowiedzi"]))
            zadanie = {"id": f"K1-{i:02d}", "kategoria": "K1",
                       "prompt": SZABLON.format(pytanie=k["pytanie"], odpowiedzi=tekst_odp),
                       "ocena": {"typ": "litera", "poprawna": k["poprawna"]},
                       "zrodlo": {"zbior": REPO, "rid": k["rid"], **k["meta"]}}
            if k["rid"] in WYKLUCZONE_PO_PRZEGLADZIE:
                zadanie["wykluczone"] = WYKLUCZONE_PO_PRZEGLADZIE[k["rid"]]
            f.write(json.dumps(zadanie, ensure_ascii=False, default=str) + "\n")
            wybor.append({"id": zadanie["id"], "rid": k["rid"], "poprawna": k["poprawna"],
                          "wykluczone": zadanie.get("wykluczone"),
                          "sha1_pytania": hashlib.sha1(k["pytanie"].encode("utf-8")).hexdigest(),
                          **{m: k["meta"][m] for m in pola_meta}})
    (WYJSCIE / "k1_wybor.json").write_text(json.dumps(
        {"zbior": REPO, "seed": SEED, "liczba_kandydatow": len(kandydaci), "odrzucone": dict(odrzucone),
         "pytania": wybor}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    print(f"\nZapisano {LICZBA_PYTAN} zadań: {WYJSCIE / 'k1.jsonl'}")
    print("Rozkład poprawnych odpowiedzi:", dict(sorted(Counter(k["poprawna"] for k in wybrane).items())))
    for m in pola_meta:
        rozklad = Counter(str(k["meta"][m]) for k in wybrane)
        if 1 < len(rozklad) <= 20:
            print(f"Rozkład '{m}':", dict(rozklad.most_common()))
    print("\nPrzykładowe zadanie:\n" + "-" * 60)
    print(json.loads((WYJSCIE / "k1.jsonl").read_text(encoding="utf-8").splitlines()[0])["prompt"])


if __name__ == "__main__":
    main()
