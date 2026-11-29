#!/usr/bin/env python3
"""
E1 - Benchmark wydajności lokalnych modeli LLM w Ollamie (stan ustalony, rundy przeplatane).
E4 - ten sam pomiar dla Q8 i B8: przydział warstw `num_gpu 99` vs domyślny przydział Ollamy.
Projekt OESK: Qwen 3.5 4B vs Bielik v3 4.5B (Q4_K_M i Q8_0).

Co mierzy (dla każdej konfiguracji i każdej długości promptu):
  - prefill [tok/s], generowanie [tok/s], TTFT [ms] (po stronie klienta)
  - VRAM [MiB], moc [W], temperatura, taktowanie i limit mocy GPU (nvidia-smi w tle)
  - energia na token [J/tok] - energia GPU w fazie generowania / liczba tokenów

Metodyka (wnioski W17-W18 z test-wstepny.md):
  1. Laptop utrzymuje boost GPU (~60 W) tylko ~35 s, potem ~40 W, a przy stałej mocy szybkość
     nadal powoli spada wraz z temperaturą. Dlatego przed pomiarami GPU jest rozgrzewane ciągłym
     obciążeniem do RÓWNOWAGI TERMICZNEJ: trend temperatury ≤1°C w 120 s (średnie 20 s,
     wniosek W20) i 3 kolejne zapytania w ±5% tok/s (min. 180 s, maks. 900 s).
  2. Konfiguracje są PRZEPLATANE w rundach (runda = każda konfiguracja raz, po 1 pomiarze
     każdego rozmiaru), a kolejność konfiguracji rotuje między rundami. Dzięki temu każda
     konfiguracja jest mierzona w tych samych warunkach termicznych - bez faworyzowania modelu
     mierzonego jako pierwszy.
  3. Po każdej zmianie modelu: wczytanie + zapytanie dogrzewające (nie mierzone). Jeśli GPU
     ostygło w czasie wczytywania o >2°C względem równowagi, dogrzewanie jest powtarzane (maks. 3).
  4. Wszystkie parametry próbkowania jawne i identyczne dla modeli (W19); błąd generowania
     jest zapisywany w kolumnie `blad`, a nie przerywa pomiaru.

Uruchomienie (aktywne .venv, folder oesk, Ollama działa w tle, zasilacz, tryb "Najlepsza wydajność"):
    python benchmark/e1_wydajnosc.py --test     # szybki test: 2 rundy, rozmiar S, bez rozgrzewki
    python benchmark/e1_wydajnosc.py --opis "biuro, otoczenie ~22°C, laptop na biurku"
                                                # pełny pomiar: 10 rund x 4 konfiguracje x 3 rozmiary
    python benchmark/e1_wydajnosc.py --e4 --test               # E4: szybki test
    python benchmark/e1_wydajnosc.py --e4 --rundy 5 --opis "dom, otoczenie ~22°C"
                                                # E4: Q8, Q8D, B8, B8D (D = przydział domyślny)

E4 (plan-projektu.md, sekcja 4; test wstępny W1, W8-W9): warianty Q8D i B8D to te same modele bez
parametru num_gpu, więc Ollama sama szacuje, ile warstw zmieści w VRAM (część zostaje na CPU).
Wszystkie inne parametry identyczne. Wynik główny: ilorazy num_gpu 99 / domyślny w tej samej rundzie.
Energia (J/tok) mierzy tylko GPU - przy części warstw na CPU jest zaniżona (CPU nie jest mierzony).

Wyniki (folder results/; E4: przedrostek e4_):
    e1_<data>_pomiary.csv   - jeden wiersz = jeden pomiar
    e1_<data>_surowe.jsonl  - pełne odpowiedzi API (do audytu)
    e1_<data>_meta.json     - wersje, ustawienia, przebieg rozgrzewki, zasilanie, błędy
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

from wspolne import (KONFIGURACJE, OPCJE_BAZOWE, BladGenerowania, MonitorGPU, kontrola_zasilania,
                     limit_obnizony, metadane_bazowe, na_tps, sprawdz_venv, stan_zasilania_gpu,
                     udzial_gpu, wyladuj_wszystkie, zapytanie_strumien)

# Q4T (Qwen z myśleniem) nie występuje w E1: tryb myślenia nie zmienia szybkości
# prefill/generowania, tylko liczbę tokenów - badamy go w E2.
KONFIGURACJE_E1 = ["Q4", "B4", "Q8", "B8"]

# E4: wariant "D" = ten sam model bez num_gpu (domyślny przydział warstw Ollamy).
WARIANTY_DOMYSLNE = {"Q8D": "Q8", "B8D": "B8"}
KONFIGURACJE_E4 = ["Q8", "Q8D", "B8", "B8D"]

OPCJE = {**OPCJE_BAZOWE, "num_predict": 256}


def konfiguracja(kid):
    baza = WARIANTY_DOMYSLNE.get(kid, kid)
    return {**KONFIGURACJE[baza], "przydzial_warstw": "domyslny" if kid in WARIANTY_DOMYSLNE else "num_gpu 99"}


def opcje(kid, **zmiany):
    """Opcje zapytania dla konfiguracji; wariant D bez num_gpu (Ollama decyduje sama)."""
    o = {**OPCJE, **zmiany}
    if kid in WARIANTY_DOMYSLNE:
        o.pop("num_gpu", None)
    return o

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


def bezpieczne_zapytanie(konf, prompt, opcje):
    """Jak zapytanie_strumien, ale błąd generowania nie przerywa programu."""
    try:
        s, tekst, czasy = zapytanie_strumien(konf, prompt, opcje)
        return s, tekst, czasy, None
    except BladGenerowania as e:
        return {}, e.tekst, e.czasy, str(e)


# ---------------------------------------------------------------------------
# Rozgrzewka do równowagi termicznej
# ---------------------------------------------------------------------------
def rozgrzewka(konf, opcje_konf, monitor, min_s, max_s, okno_temp_s=120, delta_temp=1.0, tolerancja=0.05):
    """Ciągłe obciążenie (bez przerw) aż do stabilizacji temperatury i szybkości generowania."""
    t0 = time.perf_counter()
    historia = []
    while True:
        s, _, (_, t1, t2), blad = bezpieczne_zapytanie(konf, zbuduj_prompt("M"), opcje_konf)
        probki = monitor.okno(t1, t2)
        h = {
            "t_s": round(t2 - t0, 1),
            "generowanie_tps": na_tps(s.get("eval_count"), s.get("eval_duration")),
            "moc_w": MonitorGPU.srednia(probki, "moc_w"),
            "temp_c": MonitorGPU.maks(probki, "temp_c"),
            "zegar_mhz": MonitorGPU.srednia(probki, "zegar_mhz"),
            "zegar_pamieci_mhz": MonitorGPU.srednia(probki, "zegar_pamieci_mhz"),
            "zmiana_temp_120s": monitor.zmiana_temp(okno_temp_s),
            "blad": blad,
        }
        historia.append(h)
        print(f"  rozgrzewka {len(historia):>2}: {h['t_s']:>6} s | gen {h['generowanie_tps']} tok/s | "
              f"{h['moc_w']} W | {h['temp_c']}°C | zmiana temp. w {okno_temp_s:.0f} s: "
              f"{h['zmiana_temp_120s']}°C" + (f" | BŁĄD: {blad}" if blad else ""))

        ost = [x["generowanie_tps"] for x in historia if x["generowanie_tps"]][-3:]  # 3 ostatnie udane
        tps_stabilne = len(ost) == 3 and (max(ost) - min(ost)) / statistics.fmean(ost) <= tolerancja
        temp_stabilna = h["zmiana_temp_120s"] is not None and abs(h["zmiana_temp_120s"]) <= delta_temp
        if h["t_s"] >= min_s and tps_stabilne and temp_stabilna:
            print(f"  -> równowaga termiczna po {h['t_s']} s ({h['temp_c']}°C, {h['moc_w']} W)")
            return historia, True
        if h["t_s"] >= max_s:
            if max_s > 0:
                print(f"  UWAGA: brak stabilizacji w {max_s} s - pomiary mogą mieszać stany.")
            return historia, False


# ---------------------------------------------------------------------------
# Główna pętla pomiarowa
# ---------------------------------------------------------------------------
KOLUMNY = ["czas", "runda", "konfiguracja", "model", "rodzina", "kwantyzacja", "przydzial_warstw", "rozmiar",
           "tokeny_promptu", "tokeny_odpowiedzi", "done_reason",
           "load_ms", "prefill_ms", "prefill_tps", "generowanie_ms", "generowanie_tps",
           "ttft_ms_klient", "calkowity_ms_klient", "calkowity_ms_serwer",
           "udzial_gpu_proc", "vram_max_mib", "moc_srednia_w", "moc_generowanie_w",
           "energia_generowanie_j", "j_na_token", "util_srednie_proc", "temp_przed_c", "temp_max_c",
           "zegar_sredni_mhz", "zegar_pamieci_sredni_mhz", "limit_mocy_min_w", "dogrzewania",
           "blad", "uwagi"]

# Kwantyle t-Studenta (0,975) dla df = 1..30; powyżej przybliżenie 1,96.
T_975 = dict(enumerate([12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
                        2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
                        2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042], start=1))

MAKS_KOLEJNYCH_BLEDOW = 5  # np. Ollama przestała działać - dalsze pomiary nie mają sensu


def wczytaj_i_dogrzej(konf, opcje_konf, monitor, temp_rownowagi, maks_powtorzen=3, tolerancja_c=2.0):
    """Zmiana modelu: wyładowanie poprzedniego, wczytanie nowego, zapytanie dogrzewające (nie mierzone).
    W czasie wczytywania GPU stoi bezczynnie i stygnie - dogrzewanie powtarzamy, aż temperatura
    wróci do poziomu równowagi (±tolerancja_c). Zwraca (udział GPU [%], liczba dogrzewań)."""
    wyladuj_wszystkie()
    liczba = 0
    for liczba in range(1, maks_powtorzen + 1):
        bezpieczne_zapytanie(konf, zbuduj_prompt("S"), {**opcje_konf, "num_predict": 128})
        temp = monitor.ostatnia().get("temp_c")
        if temp_rownowagi is None or temp is None or temp >= temp_rownowagi - tolerancja_c:
            break
    return udzial_gpu(konf["model"]), liczba


def main():
    p = argparse.ArgumentParser(description="E1 - benchmark wydajności (OESK)")
    p.add_argument("--konfiguracje", nargs="+", default=None, choices=KONFIGURACJE_E1 + list(WARIANTY_DOMYSLNE),
                   help="domyślnie Q4 B4 Q8 B8 (E1); z --e4: Q8 Q8D B8 B8D")
    p.add_argument("--e4", action="store_true", help="E4: Q8 i B8 z num_gpu 99 vs przydział domyślny (Q8D, B8D)")
    p.add_argument("--rozmiary", nargs="+", default=list(ROZMIARY), choices=list(ROZMIARY))
    p.add_argument("--rundy", type=int, default=10, help="liczba rund = liczba powtórzeń każdego pomiaru")
    p.add_argument("--rozgrzewka-min-s", type=float, default=180, help="minimalny czas rozgrzewki [s]")
    p.add_argument("--rozgrzewka-max-s", type=float, default=900, help="maksymalny czas rozgrzewki [s]")
    p.add_argument("--opis", default="", help="warunki pomiaru do _meta.json, np. miejsce i temp. otoczenia")
    p.add_argument("--test", action="store_true", help="szybki test: 2 rundy, rozmiar S, bez rozgrzewki")
    p.add_argument("--ignoruj-limit-mocy", action="store_true",
                   help="uruchom mimo obniżonego limitu mocy GPU (np. celowy test trybu oszczędnego)")
    args = p.parse_args()
    if args.konfiguracje is None:
        args.konfiguracje = KONFIGURACJE_E4 if args.e4 else KONFIGURACJE_E1
    eksperyment = "E4" if any(k in WARIANTY_DOMYSLNE for k in args.konfiguracje) else "E1"
    if args.test:
        args.rozmiary, args.rundy = ["S"], 2
        args.rozgrzewka_min_s = args.rozgrzewka_max_s = 0
    sprawdz_venv()

    folder = Path(__file__).resolve().parent.parent / "results"
    folder.mkdir(exist_ok=True)
    znacznik = datetime.now().strftime("%Y%m%d_%H%M%S") + ("_test" if args.test else "")
    przedrostek = eksperyment.lower()
    plik_csv = folder / f"{przedrostek}_{znacznik}_pomiary.csv"
    plik_jsonl = folder / f"{przedrostek}_{znacznik}_surowe.jsonl"
    plik_meta = folder / f"{przedrostek}_{znacznik}_meta.json"

    try:
        meta = metadane_bazowe()
    except requests.ConnectionError:
        sys.exit("BŁĄD: Ollama nie odpowiada na http://127.0.0.1:11434 - uruchom Ollamę i spróbuj ponownie.")
    meta.update({
        "eksperyment": eksperyment, "opcje_modelu": OPCJE,
        "opcje_konfiguracji": {k: opcje(k) for k in args.konfiguracje}, "rozmiary_wpisy": ROZMIARY, "seed_tresci": SEED_TRESCI,
        "rundy": args.rundy, "opis_warunkow": args.opis,
        "rozgrzewka": {"min_s": args.rozgrzewka_min_s, "max_s": args.rozgrzewka_max_s,
                       "kryterium": "trend temp. ≤1°C w 120 s (średnie 20 s) oraz 3 kolejne zapytania w ±5% tok/s"},
        "konfiguracje": {k: konfiguracja(k) for k in args.konfiguracje},
        "kolejnosc_rund": {}, "bledy": [],
    })
    print(f"Ollama {meta['ollama']} | GPU: {meta['gpu']}")
    zasilanie = kontrola_zasilania(args.ignoruj_limit_mocy)
    meta["zasilanie_start"] = zasilanie

    def zapisz_meta():
        plik_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    zapisz_meta()
    print(f"Wyniki: {plik_csv}\n")

    monitor = MonitorGPU(interwal_ms=200)
    time.sleep(1)
    wiersze = []
    rng = random.Random(42)

    try:
        with open(plik_csv, "w", newline="", encoding="utf-8") as f_csv, \
             open(plik_jsonl, "w", encoding="utf-8") as f_jsonl:
            zapis = csv.DictWriter(f_csv, fieldnames=KOLUMNY)
            zapis.writeheader()

            # 1. Rozgrzewka do równowagi termicznej (na pierwszej konfiguracji)
            pierwsza = konfiguracja(args.konfiguracje[0])
            print(f"=== Rozgrzewka do równowagi termicznej ({args.konfiguracje[0]}) ===")
            wyladuj_wszystkie()
            historia, ustalony = rozgrzewka(pierwsza, opcje(args.konfiguracje[0]), monitor,
                                            args.rozgrzewka_min_s, args.rozgrzewka_max_s)
            meta["przebieg_rozgrzewki"] = {"konfiguracja": args.konfiguracje[0], "stan_ustalony": ustalony,
                                           "zapytania": historia}
            zapisz_meta()
            moc_ustalona = statistics.fmean(
                [h["moc_w"] for h in historia[-3:] if h["moc_w"] is not None] or [0]) or None
            temp_rownowagi = statistics.fmean(
                [h["temp_c"] for h in historia[-3:] if h["temp_c"] is not None] or [0]) or None
            meta["przebieg_rozgrzewki"].update({"moc_ustalona_w": moc_ustalona,
                                                "temp_rownowagi_c": temp_rownowagi})
            zapisz_meta()

            # 2. Rundy przeplatane z rotacją kolejności konfiguracji
            n = len(args.konfiguracje)
            kolejne_bledy = 0
            for runda in range(1, args.rundy + 1):
                przes = (runda - 1) % n
                kolejnosc = args.konfiguracje[przes:] + args.konfiguracje[:przes]
                meta["kolejnosc_rund"][runda] = kolejnosc
                print(f"\n=== Runda {runda}/{args.rundy}: {' -> '.join(kolejnosc)} ===")

                for kid in kolejnosc:
                    konf, opcje_konf = konfiguracja(kid), opcje(kid)
                    gpu, dogrzewania = wczytaj_i_dogrzej(konf, opcje_konf, monitor, temp_rownowagi)
                    if kid in WARIANTY_DOMYSLNE:
                        print(f"  {kid}: przydział domyślny, {gpu}% modelu na GPU")
                    elif gpu is not None and gpu < 100:
                        print(f"  UWAGA: {kid} nie mieści się w całości na GPU ({gpu}%) - wyniki nieporównywalne!")
                    rozmiary = list(args.rozmiary)
                    rng.shuffle(rozmiary)

                    for rozmiar in rozmiary:
                        prompt = zbuduj_prompt(rozmiar)
                        temp_przed = monitor.ostatnia().get("temp_c")
                        s, tekst, (t0, t1, t2), blad = bezpieczne_zapytanie(konf, prompt, opcje_konf)
                        kolejne_bledy = kolejne_bledy + 1 if blad else 0

                        probki_calosc = monitor.okno(t0, t2)
                        probki_gen = monitor.okno(t1, t2)
                        czas_gen_s = s.get("eval_duration", 0) / 1e9 or (t2 - t1)
                        moc_gen = MonitorGPU.srednia(probki_gen, "moc_w")
                        energia = round(moc_gen * czas_gen_s, 2) if moc_gen is not None and not blad else None
                        tok_odp = s.get("eval_count", 0)

                        uwagi = []
                        if s.get("prompt_eval_count", 0) + OPCJE["num_predict"] > OPCJE["num_ctx"]:
                            uwagi.append("prompt+odpowiedz>num_ctx")
                        if not blad and tok_odp < 0.5 * OPCJE["num_predict"]:
                            uwagi.append("krotka_odpowiedz")
                        limit_min = MonitorGPU.mini(probki_calosc, "limit_mocy_w")
                        if zasilanie and limit_obnizony(limit_min, zasilanie["limit_domyslny_w"]):
                            uwagi.append("limit_mocy_obnizony")
                        if moc_ustalona and moc_gen and moc_gen > 1.15 * moc_ustalona:
                            uwagi.append("moc_powyzej_stanu_ustalonego")

                        w = {
                            "czas": datetime.now().isoformat(timespec="seconds"), "runda": runda,
                            "konfiguracja": kid, "model": konf["model"], "rodzina": konf["rodzina"],
                            "kwantyzacja": konf["kwantyzacja"], "przydzial_warstw": konf["przydzial_warstw"],
                            "rozmiar": rozmiar,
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
                            "temp_przed_c": temp_przed,
                            "temp_max_c": MonitorGPU.maks(probki_calosc, "temp_c"),
                            "zegar_sredni_mhz": MonitorGPU.srednia(probki_calosc, "zegar_mhz"),
                            "zegar_pamieci_sredni_mhz": MonitorGPU.srednia(probki_calosc, "zegar_pamieci_mhz"),
                            "limit_mocy_min_w": limit_min,
                            "dogrzewania": dogrzewania,
                            "blad": blad or "",
                            "uwagi": ";".join(uwagi),
                        }
                        zapis.writerow(w)
                        f_csv.flush()
                        f_jsonl.write(json.dumps({**w, "prompt": prompt, "odpowiedz": tekst,
                                                  "statystyki_serwera": s}, ensure_ascii=False) + "\n")
                        f_jsonl.flush()
                        wiersze.append(w)
                        if blad:
                            meta["bledy"].append({"runda": runda, "konfiguracja": kid, "rozmiar": rozmiar,
                                                  "blad": blad})
                            zapisz_meta()

                        print(f"  {kid} {rozmiar}: prompt {w['tokeny_promptu']} tok, "
                              f"prefill {w['prefill_tps']} tok/s, gen {w['generowanie_tps']} tok/s, "
                              f"TTFT {w['ttft_ms_klient']} ms, {moc_gen} W, {w['j_na_token']} J/tok, "
                              f"{w['temp_max_c']}°C {w['uwagi']}" + (f" BŁĄD: {blad}" if blad else ""))
                        if kolejne_bledy >= MAKS_KOLEJNYCH_BLEDOW:
                            raise RuntimeError(f"{kolejne_bledy} błędów z rzędu - sprawdź, czy Ollama działa.")
    except KeyboardInterrupt:
        print("\nPrzerwano - dotychczasowe pomiary są zapisane.")
        meta["przerwano"] = "Ctrl+C"
    except RuntimeError as e:
        print(f"\nPRZERWANO: {e} Dotychczasowe pomiary są zapisane.")
        meta["przerwano"] = str(e)
    finally:
        monitor.stop()
        meta["zasilanie_koniec"] = stan_zasilania_gpu()
        meta["data_konca"] = datetime.now().isoformat(timespec="seconds")
        zapisz_meta()

    podsumowanie(wiersze)
    for uwaga, opis in [("limit_mocy_obnizony", "przy obniżonym limicie mocy GPU"),
                        ("moc_powyzej_stanu_ustalonego", "z mocą >15% powyżej stanu ustalonego (boost)")]:
        k = sum(uwaga in w["uwagi"] for w in wiersze)
        if k:
            print(f"UWAGA: {k} z {len(wiersze)} pomiarów wykonano {opis}.")
    if meta["bledy"]:
        print(f"UWAGA: {len(meta['bledy'])} pomiarów zakończyło się błędem generowania (szczegóły w _meta.json).")
    print(f"\nZapisano: {plik_csv.name}, {plik_jsonl.name}, {plik_meta.name}")


def podsumowanie(wiersze):
    ok = [w for w in wiersze if not w["blad"]]
    if not ok:
        return
    print("\n=== PODSUMOWANIE (średnia ± odchylenie standardowe, bez pomiarów z błędem) ===")
    print(f"{'konf':<5}{'rozm':<5}{'n':>3} {'tok.promptu':>11} {'prefill tok/s':>16} "
          f"{'gen tok/s':>14} {'TTFT ms':>14} {'moc gen W':>12} {'mJ/tok':>12} {'temp °C':>10} {'VRAM max':>9}")
    klucze = sorted({(w["konfiguracja"], w["rozmiar"]) for w in ok},
                    key=lambda k: (k[0], "SML".index(k[1])))

    def ms(lista):
        v = [x for x in lista if x is not None]
        if not v:
            return "-"
        sd = statistics.stdev(v) if len(v) > 1 else 0
        return f"{statistics.fmean(v):.1f}±{sd:.1f}"

    for kid, r in klucze:
        g = [w for w in ok if w["konfiguracja"] == kid and w["rozmiar"] == r]
        vram = max((w["vram_max_mib"] or 0) for w in g)
        print(f"{kid:<5}{r:<5}{len(g):>3} {ms([w['tokeny_promptu'] for w in g]):>11} "
              f"{ms([w['prefill_tps'] for w in g]):>16} {ms([w['generowanie_tps'] for w in g]):>14} "
              f"{ms([w['ttft_ms_klient'] for w in g]):>14} {ms([w['moc_generowanie_w'] for w in g]):>12} "
              f"{ms([w['j_na_token'] * 1000 if w['j_na_token'] else None for w in g]):>12} "
              f"{ms([w['temp_max_c'] for w in g]):>10} {vram:>9.0f}")

    # 95% przedział ufności średniej szybkości generowania (rozkład t-Studenta).
    print("\nGenerowanie [tok/s], średnia ± połowa szerokości 95% CI:")
    for kid, r in klucze:
        v = [w["generowanie_tps"] for w in ok
             if w["konfiguracja"] == kid and w["rozmiar"] == r and w["generowanie_tps"]]
        if len(v) > 1:
            pol = T_975.get(len(v) - 1, 1.96) * statistics.stdev(v) / len(v) ** 0.5
            print(f"  {kid} {r}: {statistics.fmean(v):.2f} ± {pol:.2f} (n={len(v)})")

    # Kontrola warunków termicznych (wniosek W20): konfiguracje powinny mieć podobną temperaturę,
    # a szybkość nie powinna systematycznie spadać z rundy na rundę.
    print("\nKontrola warunków termicznych:")
    temp_konf = {}
    for kid in sorted({w["konfiguracja"] for w in ok}):
        g = [w for w in ok if w["konfiguracja"] == kid and w["generowanie_tps"] and w["temp_max_c"]]
        if not g:
            continue
        temp_konf[kid] = statistics.fmean(w["temp_max_c"] for w in g)
        # tok/s względem średniej danego rozmiaru, żeby połączyć rozmiary w jedną regresję
        srednie = {r: statistics.fmean(w["generowanie_tps"] for w in g if w["rozmiar"] == r)
                   for r in {w["rozmiar"] for w in g}}
        x = [w["runda"] for w in g]
        y = [100 * (w["generowanie_tps"] / srednie[w["rozmiar"]] - 1) for w in g]
        if len(set(x)) > 1:
            nachylenie = statistics.linear_regression(x, y).slope
            status = "OK" if abs(nachylenie) <= 0.3 else "UWAGA: dryf"
            print(f"  {kid}: średnia temp. {temp_konf[kid]:.1f}°C, dryf generowania "
                  f"{nachylenie:+.2f}% na rundę -> {status}")
    if len(temp_konf) > 1:
        roznica = max(temp_konf.values()) - min(temp_konf.values())
        status = "OK" if roznica <= 2 else "UWAGA: konfiguracje mierzone w różnych temperaturach"
        print(f"  Rozrzut średnich temperatur między konfiguracjami: {roznica:.1f}°C -> {status}")

    ilorazy_e4(ok)

    # Kontrola ucinania promptu: liczba tokenów powinna rosnąć liniowo z liczbą wpisów (wniosek W13).
    for kid in sorted({w["konfiguracja"] for w in ok}):
        tok = {}
        for r in "SML":
            v = [w["tokeny_promptu"] for w in ok
                 if w["konfiguracja"] == kid and w["rozmiar"] == r and w["tokeny_promptu"]]
            if v:
                tok[r] = statistics.fmean(v)
        if {"S", "M", "L"} <= tok.keys():
            sm = (tok["M"] - tok["S"]) / (ROZMIARY["M"] - ROZMIARY["S"])
            sl = (tok["L"] - tok["S"]) / (ROZMIARY["L"] - ROZMIARY["S"])
            status = "OK" if abs(sl - sm) / sm <= 0.15 else "UWAGA: prompt L prawdopodobnie UCIĘTY!"
            print(f"Kontrola liniowości {kid}: {sm:.1f} tok/wpis (S-M), {sl:.1f} tok/wpis (S-L) -> {status}")


def srednia_ci(v):
    """(średnia, połowa szerokości 95% CI t-Studenta)"""
    if len(v) < 2:
        return (v[0] if v else None), None
    return statistics.fmean(v), T_975.get(len(v) - 1, 1.96) * statistics.stdev(v) / len(v) ** 0.5


def ilorazy_e4(ok):
    """E4: iloraz num_gpu 99 / przydział domyślny dla par pomiarów z tej samej rundy i rozmiaru."""
    pary = [(x, d) for d, x in WARIANTY_DOMYSLNE.items() if any(w["konfiguracja"] == d for w in ok)]
    if not pary:
        return
    print("\nE4: ilorazy sparowane (ta sama runda i rozmiar), średnia ± połowa 95% CI:")
    print("  generowanie i prefill: tok/s przy num_gpu 99 / tok/s przy przydziale domyślnym (>1 = 99 szybszy)")
    print("  TTFT i czas całkowity: przydział domyślny / num_gpu 99 (>1 = domyślny wolniejszy)")
    miary = [("generowanie_tps", False), ("prefill_tps", False), ("ttft_ms_klient", True),
             ("calkowity_ms_klient", True)]
    for x, d in pary:
        po_kluczu = {(w["konfiguracja"], w["runda"], w["rozmiar"]): w for w in ok}
        gpu_d = [w["udzial_gpu_proc"] for w in ok if w["konfiguracja"] == d and w["udzial_gpu_proc"] is not None]
        vram = {k: max((w["vram_max_mib"] or 0) for w in ok if w["konfiguracja"] == k) for k in (x, d)}
        print(f"  {x} vs {d}: udział GPU w {d} {min(gpu_d, default='?')}-{max(gpu_d, default='?')}%, "
              f"VRAM maks. {vram[x]:.0f} vs {vram[d]:.0f} MiB")
        for rozmiar in ["S", "M", "L", "razem"]:
            opis = []
            for miara, odwrotny in miary:
                v = []
                for (k, runda, r), w in po_kluczu.items():
                    if k != x or (rozmiar != "razem" and r != rozmiar):
                        continue
                    wd = po_kluczu.get((d, runda, r))
                    if wd and w[miara] and wd[miara]:
                        v.append(wd[miara] / w[miara] if odwrotny else w[miara] / wd[miara])
                sr, pol = srednia_ci(v)
                if sr is not None:
                    opis.append(f"{miara.split('_')[0]} {sr:.3f}" + (f"±{pol:.3f}" if pol is not None else "")
                                + f" (n={len(v)})")
            if opis:
                print(f"    {rozmiar:<5} " + " | ".join(opis))


if __name__ == "__main__":
    main()
