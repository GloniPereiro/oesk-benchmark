#!/usr/bin/env python3
"""
E2 - Jakość odpowiedzi lokalnych modeli LLM po polsku (projekt OESK).

Zadania: pliki data/e2/k*.jsonl (jeden wiersz = jedno zadanie):
  K1 wiedza ABCD (LLMzSzŁ, przygotowanie: e2_przygotuj_k1.py), K2 rozumowanie (e2_zadania_k2.py),
  K3 praca na danych (generator:
  e2_generuj_k3.py), K4 wykonywanie poleceń (reguły), K6 rozmowy dwuturowe z MT-Bench PL
  (e2_przygotuj_k6.py, ocena ludzka: e2_k6_porownanie.py); kolejne kategorie dochodzą jako kolejne
  pliki - skrypt bierze wszystkie obecne.

Metodyka:
  - temperatura 0, seed 42 i jawne, identyczne parametry próbkowania (OPCJE_BAZOWE, W19),
    więc odpowiedzi są (prawie) deterministyczne: zamiast powtórzeń jest więcej zadań.
  - Q4T (Qwen z myśleniem) ma większy limit tokenów (myślenie wlicza się do num_predict).
    Odpowiedzi ucięte limitem (done_reason=length) są liczone osobno i oceniane jak każde inne.
  - Szybkość nie jest tu badana (to E1), ale czas i liczba tokenów każdej odpowiedzi są zapisywane:
    pokazują koszt jakości, np. ile kosztuje tryb myślenia.
  - Ocena automatyczna w ocena.py; wyniki można ocenić ponownie bez uruchamiania modeli (--ocen).
  - Zadanie z polem "tury" (K6) to rozmowa: każda tura idzie przez /api/chat z całą dotychczasową
    historią, a model dostaje w niej SWOJĄ poprzednią odpowiedź (bez tekstu myślenia), jak w MT-Bench.
    Limit tokenów tury jest zmniejszany, gdy cała rozmowa + limit nie mieszczą się w num_ctx
    (limit_tury), żeby Ollama nie musiała ciąć kontekstu w trakcie rozmowy (W13).

Uruchomienie (aktywne .venv, folder oesk, Ollama działa w tle):
    python benchmark/test_ocena.py               # testy oceny (sekundy)
    python benchmark/e2_jakosc.py --test         # szybki test: 3 zadania z kategorii, Q4 i B4
    python benchmark/e2_jakosc.py --opis "praca, biurko"                  # pełny przebieg
    python benchmark/e2_jakosc.py --wznow results/e2_<data>_odpowiedzi.jsonl   # dokończenie przerwanego
    python benchmark/e2_jakosc.py --ocen results/e2_<data>_odpowiedzi.jsonl    # tylko ponowna ocena

Wyniki (folder results/):
    e2_<data>_odpowiedzi.jsonl  - pełne odpowiedzi, myślenie i ocena (zapisywane na bieżąco)
    e2_<data>_wyniki.csv        - jeden wiersz = jedna odpowiedź
    e2_<data>_podsumowanie.csv  - trafność w kategoriach z 95% CI (Wilson)
    e2_<data>_meta.json         - wersje, ustawienia, skróty plików zadań, błędy
"""

import argparse
import csv
import hashlib
import json
import math
import random
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import requests

from ocena import OCENIAJACE, ocen
from wspolne import (KONFIGURACJE, OPCJE_BAZOWE, BladGenerowania, kontrola_zasilania, metadane_bazowe,
                     na_tps, sprawdz_venv, udzial_gpu, wyladuj_wszystkie, zapytanie_czat_strumien,
                     zapytanie_strumien)

