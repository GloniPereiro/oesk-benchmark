#!/usr/bin/env python3
"""
E1 - Benchmark wydajności lokalnych modeli LLM w Ollamie (stan ustalony).
Projekt OESK: Qwen 3.5 4B vs Bielik v3 4.5B (Q4_K_M i Q8_0).

Co mierzy (dla każdej konfiguracji i każdej długości promptu):
  - prefill [tok/s]          - szybkość przetwarzania promptu
  - generowanie [tok/s]      - szybkość generowania odpowiedzi
  - TTFT [ms]                - czas do pierwszego tokenu (mierzony po stronie klienta)
  - VRAM [MiB], moc [W], temperatura, taktowanie i limit mocy GPU (nvidia-smi w tle)
  - energia na token [J/tok] - energia GPU w fazie generowania / liczba tokenów

Stan ustalony: laptop utrzymuje boost GPU (~60 W) tylko przez ~30 s, potem schodzi do
limitu ustalonego (~40 W, wnioski W16-W17). Dlatego przed pomiarami każda konfiguracja jest
rozgrzewana ciągłym obciążeniem, aż szybkość generowania ustabilizuje się (3 kolejne
zapytania w granicach ±5%, minimum 90 s). Przebieg rozgrzewki trafia do pliku _meta.json.

Uruchomienie (aktywne .venv, folder oesk, Ollama działa w tle):
    python benchmark/e1_wydajnosc.py --test     # szybki test: rozmiar S, 2 powtórzenia, bez rozgrzewki
    python benchmark/e1_wydajnosc.py            # pełny pomiar
    python benchmark/e1_wydajnosc.py --konfiguracje Q4 B4 --powtorzenia 5

Wyniki (folder results/):
    e1_<data>_pomiary.csv   - jeden wiersz = jeden pomiar
    e1_<data>_surowe.jsonl  - pełne odpowiedzi API (do audytu)
    e1_<data>_meta.json     - wersje oprogramowania, ustawienia, przebieg rozgrzewki, zasilanie
"""

import argparse
import csv
import json
import random
import statistics
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import requests

from wspolne import (KONFIGURACJE, OPCJE_BAZOWE, MonitorGPU, kontrola_zasilania, limit_obnizony,
                     metadane_bazowe, na_tps, stan_zasilania_gpu, udzial_gpu, wyladuj_wszystkie,
                     zapytanie_strumien)

# Q4T (Qwen z myśleniem) nie występuje w E1: tryb myślenia nie zmienia szybkości
# prefill/generowania, tylko liczbę tokenów - badamy go w E2.
KONFIGURACJE_E1 = ["Q4", "Q8", "B4", "B8"]

OPCJE = {**OPCJE_BAZOWE, "num_predict": 256}

# Długość promptu = liczba wpisów w syntetycznym dzienniku zdarzeń.
# Kalibracja (2026-11-23): Qwen ~45 tok/wpis, Bielik ~41 tok/wpis. Przy L=95 Qwen przekraczał
# num_ctx i Ollama po cichu ucinała prompt (2050 tok zamiast ~4400). L=70 daje ~3300 / ~3000 tok.
ROZMIARY = {"S": 3, "M": 30, "L": 70}

SEED_TRESCI = 2026  # ziarno generatora treści promptów (ta sama treść dla wszystkich modeli)


# ---------------------------------------------------------------------------
# Generator promptów: syntetyczny dziennik zdarzeń CCTV po polsku.
# ---------------------------------------------------------------------------
LOKALIZACJE = ["Parking A", "Parking B", "Wejście główne", "Magazyn", "Hala produkcyjna",
               "Recepcja", "Rampa załadunkowa", "Serwerownia", "Ogrodzenie północne", "Biuro 2. piętro"]
ZDARZENIA = ["Detekcja ruchu", "Przekroczenie linii", "Utrata sygnału wideo", "Przywrócenie sygnału",
             "Zasłonięcie obiektywu", "Wtargnięcie do strefy", "Błąd zapisu na dysk",
             "Restart urządzenia", "Pozostawiony obiekt", "Zmiana sceny"]
