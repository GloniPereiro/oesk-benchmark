# Wyniki E1: przebieg 1 (2026-11-23 20:13–20:44)

Pliki: `results/e1_20261123_201327_*`. 4 konfiguracje × 3 rozmiary × 10 pomiarów = 120. Wszystkie odpowiedzi doszły do 256 tokenów (`done_reason=length`), błędów nie było, GPU w 100%, moc ~40 W (stan ustalony).

**Status: przebieg pilotażowy, nie wynik końcowy.** Został uruchomiony starszą wersją skryptu, bez poprawek W18 i W19 (patrz W20). Przyczyna: poprawiony skrypt został zapisany w `Claude outputs/e1_wydajnosc.py` i nie trafił do `benchmark/`.

## Wyniki (średnia; generowanie z 95% CI)

| Konf. | Rozmiar | Tokeny promptu | Prefill [tok/s] | Generowanie [tok/s] | TTFT [ms] | VRAM [MiB] | J/tok | Temp. [°C] |
|---|---|---|---|---|---|---|---|---|
| Q4 | S | 264 | 1259 | 32,77 ± 0,36 | 285 | 3929 | 1,19 | 72–75 |
| Q4 | M | 1482 | 1533 | 32,84 ± 0,30 | 1030 | 3928 | 1,22 | 72–74 |
| Q4 | L | 3353 | 1518 | 32,17 ± 0,37 | 2277 | 3929 | 1,24 | 72–75 |
| Q8 | S | 262 | 1151 | 24,38 ± 0,10 | 295 | 5677 | 1,61 | 76–77 |
| Q8 | M | 1482 | 1417 | 24,37 ± 0,11 | 1103 | 5677 | 1,64 | 76–77 |
| Q8 | L | 3353 | 1431 | 24,05 ± 0,12 | 2407 | 5677 | 1,66 | 76–77 |
| B4 | S | 236 | 1170 | 29,89 ± 0,02 | 267 | 3327 | 1,31 | 78 |
| B4 | M | 1336 | 1063 | 29,32 ± 0,03 | 1312 | 3327 | 1,36 | 78 |
| B4 | L | 2998 | 1038 | 28,73 ± 0,02 | 2947 | 3327 | 1,39 | 78 |
| B8 | S | 234 | 1133 | 22,84 ± 0,03 | 273 | 5377 | 1,72 | 78 |
| B8 | M | 1333 | 1009 | 22,57 ± 0,02 | 1378 | 5377 | 1,77 | 78 |
| B8 | L | 2995 | 986 | 22,24 ± 0,02 | 3105 | 5377 | 1,80 | 78 |

## Co się potwierdziło

- **W12 naprawione:** TTFT dla S spadł z ~2500 ms (kalibracja) do ~270–295 ms.
- **W13 naprawione:** L mieści się w `num_ctx` (Qwen 3353 + 256, Bielik 2995 + 256 < 4096). Liniowość: Qwen ~46,1 tok/wpis, Bielik ~41,2 tok/wpis (Bielik o ~11% mniej tokenów na ten sam tekst, W14).
- **W15 wyjaśnione:** spadek generowania Bielika na długim kontekście (45,6 tok/s w kalibracji) wynikał z przekroczenia `num_ctx`. Teraz L vs S to tylko −4% (B4) i −2% (Q4).
- Spadek Q4 → Q8 w stanie ustalonym: Qwen 1,35×, Bielik 1,30× (w boost 1,40× i 1,37×, W10).
- Prefill Qwena jest szybszy także po uwzględnieniu tokenizera: prompt L przetworzony w 2,21 s (Q4) vs 2,89 s (B4).
- Zapas VRAM Q8 przy `num_ctx 4096`: Qwen ~460 MiB, Bielik ~760 MiB.

## W20. Błąd systematyczny przebiegu 1: kolejność blokowa i niepełna równowaga termiczna