KONFIGURACJE_E2 = ["Q4", "Q4T", "Q8", "B4", "B8"]
NUM_PREDICT = 1024          # odpowiedzi bez myślenia w K1-K4 i K6 (K5: NUM_PREDICT_KATEGORII)
NUM_PREDICT_MYSLENIE = 3072  # myślenie + odpowiedź; prompt K1/K4 < 1000 tok, więc mieści się w num_ctx 4096
# Limit dla kategorii z długimi odpowiedziami otwartymi (W25): przy 1024 tokenach 13 z 15 odpowiedzi
# Qwena bez myślenia w K5 było uciętych, więc wynik mierzyłby limit, a nie wiedzę. W K5 wszystkie
# konfiguracje mają ten sam limit 3072 (u Q4T, jak w K1-K4, mieści myślenie i odpowiedź).
NUM_PREDICT_KATEGORII = {"K5": 3072}
SEED_KOLEJNOSCI = 42
# Rozmowy (K6): szacowanie długości kontekstu przed turą. Odpowiedzi modelu liczone dokładnie
# (fragmenty strumienia ≈ tokeny), nowe polecenie szacowane zawyżająco (2,5 znaku na token;
# polski tekst w tokenizerach Qwena i Bielika to ok. 3-4 znaki na token).
ZNAKI_NA_TOKEN = 2.5
NARZUT_WIADOMOSCI = 16   # znaczniki szablonu czatu na jedną wiadomość
ZAPAS_KONTEKSTU = 64
MIN_NUM_PREDICT = 256

KORZEN = Path(__file__).resolve().parent.parent
KATALOG_ZADAN = KORZEN / "data" / "e2"
KATALOG_WYNIKOW = KORZEN / "results"


# ---------------------------------------------------------------------------
# Zadania
# ---------------------------------------------------------------------------
def sha1(tekst: str) -> str:
    return hashlib.sha1(tekst.encode("utf-8")).hexdigest()


def wczytaj_zadania(kategorie=None):
    """Zwraca (lista_zadań, {plik: sha1}). Każde zadanie dostaje skrót swojej definicji,
    żeby przy ponownej ocenie wykryć, że zadanie zmieniło się od czasu przebiegu."""
    zadania, skroty = [], {}
    for plik in sorted(KATALOG_ZADAN.glob("k*.jsonl")):
        kat = plik.stem.upper()
        if kategorie and kat not in kategorie:
            continue
        tekst = plik.read_text(encoding="utf-8")
        skroty[plik.name] = sha1(tekst)
        for linia in tekst.splitlines():
            if linia.strip():
                z = json.loads(linia)
                # Dla K1-K4 skrót identyczny jak wcześniej (klucze "prompt" i "ocena"); K6 ma "tury".
                z["sha1_zadania"] = sha1(json.dumps({k: z[k] for k in ("prompt", "tury", "ocena") if k in z},
                                                    ensure_ascii=False, sort_keys=True))
                zadania.append(z)
    return zadania, skroty


def ocena_bledu(zadanie):
    """Błąd generowania: w ocenie automatycznej (K1-K4) odpowiedź błędna, w kategoriach ocenianych
    przez człowieka (K5, K6) brak oceny - takie odpowiedzi trzeba powtórzyć (--wznow)."""
    return {"poprawna": False if zadanie["ocena"]["typ"] in OCENIAJACE else None, "uwaga": "błąd"}


def opcje_dla(kid, kategoria=None):
    if KONFIGURACJE[kid]["think"]:
        return {**OPCJE_BAZOWE, "num_predict": NUM_PREDICT_MYSLENIE}
    return {**OPCJE_BAZOWE, "num_predict": NUM_PREDICT_KATEGORII.get(kategoria, NUM_PREDICT)}


# ---------------------------------------------------------------------------
# Statystyka
# ---------------------------------------------------------------------------
def wilson(k, n, z=1.96):
    """95% przedział ufności dla proporcji (Wilson). Przy małym n i wynikach bliskich 0 lub 100%
    jest poprawniejszy niż przybliżenie normalne."""
    if n == 0:
        return None, None
    p = k / n
    mianownik = 1 + z * z / n
    srodek = (p + z * z / (2 * n)) / mianownik
    polowa = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / mianownik
    return round(100 * (srodek - polowa), 1), round(100 * (srodek + polowa), 1)