PRIORYTETY = ["niski", "średni", "wysoki", "krytyczny"]


def dziennik(liczba_wpisow: int) -> str:
    rng = random.Random(SEED_TRESCI + liczba_wpisow)
    t = datetime(2026, 11, 23, 6, 0, 0).timestamp()
    linie = []
    for _ in range(liczba_wpisow):
        t += rng.randint(30, 900)
        linie.append(
            f"{datetime.fromtimestamp(t):%Y-%m-%d %H:%M:%S} | K-{rng.randint(1, 40):03d} | "
            f"{rng.choice(LOKALIZACJE)} | {rng.choice(ZDARZENIA)} | priorytet: {rng.choice(PRIORYTETY)}"
        )
    return "\n".join(linie)


def zbuduj_prompt(rozmiar: str) -> str:
    # Unikalny identyfikator na samym początku = brak trafienia w cache promptu (wniosek W4).
    return (
        f"[ID zapytania: {uuid.uuid4()}]\n"
        "Poniżej znajduje się dziennik zdarzeń systemu monitoringu wizyjnego.\n\n"
        f"{dziennik(ROZMIARY[rozmiar])}\n\n"
        "Na podstawie dziennika napisz szczegółowy raport dla kierownika ochrony: omów najważniejsze "
        "zdarzenia, wskaż kamery wymagające serwisu i zaproponuj działania. "
        "Raport powinien mieć co najmniej 400 słów."
    )


# ---------------------------------------------------------------------------
# Rozgrzewka do stanu ustalonego
# ---------------------------------------------------------------------------
def rozgrzewka(konf, monitor, min_s, max_s, okno=3, tolerancja=0.05):
    """Ciągłe obciążenie (bez przerw) aż do stabilizacji szybkości generowania."""
    t0 = time.perf_counter()
    historia = []
    while True:
        s, _, (_, t1, t2) = zapytanie_strumien(konf, zbuduj_prompt("M"), OPCJE)
        probki = monitor.okno(t1, t2)
        h = {
            "t_s": round(t2 - t0, 1),
            "generowanie_tps": na_tps(s.get("eval_count"), s.get("eval_duration")),
            "moc_w": MonitorGPU.srednia(probki, "moc_w"),
            "temp_c": MonitorGPU.maks(probki, "temp_c"),
            "zegar_mhz": MonitorGPU.srednia(probki, "zegar_mhz"),
        }
        historia.append(h)
        print(f"  rozgrzewka {len(historia):>2}: {h['t_s']:>6} s | gen {h['generowanie_tps']} tok/s | "
              f"{h['moc_w']} W | {h['temp_c']}°C | {h['zegar_mhz']} MHz")

        if h["t_s"] >= min_s and len(historia) >= okno:
            ost = [x["generowanie_tps"] for x in historia[-okno:] if x["generowanie_tps"]]
            if len(ost) == okno and (max(ost) - min(ost)) / statistics.fmean(ost) <= tolerancja:
                print(f"  -> stan ustalony po {h['t_s']} s")
                return historia, True
        if h["t_s"] >= max_s:
            if max_s > 0:
                print(f"  UWAGA: brak stabilizacji w {max_s} s - pomiary mogą mieszać stany.")
            return historia, False


# ---------------------------------------------------------------------------
# Główna pętla pomiarowa
# ---------------------------------------------------------------------------
KOLUMNY = ["czas", "konfiguracja", "model", "rodzina", "kwantyzacja", "rozmiar", "powtorzenie",
           "tokeny_promptu", "tokeny_odpowiedzi", "done_reason",
           "load_ms", "prefill_ms", "prefill_tps", "generowanie_ms", "generowanie_tps",
           "ttft_ms_klient", "calkowity_ms_klient", "calkowity_ms_serwer",
           "udzial_gpu_proc", "vram_max_mib", "moc_srednia_w", "moc_generowanie_w",
           "energia_generowanie_j", "j_na_token", "util_srednie_proc", "temp_max_c", "zegar_sredni_mhz",
           "limit_mocy_min_w", "stan_ustalony", "uwagi"]


