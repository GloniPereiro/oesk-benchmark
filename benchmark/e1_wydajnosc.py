#!/usr/bin/env python3
"""
E1 - Benchmark wydajności lokalnych modeli LLM w Ollamie.
Projekt OESK: Qwen 3.5 4B vs Bielik v3 4.5B (Q4_K_M i Q8_0).

Co mierzy (dla każdej konfiguracji i każdej długości promptu):
  - prefill [tok/s]          - szybkość przetwarzania promptu
  - generowanie [tok/s]      - szybkość generowania odpowiedzi
  - TTFT [ms]                - czas do pierwszego tokenu (mierzony po stronie klienta)
  - VRAM [MiB], moc [W], temperatura, taktowanie GPU (nvidia-smi w tle)
  - energia na token [J/tok] - energia GPU w fazie generowania / liczba tokenów

Uruchomienie (aktywne .venv, folder oesk, Ollama działa w tle):
    python benchmark/e1_wydajnosc.py --test     # szybki test: rozmiar S, 2 powtórzenia
    python benchmark/e1_wydajnosc.py            # pełny pomiar
    python benchmark/e1_wydajnosc.py --konfiguracje Q4 B4 --powtorzenia 5

Wyniki (folder results/):
    e1_<data>_pomiary.csv   - jeden wiersz = jeden pomiar
    e1_<data>_surowe.jsonl  - pełne odpowiedzi API (do audytu)
    e1_<data>_meta.json     - wersje oprogramowania i ustawienia
"""

import argparse
import csv
import json
import platform
import random
import statistics
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import requests

# 127.0.0.1 zamiast "localhost": na Windows "localhost" najpierw próbuje IPv6 (::1),
# na którym Ollama nie nasłuchuje - każde zapytanie traciło ~2 s (wykryte w kalibracji).
OLLAMA = "http://127.0.0.1:11434"

# ---------------------------------------------------------------------------
# Konfiguracje testowe. think=None oznacza model bez trybu myślenia
# (parametr "think" nie jest wtedy w ogóle wysyłany).
# Q4T (Qwen z myśleniem) nie występuje w E1: tryb myślenia nie zmienia
# szybkości prefill/generowania, tylko liczbę tokenów - badamy go w E2.
# ---------------------------------------------------------------------------
KONFIGURACJE = {
    "Q4": {"model": "qwen3.5:4b", "rodzina": "Qwen", "kwantyzacja": "Q4_K_M", "think": False},
    "Q8": {"model": "qwen3.5:4b-q8_0", "rodzina": "Qwen", "kwantyzacja": "Q8_0", "think": False},
    "B4": {"model": "bielik-4.5b-v3:q4_K_M", "rodzina": "Bielik", "kwantyzacja": "Q4_K_M", "think": None},
    "B8": {"model": "SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0", "rodzina": "Bielik", "kwantyzacja": "Q8_0", "think": None},
}

# Te same parametry dla wszystkich konfiguracji (decyzje z plan-projektu.md).
OPCJE = {
    "temperature": 0,
    "seed": 42,
    "num_ctx": 4096,
    "num_predict": 256,
    "num_gpu": 99,  # wszystkie warstwy na GPU
}

