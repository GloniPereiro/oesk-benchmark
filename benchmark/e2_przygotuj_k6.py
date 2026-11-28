#!/usr/bin/env python3
"""
E2 / K6 - przygotowanie 16 rozmów dwuturowych z MT-Bench po polsku.
Zbiór: https://huggingface.co/datasets/lightblue/mt_bench_polish (licencja Apache 2.0)
  80 pytań MT-Bench (Zheng i in. 2023, arXiv:2306.05685) przetłumaczonych przez GPT-4o
  i poprawionych przez rodzimą użytkowniczkę języka polskiego. Każde pytanie ma dwie tury:
  polecenie i polecenie dodatkowe, które odwołuje się do pierwszej odpowiedzi modelu.

Wybór (plan-projektu.md, K6):
  - kategorie „czatowe”: writing (pisanie), roleplay (odgrywanie ról), humanities (humanistyka),
    reasoning (rozumowanie); po 4 pytania na kategorię, losowane ze stałym seedem (42).
  - pozostałe kategorie MT-Bench pomijamy: math, extraction i stem pokrywają się z K2, K3 i K1,
    a coding jest poza zakresem projektu.
  - odpowiedzi wzorcowe zbioru (references, są w rozumowaniu) trafiają do oceny: oceniający
    widzi je przy porównaniu, tak jak sędzia w MT-Bench.

Zapis:
  data/e2/k6.jsonl       - zadania z treścią (w repozytorium: licencja Apache 2.0 na to pozwala)
  data/e2/k6_wybor.json  - identyfikatory, skróty SHA-1, rewizja zbioru, rozkład kategorii
  data/mt_bench_polish/  - kopia całego zbioru (pobierana raz, poza repozytorium)

Uruchomienie (aktywne .venv, folder oesk):
    python benchmark/e2_przygotuj_k6.py
    python benchmark/e2_przygotuj_k6.py --z-pliku pobrany.parquet   # gdy pobieranie nie działa
"""

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

import requests

REPO = "lightblue/mt_bench_polish"
URL_WIERSZE = ("https://datasets-server.huggingface.co/rows?dataset=lightblue%2Fmt_bench_polish"
               "&config=default&split=train&offset={offset}&length=100")
URL_PARQUET = f"https://huggingface.co/datasets/{REPO}/resolve/main/data/train-00000-of-00001.parquet"
URL_INFO = f"https://huggingface.co/api/datasets/{REPO}"

KATALOG = Path(__file__).resolve().parent.parent / "data"
CACHE = KATALOG / "mt_bench_polish"
PLIK_CACHE = CACHE / "pytania.jsonl"
WYJSCIE = KATALOG / "e2"

SEED = 42
NA_KATEGORIE = 4
# Kolejność ma znaczenie dla losowania (jeden generator dla wszystkich kategorii po kolei).
KATEGORIE = {"writing": "pisanie", "roleplay": "odgrywanie ról", "humanities": "humanistyka",
             "reasoning": "rozumowanie"}


# ---------------------------------------------------------------------------
# Pobieranie i wczytanie
# ---------------------------------------------------------------------------
def na_liste(v):
    """turns/references z parquet to tablice numpy, z JSON - listy; None -> []."""
    if v is None:
        return []
    return [str(x) for x in list(v)]


def normalizuj_rekord(r: dict) -> dict:
    return {"question_id": int(r["question_id"]), "category": str(r["category"]),
            "turns": na_liste(r.get("turns")), "references": na_liste(r.get("references"))}


def pobierz_wiersze_json() -> list:
    """Interfejs datasets-server zwraca JSON (bez pyarrow)."""
    rekordy, offset = [], 0
    while True:
        r = requests.get(URL_WIERSZE.format(offset=offset), timeout=60)
        r.raise_for_status()
        dane = r.json()
        wiersze = dane.get("rows", [])
        for w in wiersze:
            if w.get("truncated_cells"):
                raise ValueError(f"datasets-server uciął komórki {w['truncated_cells']} w wierszu {w['row_idx']}")
            rekordy.append(w["row"])
        offset += len(wiersze)
        if not wiersze or offset >= dane.get("num_rows_total", 0):
            return rekordy