- Konfiguracje mierzone blokami (Q4 → Q8 → B4 → B8), a nie przeplatane w rundach. Temperatura w trakcie pomiaru: Q4 72–75°C, Q8 76–77°C, B4 i B8 78°C.
- Rozgrzewka Q4 zakończyła się po 96 s przy 72°C (kryterium ±5% tok/s spełnione, ale temperatura nadal rosła). W trakcie pomiarów Q4 generowanie spadało o **0,34 tok/s na minutę**, korelacja z temperaturą r = −0,96…−0,99. Bielik przy 78°C był stabilny (dryf ~0).
- Skutek: **Q4 jest uprzywilejowany**. Różnica Q4 vs B4 (32,8 vs 29,3 tok/s, +12%) jest częściowo efektem temperatury, a nie modelu. Przy spadku ~0,5 tok/s na °C (Q4, 72→75°C) Q4 w 78°C dawałby szacunkowo ~30–31 tok/s.
- Przedziały ufności są bardzo wąskie (±0,02–0,4 tok/s), ale mierzą tylko rozrzut losowy. Błąd systematyczny (temperatura) jest o rząd wielkości większy. Wniosek do raportu: wąski CI nie oznacza poprawnego wyniku.
- Parametry próbkowania nadal z Modelfile (Qwen `presence_penalty 1.5`, Bielik bez kary) — poprawka W19 nie była w skrypcie. Na szybkość wpływ prawdopodobnie znikomy, ale porównanie nie spełnia założenia „identyczne parametry”.

**Decyzja:** przebieg 1 zostaje w repozytorium jako pilotaż (ilustracja W20 w raporcie). Pomiar końcowy E1 nową wersją skryptu (W21).

## W21. Skrypt E1 v2 (wdrożony 2026-11-23 wieczorem)

Zmiany w `benchmark/e1_wydajnosc.py` i `benchmark/wspolne.py`:

| Zmiana | Szczegóły |
|---|---|
| Parametry próbkowania (W19) | `OPCJE_BAZOWE` zawiera jawnie `top_k 40`, `top_p 0.95`, `min_p 0`, `repeat_penalty 1.1`, `repeat_last_n 64`, `presence_penalty 0`, `frequency_penalty 0`. Dotyczy też E5. |
| Obsługa błędów | `BladGenerowania`: błąd zapisany w kolumnie `blad` i w `_meta.json` (`bledy`), pomiar pominięty w średnich. 5 błędów z rzędu = przerwanie (np. Ollama padła). |
| Równowaga termiczna | Kryterium zaostrzone względem planu: **trend temperatury ≤1°C w 120 s** (średnia z ostatnich 20 s minus średnia z 20 s sprzed 120 s) oraz 3 zapytania w ±5% tok/s, min. 180 s, maks. 900 s. Powód: `nvidia-smi` podaje pełne stopnie, a dryf z W20 (~0,6°C/min) przeszedłby kryterium „rozpiętość ≤1°C w 60 s”. |
| Przeplatanie (W18) | 10 rund; runda = każda konfiguracja raz, po 1 pomiarze S, M, L (kolejność rozmiarów losowana, seed 42). Kolejność konfiguracji rotuje: Q4→B4→Q8→B8, B4→Q8→B8→Q4, … |
| Zmiana modelu | wyładowanie, wczytanie, zapytanie dogrzewające (128 tok, nie mierzone), powtarzane maks. 3×, jeśli GPU ostygło o >2°C względem temperatury równowagi. |
| Nowe kolumny | `runda`, `temp_przed_c`, `zegar_pamieci_sredni_mhz` (`clocks.mem`), `dogrzewania`, `blad` |
| Meta | `opis_warunkow` (parametr `--opis`), `kolejnosc_rund`, `temp_rownowagi_c`, `moc_ustalona_w`, `przerwano` |
| Podsumowanie | 95% CI (t-Studenta), dryf generowania na rundę dla każdej konfiguracji (próg ±0,3%/rundę), rozrzut średnich temperatur między konfiguracjami (próg 2°C) |

Skrypt przetestowany na atrapie Ollamy i `nvidia-smi` (rotacja rund, zapis błędu, nowe kolumny, podsumowanie). Szacowany czas pełnego przebiegu: rozgrzewka 3–15 min + 40 segmentów po ~1 min, łącznie ok. 50–60 min.

### Procedura przebiegu 2 (w pracy, 2026-11-24)

1. Zasilacz podłączony, tryb zasilania Windows „Najlepsza wydajność”, laptop na twardym, płaskim podłożu (wloty powietrza odsłonięte), pozostałe programy obciążające GPU zamknięte.
2. Zanotować temperaturę otoczenia (jeśli jest termometr) i wpisać ją do `--opis`.
3. `.venv\Scripts\activate`, Ollama działa.
4. `python benchmark\e1_wydajnosc.py --test` (ok. 1 min, sprawdzenie, czy wszystko działa).
5. `python benchmark\e1_wydajnosc.py --opis "praca, biurko, otoczenie ~XX°C"`.
6. Nie używać laptopa do innych zadań w trakcie pomiaru.

Inne miejsce niż przebieg 1 oznacza inną temperaturę otoczenia, więc wyników przebiegu 1 i 2 nie porównujemy wprost: przebieg 2 jest pomiarem końcowym, a przebieg 1 tylko ilustracją W20.