# ---------------------------------------------------------------------------
# Wykonanie
# ---------------------------------------------------------------------------
def wczytaj_model(kid):
    """Wyładowuje inne modele, wczytuje model zapytaniem rozgrzewającym i sprawdza udział GPU."""
    konf = KONFIGURACJE[kid]
    wyladuj_wszystkie()
    try:
        zapytanie_strumien({**konf, "think": None if konf["think"] is None else False}, "Cześć",
                           {**OPCJE_BAZOWE, "num_predict": 8})
    except BladGenerowania as e:
        print(f"  UWAGA: zapytanie rozgrzewające zakończone błędem: {e}")
    gpu = udzial_gpu(konf["model"])
    if gpu is not None and gpu < 100:
        print(f"  UWAGA: {kid} tylko {gpu}% na GPU - czasy nieporównywalne (jakość bez zmian).")
    return gpu


def szacuj_tokeny(tekst: str) -> int:
    return math.ceil(len(tekst) / ZNAKI_NA_TOKEN) + NARZUT_WIADOMOSCI


def limit_tury(kid, szac_kontekst):
    """num_predict tury rozmowy: limit konfiguracji, ale prompt (cała rozmowa) + odpowiedź
    muszą zmieścić się w num_ctx. W praktyce zmniejsza się tylko u Q4T po długiej 1. odpowiedzi."""
    wolne = OPCJE_BAZOWE["num_ctx"] - szac_kontekst - ZAPAS_KONTEKSTU
    return max(MIN_NUM_PREDICT, min(opcje_dla(kid)["num_predict"], wolne))


def wykonaj_rozmowe(kid, zadanie, wpis):
    """K6: kolejne tury przez /api/chat. W historii zostaje treść odpowiedzi modelu bez myślenia
    (zalecenie Qwen3 i praktyka MT-Bench). Błąd w turze przerywa rozmowę (cała do powtórzenia)."""
    konf = KONFIGURACJE[kid]
    wiadomosci, tury, kontekst = [], [], 0
    for nr, polecenie in enumerate(zadanie["tury"], 1):
        wiadomosci.append({"role": "user", "content": polecenie})
        kontekst += szacuj_tokeny(polecenie)
        num_predict = limit_tury(kid, kontekst)
        tura = {"nr": nr, "num_predict": num_predict, "szac_tokeny_kontekstu": kontekst, "blad": None}
        try:
            s, tekst, (t0, t1, t2) = zapytanie_czat_strumien(konf, wiadomosci, {**opcje_dla(kid),
                                                                              "num_predict": num_predict})
        except BladGenerowania as e:
            s, tekst, (t0, t1, t2) = {}, e.tekst, e.czasy
            tura["blad"] = str(e)[:300]
        tura.update({
            "odpowiedz": tekst, "myslenie": s.get("_myslenie", ""), "done_reason": s.get("done_reason"),
            "tokeny_promptu": s.get("prompt_eval_count"), "tokeny_wygenerowane": s.get("eval_count"),
            "tokeny_odpowiedzi_przybl": s.get("_fragmenty_odpowiedzi", 0),
            "tokeny_myslenia_przybl": s.get("_fragmenty_myslenia", 0),
            "czas_s": round(t2 - t0, 2), "ttft_ms": round((t1 - t0) * 1000, 1),
            "eval_duration_ns": s.get("eval_duration"),
            "generowanie_tps": na_tps(s.get("eval_count"), s.get("eval_duration")),
        })
        tura["ucieta"] = tura["done_reason"] == "length"
        # prompt_eval_count w 2. turze bywa zaniżony (Ollama nie liczy tokenów z pamięci podręcznej
        # promptu), dlatego kontrola kontekstu opiera się na szacunku.
        tura["ryzyko_kontekstu"] = kontekst + num_predict > OPCJE_BAZOWE["num_ctx"]
        tury.append(tura)
        if tura["blad"]:
            wpis["blad"] = f"tura {nr}: {tura['blad']}"
            break
        wiadomosci.append({"role": "assistant", "content": tekst})
        kontekst = max(kontekst, (s.get("prompt_eval_count") or 0)) + tura["tokeny_odpowiedzi_przybl"] \
            + NARZUT_WIADOMOSCI

    eval_ns = sum(t["eval_duration_ns"] or 0 for t in tury)
    wygenerowane = sum(t["tokeny_wygenerowane"] or 0 for t in tury)
    wpis.update({
        "tury": tury,
        # Obie odpowiedzi razem (do metryk tekstu, np. LanguageTool); szczegóły tur w "tury".
        "odpowiedz": "\n\n".join(t["odpowiedz"] for t in tury),
        "myslenie": "\n\n".join(t["myslenie"] for t in tury if t["myslenie"]),
        "done_reason": "length" if any(t["ucieta"] for t in tury) else tury[-1]["done_reason"],
        "tokeny_promptu": tury[-1]["tokeny_promptu"],
        "tokeny_wygenerowane": wygenerowane,
        "tokeny_myslenia_przybl": sum(t["tokeny_myslenia_przybl"] for t in tury),
        "czas_s": round(sum(t["czas_s"] for t in tury), 2),
        "ttft_ms": tury[0]["ttft_ms"],
        "generowanie_tps": na_tps(wygenerowane, eval_ns),
        "ucieta": any(t["ucieta"] for t in tury),
        "ryzyko_kontekstu": any(t["ryzyko_kontekstu"] for t in tury),
    })
    wpis["ocena"] = ocen(zadanie, wpis["odpowiedz"]) if wpis["blad"] is None else ocena_bledu(zadanie)
    return wpis