# Długość promptu = liczba wpisów w syntetycznym dzienniku zdarzeń.
# Rzeczywistą liczbę tokenów zapisujemy z odpowiedzi API (każdy model ma inny tokenizer).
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
# Monitor GPU: nvidia-smi w osobnym procesie, próbki zbierane w wątku.
# ---------------------------------------------------------------------------
class MonitorGPU:
    POLA = ["power.draw", "memory.used", "utilization.gpu", "temperature.gpu", "clocks.sm", "power.limit"]
    KLUCZE = ["moc_w", "vram_mib", "util_proc", "temp_c", "zegar_mhz", "limit_mocy_w"]

    def __init__(self, interwal_ms: int = 200):
        self.probki = []  # lista (czas_perf_counter, dict)
        self.blokada = threading.Lock()
        self.proc = subprocess.Popen(
            ["nvidia-smi", f"--query-gpu={','.join(self.POLA)}",
             "--format=csv,noheader,nounits", "-lms", str(interwal_ms)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        self.watek = threading.Thread(target=self._czytaj, daemon=True)
        self.watek.start()

    def _czytaj(self):
        for linia in self.proc.stdout:
            wartosci = [w.strip() for w in linia.split(",")]
            if len(wartosci) != len(self.KLUCZE):
                continue
            probka = {}
            for k, w in zip(self.KLUCZE, wartosci):
                try:
                    probka[k] = float(w)
                except ValueError:
                    probka[k] = None  # np. "[N/A]"
            with self.blokada:
                self.probki.append((time.perf_counter(), probka))

    def okno(self, t0: float, t1: float) -> list:
        with self.blokada:
            w = [p for t, p in self.probki if t0 <= t <= t1]
            if not w and self.probki:  # okno krótsze niż interwał: najbliższa próbka
                srodek = (t0 + t1) / 2
                w = [min(self.probki, key=lambda tp: abs(tp[0] - srodek))[1]]
        return w

    @staticmethod
    def srednia(probki, klucz):
        v = [p[klucz] for p in probki if p.get(klucz) is not None]
        return round(statistics.fmean(v), 2) if v else None

    @staticmethod
    def maks(probki, klucz):
        v = [p[klucz] for p in probki if p.get(klucz) is not None]
        return max(v) if v else None

    @staticmethod
    def mini(probki, klucz):
        v = [p[klucz] for p in probki if p.get(klucz) is not None]
        return min(v) if v else None

    def stop(self):
        self.proc.terminate()


# ---------------------------------------------------------------------------
# Stan zasilania GPU. W laptopie limit mocy GPU ustawia platforma (tryb zasilania
# Windows, aplikacja producenta, praca na baterii). Kalibracja 2026-11-23 wykazała
# spadek limitu z 60 W do 40 W i generowania z ~64 do ~37 tok/s przy tej samej temperaturze.
# ---------------------------------------------------------------------------
def stan_zasilania_gpu():
    pola = ["power.limit", "power.default_limit", "power.max_limit", "temperature.gpu", "pstate"]
    try:
        wynik = subprocess.run(["nvidia-smi", f"--query-gpu={','.join(pola)}",
                                "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=15).stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    wartosci = [w.strip() for w in wynik.splitlines()[0].split(",")] if wynik else []
    if len(wartosci) != len(pola):
        return None
    stan = {}
    for k, w in zip(["limit_w", "limit_domyslny_w", "limit_max_w", "temp_c", "pstate"], wartosci):
        try:
            stan[k] = float(w)
        except ValueError:
            stan[k] = w
    return stan


def limit_obnizony(limit, domyslny):
    return isinstance(limit, float) and isinstance(domyslny, float) and limit < 0.95 * domyslny


# ---------------------------------------------------------------------------
# Komunikacja z Ollamą
# ---------------------------------------------------------------------------
def api_get(sciezka):
    r = requests.get(f"{OLLAMA}{sciezka}", timeout=30)
    r.raise_for_status()
    return r.json()


def zaladowane_modele():
    return api_get("/api/ps").get("models", [])


def wyladuj_wszystkie():
    for m in zaladowane_modele():
        requests.post(f"{OLLAMA}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=60)
    for _ in range(60):
        if not zaladowane_modele():
            return
        time.sleep(0.5)
    print("  UWAGA: nie udało się wyładować wszystkich modeli z pamięci.")


def udzial_gpu(model: str):
    for m in zaladowane_modele():
        if m.get("name") == model or m.get("model") == model:
            if m.get("size"):
                return round(100 * m.get("size_vram", 0) / m["size"], 1)
    return None


def zapytanie(konf: dict, prompt: str):
    """Wysyła zapytanie w trybie strumieniowym. Zwraca (statystyki_serwera, tekst, czasy_klienta)."""
    payload = {"model": konf["model"], "prompt": prompt, "stream": True,
               "options": OPCJE, "keep_alive": "15m"}
    if konf["think"] is not None:
        payload["think"] = konf["think"]

    t_start = time.perf_counter()
    t_pierwszy = None
    tekst = []
    koniec = {}
    with requests.post(f"{OLLAMA}/api/generate", json=payload, stream=True, timeout=600) as r:
        r.raise_for_status()
        for linia in r.iter_lines():
            if not linia:
                continue
            fragment = json.loads(linia)
            if "error" in fragment:
                raise RuntimeError(fragment["error"])
            if fragment.get("response"):
                if t_pierwszy is None:
                    t_pierwszy = time.perf_counter()
                tekst.append(fragment["response"])
            if fragment.get("done"):
                koniec = fragment
    t_koniec = time.perf_counter()
    if t_pierwszy is None:
        t_pierwszy = t_koniec
    return koniec, "".join(tekst), (t_start, t_pierwszy, t_koniec)


def na_tps(liczba, czas_ns):
    return round(liczba / (czas_ns / 1e9), 2) if liczba and czas_ns else None


# ---------------------------------------------------------------------------
# Główna pętla pomiarowa
# ---------------------------------------------------------------------------
def metadane(args):
    meta = {
        "data_startu": datetime.now().isoformat(timespec="seconds"),
        "ollama": api_get("/api/version").get("version"),
        "python": sys.version.split()[0],
        "system": platform.platform(),
        "procesor": platform.processor(),
        "opcje_modelu": OPCJE,
        "rozmiary_wpisy": ROZMIARY,
        "seed_tresci": SEED_TRESCI,
        "powtorzenia": args.powtorzenia,
        "rozgrzewka": args.rozgrzewka,
        "przerwa_s": args.przerwa,
        "konfiguracje": {k: KONFIGURACJE[k] for k in args.konfiguracje},
    }
    try:
        gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total,power.limit",
                              "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()
        meta["gpu"] = gpu
    except FileNotFoundError:
        meta["gpu"] = None
    return meta


KOLUMNY = ["czas", "konfiguracja", "model", "rodzina", "kwantyzacja", "rozmiar", "powtorzenie",
           "tokeny_promptu", "tokeny_odpowiedzi", "done_reason",
           "load_ms", "prefill_ms", "prefill_tps", "generowanie_ms", "generowanie_tps",
           "ttft_ms_klient", "calkowity_ms_klient", "calkowity_ms_serwer",
           "udzial_gpu_proc", "vram_max_mib", "moc_srednia_w", "moc_generowanie_w",
           "energia_generowanie_j", "j_na_token", "util_srednie_proc", "temp_max_c", "zegar_sredni_mhz",
           "limit_mocy_min_w", "uwagi"]


def main():
    p = argparse.ArgumentParser(description="E1 - benchmark wydajności (OESK)")
    p.add_argument("--konfiguracje", nargs="+", default=list(KONFIGURACJE), choices=list(KONFIGURACJE))
    p.add_argument("--rozmiary", nargs="+", default=list(ROZMIARY), choices=list(ROZMIARY))
    p.add_argument("--powtorzenia", type=int, default=10)
    p.add_argument("--rozgrzewka", type=int, default=2, help="liczba odrzucanych zapytań na start")
    p.add_argument("--przerwa", type=float, default=1.0, help="przerwa między zapytaniami [s]")
    p.add_argument("--test", action="store_true", help="szybki test: rozmiar S, 2 powtórzenia, 1 rozgrzewka")
    p.add_argument("--ignoruj-limit-mocy", action="store_true",
                   help="uruchom mimo obniżonego limitu mocy GPU (np. celowy test trybu oszczędnego)")
    args = p.parse_args()
    if args.test:
        args.rozmiary, args.powtorzenia, args.rozgrzewka = ["S"], 2, 1

    folder = Path(__file__).resolve().parent.parent / "results"
    folder.mkdir(exist_ok=True)
    znacznik = datetime.now().strftime("%Y%m%d_%H%M%S") + ("_test" if args.test else "")
    plik_csv = folder / f"e1_{znacznik}_pomiary.csv"
    plik_jsonl = folder / f"e1_{znacznik}_surowe.jsonl"
    plik_meta = folder / f"e1_{znacznik}_meta.json"

    try:
        meta = metadane(args)
    except requests.ConnectionError:
        sys.exit("BŁĄD: Ollama nie odpowiada na http://localhost:11434 - uruchom Ollamę i spróbuj ponownie.")
    zasilanie = stan_zasilania_gpu()
    meta["zasilanie_start"] = zasilanie
    plik_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Ollama {meta['ollama']} | GPU: {meta['gpu']}")
    if zasilanie:
        print(f"Limit mocy GPU: {zasilanie['limit_w']} W (domyślny {zasilanie['limit_domyslny_w']} W, "
              f"maks. {zasilanie['limit_max_w']} W)")
        if limit_obnizony(zasilanie["limit_w"], zasilanie["limit_domyslny_w"]):
            print("\nUWAGA: limit mocy GPU jest OBNIŻONY względem domyślnego!\n"
                  "Sprawdź: zasilacz podłączony, tryb zasilania Windows 'Najlepsza wydajność',\n"
                  "tryb wydajności w aplikacji producenta laptopa.")
            if not args.ignoruj_limit_mocy:
                sys.exit("Przerwano. Aby mimo to uruchomić pomiar, dodaj --ignoruj-limit-mocy.")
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

                for i in range(args.rozgrzewka):
                    print(f"  rozgrzewka {i + 1}/{args.rozgrzewka} ...", end=" ", flush=True)
                    zapytanie(konf, zbuduj_prompt("M"))
                    print("ok")

                gpu = udzial_gpu(konf["model"])
                print(f"  udział GPU wg Ollamy: {gpu}%")
                if gpu is not None and gpu < 100:
                    print("  UWAGA: model nie mieści się w całości na GPU - wyniki nieporównywalne!")

                # Kolejność pomiarów losowa (stały seed), żeby rozmiary przeplatały się w czasie
                # i dryf temperatury nie faworyzował żadnego rozmiaru.
                zadania = [(r, n + 1) for r in args.rozmiary for n in range(args.powtorzenia)]
                random.Random(42).shuffle(zadania)

                for idx, (rozmiar, nr) in enumerate(zadania, 1):
                    time.sleep(args.przerwa)
                    prompt = zbuduj_prompt(rozmiar)
                    s, tekst, (t0, t1, t2) = zapytanie(konf, prompt)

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
                          f"TTFT {w['ttft_ms_klient']} ms, {w['j_na_token']} J/tok, "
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
    obnizone = [w for w in wiersze if "limit_mocy_obnizony" in w["uwagi"]]
    if obnizone:
        print(f"\nUWAGA: {len(obnizone)} z {len(wiersze)} pomiarów wykonano przy obniżonym limicie mocy GPU.")
    print(f"\nZapisano: {plik_csv.name}, {plik_jsonl.name}, {plik_meta.name}")


def podsumowanie(wiersze):
    if not wiersze:
        return
    print("\n=== PODSUMOWANIE (średnia ± odchylenie standardowe) ===")
    print(f"{'konf':<5}{'rozm':<5}{'n':>3} {'tok.promptu':>11} {'prefill tok/s':>16} "
          f"{'gen tok/s':>14} {'TTFT ms':>14} {'J/tok':>12} {'VRAM max':>9}")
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
              f"{ms([w['ttft_ms_klient'] for w in g]):>14} "
              f"{ms([w['j_na_token'] * 1000 if w['j_na_token'] else None for w in g]):>12} "
              f"{vram:>9.0f}")
    print("(J/tok w tabeli podano w mJ/tok)")

    # Kontrola ucinania promptu: liczba tokenów powinna rosnąć liniowo z liczbą wpisów.
    # Jeśli tokeny na wpis dla M lub L odbiegają od wartości z pary S-M o >15%, prompt był ucięty.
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
