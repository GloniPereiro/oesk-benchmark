#!/usr/bin/env python3
"""
E5 - Boost vs stan ustalony: jak szybkość generowania zmienia się w czasie ciągłego obciążenia.
Projekt OESK: Qwen 3.5 4B vs Bielik v3 4.5B.

Obserwacja z E1 (wnioski W16-W17): GPU laptopa pracuje ~30 s z mocą ~60 W (boost),
potem platforma obniża limit do ~40 W i generowanie spada z ~64 do ~36 tok/s.
E5 rejestruje ten przebieg jako szereg czasowy z rozdzielczością 1 s.

Procedura dla każdej konfiguracji:
  1. wyładowanie modeli, wczytanie badanego modelu (krótkie zapytanie),
  2. chłodzenie: czekanie, aż temperatura GPU spadnie do --temp-start (start z "zimnego" GPU),
  3. ciągła generacja bez przerw przez --czas-s sekund,
  4. zliczanie tokenów strumienia w oknach 1 s + próbki nvidia-smi co 200 ms.

Uruchomienie (aktywne .venv, folder oesk):
    python benchmark/e5_boost_vs_ustalony.py --test     # 15 s, bez chłodzenia
    python benchmark/e5_boost_vs_ustalony.py            # Q4 i B4, po 300 s

Wyniki (folder results/):
    e5_<data>_szereg.csv     - szereg czasowy (1 wiersz = 1 sekunda)
    e5_<data>_zapytania.csv  - pojedyncze zapytania (kontrola zliczania tokenów)
    e5_<data>_meta.json      - ustawienia, zasilanie, podsumowanie faz
    e5_<data>_wykres.png     - wykres tok/s, mocy i temperatury w czasie
"""

import argparse
import csv
import json
import statistics
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import requests

from wspolne import (KONFIGURACJE, OPCJE_BAZOWE, MonitorGPU, kontrola_zasilania, metadane_bazowe,
                     stan_zasilania_gpu, wyladuj_wszystkie, zapytanie_strumien)

KONFIGURACJE_E5 = ["Q4", "Q8", "B4", "B8"]
OPCJE = {**OPCJE_BAZOWE, "num_predict": 1024}

# Kolory serii wspólne dla wszystkich wykresów projektu: Qwen = niebieski, Bielik = pomarańczowy.
KOLORY = {"Qwen": "#2a78d6", "Bielik": "#eb6834"}


def prompt_dlugi():
    return (f"[ID zapytania: {uuid.uuid4()}]\n"
            "Napisz bardzo obszerny, szczegółowy poradnik dla nowego technika systemów monitoringu "
            "wizyjnego. Omów kolejno: dobór kamer, okablowanie, zasilanie PoE, konfigurację rejestratora, "
            "sieć lokalną, archiwizację nagrań, konserwację i typowe awarie. Każdy rozdział rozwiń w kilku "
            "akapitach.")


def chlodzenie(monitor, temp_start, max_s):
    t0 = time.perf_counter()
    while True:
        temp = monitor.ostatnia().get("temp_c")
        if temp is not None and temp <= temp_start:
            print(f"  temperatura GPU {temp}°C <= {temp_start}°C - start")
            return temp, round(time.perf_counter() - t0)
        if time.perf_counter() - t0 > max_s:
            print(f"  UWAGA: GPU nie ostygło do {temp_start}°C w {max_s} s (jest {temp}°C) - start mimo to")
            return temp, round(time.perf_counter() - t0)
        print(f"  chłodzenie: {temp}°C (cel {temp_start}°C), {round(time.perf_counter() - t0)} s", end="\r")
        time.sleep(5)