def wykonaj(kid, zadanie):
    konf = KONFIGURACJE[kid]
    wpis = {"czas": datetime.now().isoformat(timespec="seconds"), "konfiguracja": kid, "model": konf["model"],
            "think": konf["think"], "id": zadanie["id"], "kategoria": zadanie["kategoria"],
            "sha1_zadania": zadanie["sha1_zadania"], "blad": None}
    if "tury" in zadanie:
        return wykonaj_rozmowe(kid, zadanie, wpis)
    opcje = opcje_dla(kid, zadanie["kategoria"])
    wpis["num_predict"] = opcje["num_predict"]
    try:
        s, tekst, (t0, t1, t2) = zapytanie_strumien(konf, zadanie["prompt"], opcje)
    except BladGenerowania as e:
        s, tekst, (t0, t1, t2) = {}, e.tekst, e.czasy
        wpis["blad"] = str(e)[:300]
    wpis.update({
        "odpowiedz": tekst,
        "myslenie": s.get("_myslenie", ""),
        "done_reason": s.get("done_reason"),
        "tokeny_promptu": s.get("prompt_eval_count"),
        "tokeny_wygenerowane": s.get("eval_count"),
        "tokeny_myslenia_przybl": s.get("_fragmenty_myslenia", 0),
        "czas_s": round(t2 - t0, 2),
        "ttft_ms": round((t1 - t0) * 1000, 1),
        "generowanie_tps": na_tps(s.get("eval_count"), s.get("eval_duration")),
    })
    wpis["ucieta"] = wpis["done_reason"] == "length"
    # Prompt + limit odpowiedzi > num_ctx: Ollama może po cichu uciąć prompt (W13).
    wpis["ryzyko_kontekstu"] = bool(wpis["tokeny_promptu"] and
                                    wpis["tokeny_promptu"] + opcje["num_predict"] > OPCJE_BAZOWE["num_ctx"])
    wpis["ocena"] = ocen(zadanie, tekst) if wpis["blad"] is None else ocena_bledu(zadanie)
    return wpis