def main():
    p = argparse.ArgumentParser(description="E1 - benchmark wydajności (OESK)")
    p.add_argument("--konfiguracje", nargs="+", default=KONFIGURACJE_E1, choices=KONFIGURACJE_E1)
    p.add_argument("--rozmiary", nargs="+", default=list(ROZMIARY), choices=list(ROZMIARY))
    p.add_argument("--powtorzenia", type=int, default=10)
    p.add_argument("--rozgrzewka-min-s", type=float, default=90, help="minimalny czas rozgrzewki [s]")
    p.add_argument("--rozgrzewka-max-s", type=float, default=300, help="maksymalny czas rozgrzewki [s]")
    p.add_argument("--przerwa", type=float, default=1.0, help="przerwa między pomiarami [s]")
    p.add_argument("--test", action="store_true", help="szybki test: rozmiar S, 2 powtórzenia, 1 zapytanie rozgrzewki")
    p.add_argument("--ignoruj-limit-mocy", action="store_true",
                   help="uruchom mimo obniżonego limitu mocy GPU (np. celowy test trybu oszczędnego)")
    args = p.parse_args()
    if args.test:
        args.rozmiary, args.powtorzenia = ["S"], 2
        args.rozgrzewka_min_s = args.rozgrzewka_max_s = 0

    folder = Path(__file__).resolve().parent.parent / "results"
    folder.mkdir(exist_ok=True)
    znacznik = datetime.now().strftime("%Y%m%d_%H%M%S") + ("_test" if args.test else "")
    plik_csv = folder / f"e1_{znacznik}_pomiary.csv"
    plik_jsonl = folder / f"e1_{znacznik}_surowe.jsonl"
    plik_meta = folder / f"e1_{znacznik}_meta.json"

    try:
        meta = metadane_bazowe()
    except requests.ConnectionError:
        sys.exit("BŁĄD: Ollama nie odpowiada na http://127.0.0.1:11434 - uruchom Ollamę i spróbuj ponownie.")
    meta.update({
        "eksperyment": "E1", "opcje_modelu": OPCJE, "rozmiary_wpisy": ROZMIARY, "seed_tresci": SEED_TRESCI,
        "powtorzenia": args.powtorzenia, "przerwa_s": args.przerwa,
        "rozgrzewka": {"min_s": args.rozgrzewka_min_s, "max_s": args.rozgrzewka_max_s,
                       "kryterium": "3 kolejne zapytania w granicach ±5% tok/s"},
        "konfiguracje": {k: KONFIGURACJE[k] for k in args.konfiguracje},
        "przebieg_rozgrzewki": {},
    })
    print(f"Ollama {meta['ollama']} | GPU: {meta['gpu']}")
    zasilanie = kontrola_zasilania(args.ignoruj_limit_mocy)
    meta["zasilanie_start"] = zasilanie
    plik_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wyniki: {plik_csv}\n")

    monitor = MonitorGPU(interwal_ms=200)
    time.sleep(1)  # pierwsze próbki
    wiersze = []

    try:
        with open(plik_csv, "w", newline="", encoding="utf-8") as f_csv, \
             open(plik_jsonl, "w", encoding="utf-8") as f_jsonl:
            zapis = csv.DictWriter(f_csv, fieldnames=KOLUMNY)
            zapis.writeheader()

            for kid in args.konfiguracje:
                konf = KONFIGURACJE[kid]
                print(f"=== {kid}: {konf['model']} ===")
                wyladuj_wszystkie()

                historia, ustalony = rozgrzewka(konf, monitor, args.rozgrzewka_min_s, args.rozgrzewka_max_s)
                meta["przebieg_rozgrzewki"][kid] = {"stan_ustalony": ustalony, "zapytania": historia}
                plik_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
                moc_ustalona = statistics.fmean(
                    [h["moc_w"] for h in historia[-3:] if h["moc_w"] is not None] or [0]) or None

                gpu = udzial_gpu(konf["model"])
                print(f"  udział GPU wg Ollamy: {gpu}%")
                if gpu is not None and gpu < 100:
                    print("  UWAGA: model nie mieści się w całości na GPU - wyniki nieporównywalne!")

                # Kolejność pomiarów losowa (stały seed), żeby rozmiary przeplatały się w czasie
                # i ewentualny dryf nie faworyzował żadnego rozmiaru.
                zadania = [(r, n + 1) for r in args.rozmiary for n in range(args.powtorzenia)]
                random.Random(42).shuffle(zadania)

                for idx, (rozmiar, nr) in enumerate(zadania, 1):
                    time.sleep(args.przerwa)
                    prompt = zbuduj_prompt(rozmiar)
                    s, tekst, (t0, t1, t2) = zapytanie_strumien(konf, prompt, OPCJE)

                    probki_calosc = monitor.okno(t0, t2)
                    probki_gen = monitor.okno(t1, t2)
                    # czas generowania wg serwera (dokładniejszy); awaryjnie wg klienta
                    czas_gen_s = s.get("eval_duration", 0) / 1e9 or (t2 - t1)
                    moc_gen = MonitorGPU.srednia(probki_gen, "moc_w")
                    energia = round(moc_gen * czas_gen_s, 2) if moc_gen is not None else None
                    tok_odp = s.get("eval_count", 0)

                    uwagi = []
                    if s.get("prompt_eval_count", 0) + OPCJE["num_predict"] > OPCJE["num_ctx"]:
                        uwagi.append("prompt+odpowiedz>num_ctx")
                    if tok_odp < 0.5 * OPCJE["num_predict"]:
                        uwagi.append("krotka_odpowiedz")
                    limit_min = MonitorGPU.mini(probki_calosc, "limit_mocy_w")
                    if zasilanie and limit_obnizony(limit_min, zasilanie["limit_domyslny_w"]):
                        uwagi.append("limit_mocy_obnizony")
                    if moc_ustalona and moc_gen and moc_gen > 1.15 * moc_ustalona:
                        uwagi.append("moc_powyzej_stanu_ustalonego")

                    w = {
                        "czas": datetime.now().isoformat(timespec="seconds"),
                        "konfiguracja": kid, "model": konf["model"], "rodzina": konf["rodzina"],
                        "kwantyzacja": konf["kwantyzacja"], "rozmiar": rozmiar, "powtorzenie": nr,
                        "tokeny_promptu": s.get("prompt_eval_count"), "tokeny_odpowiedzi": tok_odp,
                        "done_reason": s.get("done_reason"),
                        "load_ms": round(s.get("load_duration", 0) / 1e6, 1),
                        "prefill_ms": round(s.get("prompt_eval_duration", 0) / 1e6, 1),
                        "prefill_tps": na_tps(s.get("prompt_eval_count"), s.get("prompt_eval_duration")),
                        "generowanie_ms": round(s.get("eval_duration", 0) / 1e6, 1),
                        "generowanie_tps": na_tps(tok_odp, s.get("eval_duration")),
                        "ttft_ms_klient": round((t1 - t0) * 1000, 1),
                        "calkowity_ms_klient": round((t2 - t0) * 1000, 1),
                        "calkowity_ms_serwer": round(s.get("total_duration", 0) / 1e6, 1),
                        "udzial_gpu_proc": gpu,
                        "vram_max_mib": MonitorGPU.maks(probki_calosc, "vram_mib"),
                        "moc_srednia_w": MonitorGPU.srednia(probki_calosc, "moc_w"),
                        "moc_generowanie_w": moc_gen,
                        "energia_generowanie_j": energia,
                        "j_na_token": round(energia / tok_odp, 4) if energia and tok_odp else None,
                        "util_srednie_proc": MonitorGPU.srednia(probki_calosc, "util_proc"),
                        "temp_max_c": MonitorGPU.maks(probki_calosc, "temp_c"),
                        "zegar_sredni_mhz": MonitorGPU.srednia(probki_calosc, "zegar_mhz"),
                        "limit_mocy_min_w": limit_min,
                        "stan_ustalony": ustalony,
                        "uwagi": ";".join(uwagi),
                    }
                    zapis.writerow(w)
                    f_csv.flush()
                    f_jsonl.write(json.dumps({**w, "prompt": prompt, "odpowiedz": tekst,
                                              "statystyki_serwera": s}, ensure_ascii=False) + "\n")
                    f_jsonl.flush()
                    wiersze.append(w)

                    print(f"  [{idx}/{len(zadania)}] {rozmiar}#{nr}: prompt {w['tokeny_promptu']} tok, "
                          f"prefill {w['prefill_tps']} tok/s, gen {w['generowanie_tps']} tok/s, "
                          f"TTFT {w['ttft_ms_klient']} ms, {moc_gen} W, {w['j_na_token']} J/tok, "
                          f"{w['temp_max_c']}°C {w['uwagi']}")
                print()
    except KeyboardInterrupt:
        print("\nPrzerwano - dotychczasowe pomiary są zapisane.")
    finally:
        monitor.stop()
        meta["zasilanie_koniec"] = stan_zasilania_gpu()
        meta["data_konca"] = datetime.now().isoformat(timespec="seconds")
        plik_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    podsumowanie(wiersze)
    for uwaga, opis in [("limit_mocy_obnizony", "przy obniżonym limicie mocy GPU"),
                        ("moc_powyzej_stanu_ustalonego", "z mocą >15% powyżej stanu ustalonego (boost)")]:
        n = sum(uwaga in w["uwagi"] for w in wiersze)
        if n:
            print(f"UWAGA: {n} z {len(wiersze)} pomiarów wykonano {opis}.")
    print(f"\nZapisano: {plik_csv.name}, {plik_jsonl.name}, {plik_meta.name}")