def pobierz_parquet(cel: Path) -> list:
    with requests.get(URL_PARQUET, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(cel, "wb") as f:
            for kawalek in r.iter_content(1 << 20):
                f.write(kawalek)
    return wczytaj_plik(cel)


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
        return dane if isinstance(dane, list) else dane.get("rows", [dane])
    except json.JSONDecodeError:  # JSON Lines
        return [json.loads(l) for l in tekst.splitlines() if l.strip()]


def rewizja_zbioru():
    """Skrót commita zbioru na Hugging Face (do odtworzenia). None, gdy API nie odpowiada."""
    try:
        r = requests.get(URL_INFO, timeout=30)
        r.raise_for_status()
        return r.json().get("sha")
    except (requests.RequestException, ValueError):
        return None


def wczytaj_zbior(z_pliku):
    if z_pliku:
        return [normalizuj_rekord(r) for r in wczytaj_plik(Path(z_pliku))], None
    if PLIK_CACHE.exists():
        print(f"Używam pobranej kopii: {PLIK_CACHE}")
        meta = json.loads((CACHE / "zrodlo.json").read_text(encoding="utf-8")) if (CACHE / "zrodlo.json").exists() else {}
        return [json.loads(l) for l in PLIK_CACHE.read_text(encoding="utf-8").splitlines() if l.strip()], meta.get("rewizja")
    CACHE.mkdir(parents=True, exist_ok=True)
    print(f"Pobieram {REPO} ...")
    try:
        surowe, sposob = pobierz_wiersze_json(), "datasets-server (JSON)"
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"  datasets-server nie zadziałał ({e}); pobieram plik parquet.")
        surowe, sposob = pobierz_parquet(CACHE / "train.parquet"), "parquet"
    rekordy = [normalizuj_rekord(r) for r in surowe]
    rekordy.sort(key=lambda r: r["question_id"])
    rewizja = rewizja_zbioru()
    PLIK_CACHE.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rekordy), encoding="utf-8")
    (CACHE / "zrodlo.json").write_text(json.dumps({"zbior": REPO, "rewizja": rewizja, "sposob": sposob,
                                                   "liczba": len(rekordy)}, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    print(f"  {len(rekordy)} pytań ({sposob}), rewizja {rewizja or 'nieznana'}")
    return rekordy, rewizja


# ---------------------------------------------------------------------------
def sha1(tekst: str) -> str:
    return hashlib.sha1(tekst.encode("utf-8")).hexdigest()


def main():
    parser = argparse.ArgumentParser(description="Przygotowanie zadań K6 (MT-Bench PL)")
    parser.add_argument("--z-pliku", help="ręcznie pobrany plik zbioru (parquet/json/jsonl)")
    args = parser.parse_args()

    rekordy, rewizja = wczytaj_zbior(args.z_pliku)
    if not rekordy:
        sys.exit("Zbiór jest pusty.")
    rozklad = Counter(r["category"] for r in rekordy)
    print(f"Wczytano {len(rekordy)} pytań. Kategorie: {dict(sorted(rozklad.items()))}")
    brak = [k for k in KATEGORIE if k not in rozklad]
    if brak:
        sys.exit(f"W zbiorze nie ma kategorii {brak}. Pierwszy rekord:\n"
                 + json.dumps(rekordy[0], ensure_ascii=False, indent=2)[:1500])

    wadliwe = [r["question_id"] for r in rekordy
               if r["category"] in KATEGORIE and (len(r["turns"]) != 2 or not all(t.strip() for t in r["turns"]))]
    if wadliwe:
        print(f"UWAGA: pytania bez dokładnie dwóch niepustych tur (pominięte): {wadliwe}")

    los = random.Random(SEED)
    wybrane = []
    for kat in KATEGORIE:
        kandydaci = sorted((r for r in rekordy if r["category"] == kat and r["question_id"] not in wadliwe),
                           key=lambda r: r["question_id"])
        if len(kandydaci) < NA_KATEGORIE:
            sys.exit(f"Za mało pytań w kategorii {kat}: {len(kandydaci)}")
        wybrane += sorted(los.sample(kandydaci, NA_KATEGORIE), key=lambda r: r["question_id"])

    WYJSCIE.mkdir(parents=True, exist_ok=True)
    wybor = []
    with open(WYJSCIE / "k6.jsonl", "w", encoding="utf-8") as f:
        for i, r in enumerate(wybrane, 1):
            wzorcowe = [t for t in r["references"] if t.strip()]
            zadanie = {"id": f"K6-{i:02d}", "kategoria": "K6", "podkategoria": KATEGORIE[r["category"]],
                       "tury": [t.strip() for t in r["turns"]],
                       "ocena": {"typ": "pary", **({"wzorcowe": wzorcowe} if wzorcowe else {})},
                       "zrodlo": {"zbior": REPO, "question_id": r["question_id"], "category": r["category"]}}
            f.write(json.dumps(zadanie, ensure_ascii=False) + "\n")
            wybor.append({"id": zadanie["id"], "question_id": r["question_id"], "category": r["category"],
                          "wzorcowe": len(wzorcowe),
                          "sha1_tur": sha1(json.dumps(zadanie["tury"], ensure_ascii=False))})
    (WYJSCIE / "k6_wybor.json").write_text(json.dumps(
        {"zbior": REPO, "rewizja": rewizja, "licencja": "apache-2.0", "seed": SEED, "na_kategorie": NA_KATEGORIE,
         "kategorie": KATEGORIE, "rozklad_zbioru": dict(sorted(rozklad.items())), "pytania": wybor},
        ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nZapisano {len(wybrane)} rozmów: {WYJSCIE / 'k6.jsonl'}")
    for w in wybor:
        print(f"  {w['id']}  MT-Bench {w['question_id']:3}  {KATEGORIE[w['category']]:15}"
              f"{'  (wzorzec)' if w['wzorcowe'] else ''}")
    print("\nPrzykładowa rozmowa:\n" + "-" * 60)
    z = json.loads((WYJSCIE / "k6.jsonl").read_text(encoding="utf-8").splitlines()[0])
    print(f"Tura 1: {z['tury'][0]}\n\nTura 2: {z['tury'][1]}")


if __name__ == "__main__":
    main()