# ---------------------------------------------------------------------------
# Wyniki
# ---------------------------------------------------------------------------
def ocen_ponownie(wpisy, zadania):
    """Ponowna ocena zapisanych odpowiedzi aktualną wersją ocena.py i plików zadań."""
    po_id = {z["id"]: z for z in zadania}
    zmienione = set()
    for w in wpisy:
        z = po_id.get(w["id"])
        if z is None:
            continue
        if z["sha1_zadania"] != w.get("sha1_zadania"):
            zmienione.add(w["id"])
        w["ocena"] = ocen(z, w["odpowiedz"]) if w.get("blad") is None else ocena_bledu(z)
    if zmienione:
        print(f"UWAGA: definicje zadań zmieniły się od czasu przebiegu: {sorted(zmienione)}")
    return wpisy


def zapisz_wyniki(wpisy, plik_csv, plik_podsum):
    kolumny = ["czas", "konfiguracja", "model", "kategoria", "id", "poprawna", "poprawna_loose",
               "reguly_strict_ok", "reguly_liczba", "pola_ok_proc", "odczytana", "format_ok", "ucieta", "done_reason",
               "tokeny_promptu", "tokeny_wygenerowane", "tokeny_myslenia_przybl", "czas_s", "ttft_ms",
               "generowanie_tps", "blad"]
    with open(plik_csv, "w", newline="", encoding="utf-8") as f:
        pis = csv.DictWriter(f, fieldnames=kolumny, extrasaction="ignore")
        pis.writeheader()
        for w in wpisy:
            o = w["ocena"]
            pis.writerow({**w, "poprawna": o.get("poprawna"), "poprawna_loose": o.get("poprawna_loose"),
                          "reguly_strict_ok": sum(o["reguly_strict"]) if "reguly_strict" in o else None,
                          "reguly_liczba": len(o["reguly_strict"]) if "reguly_strict" in o else None,
                          "pola_ok_proc": o.get("pola_ok_proc"),
                          "odczytana": o.get("odczytana"), "format_ok": o.get("format_ok")})

    grupy = defaultdict(list)
    for w in wpisy:
        grupy[(w["konfiguracja"], w["kategoria"])].append(w)
    wiersze = []
    for (kid, kat), ws in sorted(grupy.items(), key=lambda x: (KONFIGURACJE_E2.index(x[0][0])
                                                                 if x[0][0] in KONFIGURACJE_E2 else 99, x[0][1])):
        oceniane = [w for w in ws if w["ocena"].get("poprawna") is not None]
        n, k = len(oceniane), sum(bool(w["ocena"]["poprawna"]) for w in oceniane)
        dol, gora = wilson(k, n)
        wiersz = {"konfiguracja": kid, "kategoria": kat, "n": n, "poprawne": k,
                  "trafnosc_proc": round(100 * k / n, 1) if n else None, "ci95_dol": dol, "ci95_gora": gora,
                  "ucietych": sum(w["ucieta"] for w in ws), "bledow": sum(w["blad"] is not None for w in ws),
                  "sr_tokeny": round(sum(w["tokeny_wygenerowane"] or 0 for w in ws) / len(ws), 1),
                  "sr_tokeny_myslenia": round(sum(w["tokeny_myslenia_przybl"] for w in ws) / len(ws), 1),
                  "sr_czas_s": round(sum(w["czas_s"] for w in ws) / len(ws), 2),
                  "suma_czas_s": round(sum(w["czas_s"] for w in ws), 1)}
        if kat == "K4" and n:
            wiersz["trafnosc_loose_proc"] = round(100 * sum(bool(w["ocena"].get("poprawna_loose")) for w in oceniane) / n, 1)
            reguly = [r for w in oceniane for r in w["ocena"].get("reguly_strict", [])]
            wiersz["reguly_strict_proc"] = round(100 * sum(reguly) / len(reguly), 1) if reguly else None
        if kat == "K3" and n:
            wiersz["pola_ok_proc"] = round(sum(w["ocena"].get("pola_ok_proc", 0) for w in oceniane) / n, 1)
            wiersz["format_ok_proc"] = round(100 * sum(bool(w["ocena"].get("format_ok")) for w in oceniane) / n, 1)
        if kat in ("K1", "K2") and n:
            wiersz["format_ok_proc"] = round(100 * sum(bool(w["ocena"].get("format_ok")) for w in oceniane) / n, 1)
            wiersz["nieodczytanych"] = sum(w["ocena"].get("odczytana") is None for w in oceniane)
        wiersze.append(wiersz)

    kolumny_p = ["konfiguracja", "kategoria", "n", "poprawne", "trafnosc_proc", "ci95_dol", "ci95_gora",
                 "trafnosc_loose_proc", "reguly_strict_proc", "pola_ok_proc", "format_ok_proc", "nieodczytanych",
                 "ucietych",
                 "bledow", "sr_tokeny", "sr_tokeny_myslenia", "sr_czas_s", "suma_czas_s"]
    with open(plik_podsum, "w", newline="", encoding="utf-8") as f:
        pis = csv.DictWriter(f, fieldnames=kolumny_p)
        pis.writeheader()
        pis.writerows(wiersze)
    return wiersze