def przebieg(kid, monitor, czas_s):
    konf = KONFIGURACJE[kid]
    znaczniki = []  # czasy kolejnych fragmentów odpowiedzi (≈ tokenów)
    zapytania = []
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < czas_s:
        przed = len(znaczniki)
        s, _, (a, b, c) = zapytanie_strumien(konf, prompt_dlugi(), OPCJE, na_token=znaczniki.append)
        z = {"konfiguracja": kid, "start_s": round(a - t0, 2), "koniec_s": round(c - t0, 2),
             "fragmenty": len(znaczniki) - przed, "eval_count": s.get("eval_count"),
             "generowanie_tps": round(s["eval_count"] / (s["eval_duration"] / 1e9), 2)
             if s.get("eval_count") and s.get("eval_duration") else None}
        zapytania.append(z)
        print(f"  zapytanie {len(zapytania)}: {z['start_s']}-{z['koniec_s']} s, "
              f"{z['eval_count']} tok, {z['generowanie_tps']} tok/s")
    t_konca = time.perf_counter()

    szereg = []
    for i in range(int(t_konca - t0)):  # tylko pełne sekundy
        a, b = t0 + i, t0 + i + 1
        probki = [p for _, p in monitor.okno_z_czasem(a, b)]
        szereg.append({
            "konfiguracja": kid, "rodzina": konf["rodzina"], "kwantyzacja": konf["kwantyzacja"],
            "t_s": i, "tok_s": sum(a <= t < b for t in znaczniki),
            "moc_w": MonitorGPU.srednia(probki, "moc_w"), "temp_c": MonitorGPU.srednia(probki, "temp_c"),
            "zegar_mhz": MonitorGPU.srednia(probki, "zegar_mhz"),
            "limit_mocy_w": MonitorGPU.srednia(probki, "limit_mocy_w"),
            "util_proc": MonitorGPU.srednia(probki, "util_proc"),
        })
    return szereg, zapytania


def analiza_faz(szereg, boost_s=20, ustalony_s=60):
    """Średnie dla początku (boost) i końca (stan ustalony) oraz moment spadku."""
    def srednia(lista, k):
        v = [x[k] for x in lista if x[k] is not None]
        return round(statistics.fmean(v), 2) if v else None

    # pierwsze sekundy mogą zawierać prefill - pomijamy sekundy z zerową liczbą tokenów
    aktywne = [x for x in szereg if x["tok_s"] > 0]
    if len(aktywne) < boost_s + ustalony_s:
        return {"uwaga": "za krótki przebieg do analizy faz"}
    poczatek, koniec = aktywne[:boost_s], aktywne[-ustalony_s:]
    boost, ustal = srednia(poczatek, "tok_s"), srednia(koniec, "tok_s")
    prog = (boost + ustal) / 2
    spadek = None
    for i in range(len(aktywne) - 4):
        if statistics.fmean(x["tok_s"] for x in aktywne[i:i + 5]) < prog:
            spadek = aktywne[i]["t_s"]
            break
    return {"boost_tok_s": boost, "boost_moc_w": srednia(poczatek, "moc_w"),
            "boost_temp_c": srednia(poczatek, "temp_c"),
            "ustalony_tok_s": ustal, "ustalony_moc_w": srednia(koniec, "moc_w"),
            "ustalony_temp_c": srednia(koniec, "temp_c"),
            "spadek_wydajnosci_proc": round(100 * (1 - ustal / boost), 1) if boost else None,
            "moment_spadku_s": spadek}


def wykres(szereg, plik):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("Brak matplotlib - pomijam wykres.")
        return
    # Trzy osobne panele zamiast wykresu z dwiema osiami Y (różne jednostki).
    fig, osie = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    panele = [("tok_s", "Generowanie [tok/s]"), ("moc_w", "Moc GPU [W]"), ("temp_c", "Temperatura GPU [°C]")]
    for kid in dict.fromkeys(x["konfiguracja"] for x in szereg):
        dane = [x for x in szereg if x["konfiguracja"] == kid]
        kolor = KOLORY.get(dane[0]["rodzina"], "#555555")
        styl = "-" if dane[0]["kwantyzacja"] == "Q4_K_M" else "--"
        for os_, (k, _) in zip(osie, panele):
            punkty = [(x["t_s"], x[k]) for x in dane if x[k] is not None]
            if punkty:
                os_.plot(*zip(*punkty), color=kolor, linestyle=styl, linewidth=1.5,
                         label=f"{kid} ({dane[0]['rodzina']} {dane[0]['kwantyzacja']})")
    for os_, (_, tytul) in zip(osie, panele):
        os_.set_ylabel(tytul, color="#444444")
        os_.grid(True, color="#e6e6e6", linewidth=0.6)
        os_.spines[["top", "right"]].set_visible(False)
        os_.tick_params(colors="#666666")
        os_.set_ylim(bottom=0)
    osie[0].legend(frameon=False, loc="upper right")
    osie[0].set_title("E5: boost vs stan ustalony - ciągła generacja na RTX 3060 Laptop (6 GB)", loc="left")
    osie[-1].set_xlabel("Czas od startu obciążenia [s]", color="#444444")
    fig.tight_layout()
    fig.savefig(plik, dpi=150)
    print(f"Wykres: {plik.name}")