def podsumowanie(wiersze):
    if not wiersze:
        return
    print("\n=== PODSUMOWANIE (średnia ± odchylenie standardowe) ===")
    print(f"{'konf':<5}{'rozm':<5}{'n':>3} {'tok.promptu':>11} {'prefill tok/s':>16} "
          f"{'gen tok/s':>14} {'TTFT ms':>14} {'moc gen W':>12} {'mJ/tok':>12} {'VRAM max':>9}")
    klucze = sorted({(w["konfiguracja"], w["rozmiar"]) for w in wiersze},
                    key=lambda k: (k[0], "SML".index(k[1])))

    def ms(lista):
        v = [x for x in lista if x is not None]
        if not v:
            return "-"
        sd = statistics.stdev(v) if len(v) > 1 else 0
        return f"{statistics.fmean(v):.1f}±{sd:.1f}"

    for kid, r in klucze:
        g = [w for w in wiersze if w["konfiguracja"] == kid and w["rozmiar"] == r]
        vram = max((w["vram_max_mib"] or 0) for w in g)
        print(f"{kid:<5}{r:<5}{len(g):>3} {ms([w['tokeny_promptu'] for w in g]):>11} "
              f"{ms([w['prefill_tps'] for w in g]):>16} {ms([w['generowanie_tps'] for w in g]):>14} "
              f"{ms([w['ttft_ms_klient'] for w in g]):>14} {ms([w['moc_generowanie_w'] for w in g]):>12} "
              f"{ms([w['j_na_token'] * 1000 if w['j_na_token'] else None for w in g]):>12} "
              f"{vram:>9.0f}")

    # Kontrola ucinania promptu: liczba tokenów powinna rosnąć liniowo z liczbą wpisów (wniosek W13).
    for kid in sorted({w["konfiguracja"] for w in wiersze}):
        tok = {}
        for r in "SML":
            v = [w["tokeny_promptu"] for w in wiersze
                 if w["konfiguracja"] == kid and w["rozmiar"] == r and w["tokeny_promptu"]]
            if v:
                tok[r] = statistics.fmean(v)
        if {"S", "M", "L"} <= tok.keys():
            sm = (tok["M"] - tok["S"]) / (ROZMIARY["M"] - ROZMIARY["S"])
            sl = (tok["L"] - tok["S"]) / (ROZMIARY["L"] - ROZMIARY["S"])
            status = "OK" if abs(sl - sm) / sm <= 0.15 else "UWAGA: prompt L prawdopodobnie UCIĘTY!"
            print(f"Kontrola liniowości {kid}: {sm:.1f} tok/wpis (S-M), {sl:.1f} tok/wpis (S-L) -> {status}")


if __name__ == "__main__":
    main()