def drukuj_podsumowanie(wiersze):
    print("\n" + "=" * 96)
    print(f"{'Konf.':6}{'Kat.':6}{'n':>4}{'Trafność':>10}{'95% CI':>15}{'Loose':>8}{'Częśc.':>8}"
          f"{'Ucięte':>8}{'Śr. tok.':>10}{'Myśl.':>8}{'Śr. czas':>10}")
    for w in wiersze:
        ci = f"{w['ci95_dol']}–{w['ci95_gora']}" if w["ci95_dol"] is not None else "-"
        trafnosc = f"{w['trafnosc_proc']:.1f}%" if w["trafnosc_proc"] is not None else "-"
        print(f"{w['konfiguracja']:6}{w['kategoria']:6}{w['n']:>4}{trafnosc:>10}{ci:>15}"
              f"{w.get('trafnosc_loose_proc', ''):>8}{w.get('reguly_strict_proc', w.get('pola_ok_proc', '')):>8}"
              f"{w['ucietych']:>8}"
              f"{w['sr_tokeny']:>10}{w['sr_tokeny_myslenia']:>8}{w['sr_czas_s']:>9.1f}s")
    print("=" * 96)
    print("Trafność K4 = wszystkie reguły zadania spełnione (strict); Loose = po usunięciu formatowania")
    print("Markdown; Częśc. = K4: odsetek spełnionych pojedynczych reguł, K3: odsetek poprawnych pól JSON.")
    print("Myśl. = śr. tokeny myślenia (przybliżenie). n = 0: kategoria oceniana przez człowieka (K5, K6);")
    print("tokeny i czas K6 to suma obu tur rozmowy.")


def commit_git():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=KORZEN, capture_output=True,
                              text=True, timeout=10).stdout.strip() or None
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def pliki_wynikow(plik_jsonl: Path):
    baza = plik_jsonl.name.replace("_odpowiedzi.jsonl", "")
    return (plik_jsonl.with_name(f"{baza}_wyniki.csv"), plik_jsonl.with_name(f"{baza}_podsumowanie.csv"),
            plik_jsonl.with_name(f"{baza}_meta.json"))