def main():
    p = argparse.ArgumentParser(description="E5 - boost vs stan ustalony (OESK)")
    p.add_argument("--konfiguracje", nargs="+", default=["Q4", "B4"], choices=KONFIGURACJE_E5)
    p.add_argument("--czas-s", type=float, default=300, help="czas ciągłej generacji na konfigurację [s]")
    p.add_argument("--temp-start", type=float, default=50, help="temperatura GPU, od której zaczynamy [°C]")
    p.add_argument("--chlodzenie-max-s", type=float, default=900, help="maks. czas oczekiwania na ostygnięcie [s]")
    p.add_argument("--test", action="store_true", help="szybki test: 15 s, bez chłodzenia")
    p.add_argument("--ignoruj-limit-mocy", action="store_true")
    args = p.parse_args()
    if args.test:
        args.czas_s, args.temp_start = 15, 200

    folder = Path(__file__).resolve().parent.parent / "results"
    folder.mkdir(exist_ok=True)
    znacznik = datetime.now().strftime("%Y%m%d_%H%M%S") + ("_test" if args.test else "")
    pliki = {k: folder / f"e5_{znacznik}_{k}" for k in
             ["szereg.csv", "zapytania.csv", "meta.json", "wykres.png"]}

    try:
        meta = metadane_bazowe()
    except requests.ConnectionError:
        sys.exit("BŁĄD: Ollama nie odpowiada na http://127.0.0.1:11434 - uruchom Ollamę i spróbuj ponownie.")
    meta.update({"eksperyment": "E5", "opcje_modelu": OPCJE, "czas_s": args.czas_s,
                 "temp_start_c": args.temp_start, "konfiguracje": {k: KONFIGURACJE[k] for k in args.konfiguracje},
                 "chlodzenie": {}, "fazy": {}})
    print(f"Ollama {meta['ollama']} | GPU: {meta['gpu']}")
    meta["zasilanie_start"] = kontrola_zasilania(args.ignoruj_limit_mocy)

    monitor = MonitorGPU(interwal_ms=200)
    time.sleep(1)
    szereg_calosc, zapytania_calosc = [], []
    try:
        for kid in args.konfiguracje:
            konf = KONFIGURACJE[kid]
            print(f"\n=== {kid}: {konf['model']} ===")
            wyladuj_wszystkie()
            zapytanie_strumien(konf, "Cześć", {**OPCJE_BAZOWE, "num_predict": 1})  # wczytanie modelu
            temp, czekano = chlodzenie(monitor, args.temp_start, args.chlodzenie_max_s)
            meta["chlodzenie"][kid] = {"temp_startowa_c": temp, "czas_oczekiwania_s": czekano}
            print(f"  ciągła generacja przez {args.czas_s:.0f} s ...")
            szereg, zapytania = przebieg(kid, monitor, args.czas_s)
            szereg_calosc += szereg
            zapytania_calosc += zapytania
            meta["fazy"][kid] = analiza_faz(szereg)
            print(f"  fazy: {meta['fazy'][kid]}")
    except KeyboardInterrupt:
        print("\nPrzerwano - zapisuję zebrane dane.")
    finally:
        monitor.stop()
        meta["zasilanie_koniec"] = stan_zasilania_gpu()
        meta["data_konca"] = datetime.now().isoformat(timespec="seconds")

    for nazwa, dane in [("szereg.csv", szereg_calosc), ("zapytania.csv", zapytania_calosc)]:
        if dane:
            with open(pliki[nazwa], "w", newline="", encoding="utf-8") as f:
                zapis = csv.DictWriter(f, fieldnames=list(dane[0]))
                zapis.writeheader()
                zapis.writerows(dane)
    pliki["meta.json"].write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if szereg_calosc:
        wykres(szereg_calosc, pliki["wykres.png"])

    # Kontrola: liczba fragmentów strumienia powinna odpowiadać eval_count (1 fragment ≈ 1 token).
    odchylenia = [abs(z["fragmenty"] - z["eval_count"]) / z["eval_count"]
                  for z in zapytania_calosc if z["eval_count"]]
    if odchylenia:
        zle = sum(o > 0.05 for o in odchylenia)
        print(f"Kontrola zliczania: maks. różnica fragmenty/tokeny {100 * max(odchylenia):.1f}% "
              + ("-> OK" if not zle else f"-> UWAGA: {zle} zapytań >5%, tok/s w szeregu jest przybliżeniem"))
    print(f"\nZapisano: {', '.join(p.name for p in pliki.values() if p.exists())}")


if __name__ == "__main__":
    main()