def wczytaj_jsonl(plik):
    return [json.loads(l) for l in Path(plik).read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    parser = argparse.ArgumentParser(description="E2 - jakość odpowiedzi (OESK)")
    parser.add_argument("--test", action="store_true", help="3 zadania z każdej kategorii, tylko Q4 i B4")
    parser.add_argument("--konfiguracje", nargs="+", choices=KONFIGURACJE_E2, help="podzbiór konfiguracji")
    parser.add_argument("--kategorie", nargs="+", help="podzbiór kategorii, np. K1 K4")
    parser.add_argument("--opis", default="", help="opis warunków przebiegu (do meta)")
    parser.add_argument("--wznow", help="plik *_odpowiedzi.jsonl przerwanego przebiegu")
    parser.add_argument("--ocen", help="tylko ponowna ocena pliku *_odpowiedzi.jsonl (bez modeli)")
    parser.add_argument("--ignoruj-limit-mocy", action="store_true")
    args = parser.parse_args()
    kategorie = [k.upper() for k in args.kategorie] if args.kategorie else None

    zadania, skroty = wczytaj_zadania(kategorie)
    if not zadania:
        sys.exit(f"Brak zadań w {KATALOG_ZADAN}. K1 przygotuj: python benchmark/e2_przygotuj_k1.py")

    if args.ocen:
        plik = Path(args.ocen)
        ostatnie = {(w["konfiguracja"], w["id"]): w for w in wczytaj_jsonl(plik)}
        wpisy = ocen_ponownie(list(ostatnie.values()), zadania)
        plik.write_text("".join(json.dumps(w, ensure_ascii=False) + "\n" for w in wpisy), encoding="utf-8")
        plik_csv, plik_podsum, _ = pliki_wynikow(plik)
        drukuj_podsumowanie(zapisz_wyniki(wpisy, plik_csv, plik_podsum))
        print(f"Oceniono ponownie: {plik}")
        return

    sprawdz_venv()
    if args.test:
        po_kat = defaultdict(list)
        for z in zadania:
            po_kat[z["kategoria"]].append(z)
        zadania = [z for zs in po_kat.values() for z in zs[:3]]
    konfiguracje = args.konfiguracje or (["Q4", "B4"] if args.test else KONFIGURACJE_E2)
    # Kolejność zadań losowana raz (seed) i taka sama dla każdej konfiguracji.
    random.Random(SEED_KOLEJNOSCI).shuffle(zadania)

    try:
        meta = metadane_bazowe()
    except requests.RequestException:
        sys.exit("Ollama nie odpowiada pod 127.0.0.1:11434 - uruchom Ollamę.")
    zasilanie = kontrola_zasilania(args.ignoruj_limit_mocy)

    if args.wznow:
        plik_jsonl = Path(args.wznow)
        zrobione = {(w["konfiguracja"], w["id"]) for w in wczytaj_jsonl(plik_jsonl) if w.get("blad") is None}
        print(f"Wznawiam {plik_jsonl.name}: {len(zrobione)} odpowiedzi już jest.")
    else:
        znacznik = datetime.now().strftime("%Y%m%d_%H%M%S") + ("_test" if args.test else "")
        KATALOG_WYNIKOW.mkdir(exist_ok=True)
        plik_jsonl = KATALOG_WYNIKOW / f"e2_{znacznik}_odpowiedzi.jsonl"
        zrobione = set()
    plik_csv, plik_podsum, plik_meta = pliki_wynikow(plik_jsonl)

    meta_poprzednia = json.loads(plik_meta.read_text(encoding="utf-8")) if plik_meta.exists() else {}
    meta = {**meta_poprzednia, **meta, "eksperyment": "E2", "commit_git": commit_git(),
            "opis_warunkow": args.opis or meta_poprzednia.get("opis_warunkow", ""),
            "opcje_modelu": OPCJE_BAZOWE, "num_predict": NUM_PREDICT, "num_predict_myslenie": NUM_PREDICT_MYSLENIE,
            "num_predict_kategorii": NUM_PREDICT_KATEGORII,
            "konfiguracje": {k: KONFIGURACJE[k] for k in konfiguracje}, "pliki_zadan_sha1": skroty,
            "liczba_zadan": len(zadania), "seed_kolejnosci": SEED_KOLEJNOSCI, "zasilanie_start": zasilanie,
            "wznowienia": meta_poprzednia.get("wznowienia", []) + ([datetime.now().isoformat(timespec="seconds")]
                                                                  if args.wznow else []),
            "udzial_gpu": meta_poprzednia.get("udzial_gpu", {}), "bledy": meta_poprzednia.get("bledy", [])}

    do_zrobienia = sum((k, z["id"]) not in zrobione for k in konfiguracje for z in zadania)
    print(f"\nE2: {len(zadania)} zadań × {len(konfiguracje)} konfiguracji, do wykonania: {do_zrobienia}")
    print(f"Wyniki: {plik_jsonl}\n")

    t_start = time.perf_counter()
    wykonane = 0
    try:
        with open(plik_jsonl, "a", encoding="utf-8") as f:
            for kid in konfiguracje:
                kolejka = [z for z in zadania if (kid, z["id"]) not in zrobione]
                if not kolejka:
                    continue
                print(f"[{kid}] {KONFIGURACJE[kid]['model']}"
                      f"{' (myślenie)' if KONFIGURACJE[kid]['think'] else ''}: wczytywanie...")
                meta["udzial_gpu"][kid] = wczytaj_model(kid)
                bledy_z_rzedu = 0
                for i, z in enumerate(kolejka, 1):
                    w = wykonaj(kid, z)
                    f.write(json.dumps(w, ensure_ascii=False) + "\n")
                    f.flush()
                    wykonane += 1
                    znak = "✓" if w["ocena"].get("poprawna") else ("?" if w["ocena"].get("poprawna") is None else "✗")
                    dopisek = " UCIĘTA" if w["ucieta"] else ""
                    if w["ryzyko_kontekstu"]:
                        dopisek += f" UWAGA: prompt {w['tokeny_promptu']} tok + limit > num_ctx"
                    if w["blad"]:
                        dopisek += f" BŁĄD: {w['blad'][:80]}"
                        meta["bledy"].append({"konfiguracja": kid, "id": z["id"], "blad": w["blad"]})
                        bledy_z_rzedu += 1
                    else:
                        bledy_z_rzedu = 0
                    print(f"  {i:3}/{len(kolejka)} {z['id']:7} {znak} {w['czas_s']:6.1f} s "
                          f"{w['tokeny_wygenerowane'] or 0:5} tok{dopisek}")
                    if bledy_z_rzedu >= 5:
                        raise RuntimeError("5 błędów z rzędu - przerywam (czy Ollama działa?)")
    except (KeyboardInterrupt, RuntimeError) as e:
        print(f"\nPrzerwano: {e or 'Ctrl+C'}. Dokończenie: python benchmark/e2_jakosc.py --wznow {plik_jsonl}")
        meta["przerwano"] = str(e) or "Ctrl+C"
    else:
        meta.pop("przerwano", None)

    meta["data_konca"] = datetime.now().isoformat(timespec="seconds")
    meta["czas_przebiegu_s"] = round(meta_poprzednia.get("czas_przebiegu_s", 0) + time.perf_counter() - t_start, 1)
    plik_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    wyladuj_wszystkie()

    wpisy = wczytaj_jsonl(plik_jsonl)
    # Przy wznowieniu odpowiedź z błędem mogła zostać powtórzona: zostaje ostatnia.
    ostatnie = {(w["konfiguracja"], w["id"]): w for w in wpisy}
    drukuj_podsumowanie(zapisz_wyniki(list(ostatnie.values()), plik_csv, plik_podsum))
    print(f"\nWykonano {wykonane} zapytań w {(time.perf_counter() - t_start) / 60:.1f} min.")
    print(f"Pliki: {plik_jsonl.name}, {plik_csv.name}, {plik_podsum.name}, {plik_meta.name}")


if __name__ == "__main__":
    main()
