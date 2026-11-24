# Wyniki E1: przebieg 1 (2026-11-23 20:13–20:44)

Pliki: `results/e1_20261123_201327_*`. 4 konfiguracje × 3 rozmiary × 10 pomiarów = 120. Wszystkie odpowiedzi doszły do 256 tokenów (`done_reason=length`), błędów nie było, GPU w 100%, moc ~40 W (stan ustalony).

**Status: przebieg pilotażowy, nie wynik końcowy.** Został uruchomiony starszą wersją skryptu, bez poprawek W18 i W19 (patrz W20). Przyczyna: poprawiony skrypt został zapisany w `Claude outputs/e1_wydajnosc.py` i nie trafił do `benchmark/`. **Wynik końcowy: przebieg 2 (na końcu dokumentu).**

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

---

# Wyniki E1: przebieg 2, skrypt v2 (2026-11-24 08:58–09:37, praca)

Pliki: `results/e1_20261124_085842_*`. 10 rund × 4 konfiguracje × 3 rozmiary = 120 pomiarów. Wszystkie odpowiedzi doszły do 256 tokenów (`length`), 0 błędów, GPU w 100%, każda zmiana modelu wymagała 1 dogrzewania. Moc w trakcie generowania 39,9 ± 0,2 W, zegar pamięci stały 5501 MHz. Rozgrzewka (Q4) trwała 504 s i zakończyła się przy 75°C.

Uwaga do meta: pole `opis_warunkow` zostało z placeholderem `~XX°C`, więc temperatura otoczenia nie została zapisana.

## Wyniki (średnia ze 10 rund; generowanie z 95% CI)

| Konf. | Rozmiar | Tokeny promptu | Prefill [tok/s] | Generowanie [tok/s] | TTFT [ms] | Całkowity [s] | VRAM [MiB] | J/tok | Temp. [°C] |
|---|---|---|---|---|---|---|---|---|---|
| Q4 | S | 262 | 1146 | 29,88 ± 0,98 | 297 | 8,9 | 4020 | 1,34 | 74–83 |
| Q4 | M | 1482 | 1380 | 29,74 ± 1,07 | 1132 | 9,8 | 4020 | 1,35 | 74–83 |
| Q4 | L | 3353 | 1416 | 29,31 ± 0,91 | 2430 | 11,2 | 4020 | 1,37 | 75–83 |
| Q8 | S | 262 | 1095 | 23,30 ± 0,73 | 303 | 11,3 | 5772 | 1,71 | 76–82 |
| Q8 | M | 1483 | 1355 | 23,16 ± 0,77 | 1154 | 12,2 | 5776 | 1,73 | 75–82 |
| Q8 | L | 3354 | 1378 | 22,94 ± 0,72 | 2498 | 13,7 | 5776 | 1,74 | 75–83 |
| B4 | S | 237 | 1111 | 28,90 ± 0,89 | 270 | 9,1 | 3418 | 1,38 | 75–82 |
| B4 | M | 1336 | 1039 | 28,46 ± 0,89 | 1347 | 10,4 | 3418 | 1,41 | 75–82 |
| B4 | L | 2998 | 1010 | 27,87 ± 0,86 | 3020 | 12,2 | 3418 | 1,44 | 75–83 |
| B8 | S | 234 | 1124 | 22,27 ± 0,63 | 269 | 11,8 | 5468 | 1,79 | 76–82 |
| B8 | M | 1333 | 990 | 22,07 ± 0,67 | 1388 | 13,0 | 5468 | 1,81 | 75–82 |
| B8 | L | 2994 | 962 | 21,66 ± 0,64 | 3171 | 15,0 | 5468 | 1,85 | 76–83 |

Średnia temperatura każdej konfiguracji: 79,6–80,1°C (rozrzut 0,5°C, próg 2°C spełniony). Średnie odpowiadają więc pracy przy ~80°C i są porównywalne między konfiguracjami.

## Porównania sparowane (iloraz w tej samej rundzie, 95% CI z 30 par)

| Porównanie | S | M | L | Łącznie |
|---|---|---|---|---|
| Q4 / B4 (generowanie) | 1,034 ± 0,010 | 1,045 ± 0,011 | 1,052 ± 0,006 | **1,043 ± 0,005** |
| Q8 / B8 | 1,046 ± 0,007 | 1,049 ± 0,007 | 1,059 ± 0,006 | **1,051 ± 0,004** |
| Q4 / Q8 | 1,283 ± 0,012 | 1,284 ± 0,012 | 1,278 ± 0,009 | **1,282 ± 0,006** |
| B4 / B8 | 1,298 ± 0,010 | 1,290 ± 0,006 | 1,287 ± 0,006 | **1,291 ± 0,004** |

Układ 2² (średnia geometryczna efektów):
- **Efekt modelu** (Qwen / Bielik): ×1,047 ± 0,004.
- **Efekt kwantyzacji** (Q4 / Q8): ×1,286 ± 0,003.
- **Interakcja**: 0,993 ± 0,006, czyli praktycznie brak. Przewaga Qwena przy Q8 jest o ~0,7 p.p. większa niż przy Q4.

W skali logarytmicznej kwantyzacja waży ~5,5× więcej niż wybór modelu.

## Wnioski

- **W20 potwierdzone:** przewaga Q4 nad B4 spadła z +12% (pilotaż, kolejność blokowa) do **+4,3%** (przeplatanie). Około 2/3 różnicy z przebiegu 1 było efektem temperatury.
- Przewaga Qwena rośnie z długością kontekstu (S +3,4% → L +5,2%), bo generowanie Bielika spada szybciej (B4: S→L −3,6%, Q4: −1,9%).
- Prefill: na S bez znaczącej różnicy, na M i L Qwen szybszy o ~33–40% (np. L: 1416 vs 1010 tok/s). TTFT na L: 2,43 s (Q4) vs 3,02 s (B4), mimo że Bielik ma ~11% mniej tokenów (W14).
- VRAM: Bielik zajmuje mniej (B4 3418 vs Q4 4020 MiB; B8 5468 vs Q8 5776 MiB). Zapas Q8 przy 6 GB: Qwen ~370 MiB, Bielik ~680 MiB.
- Energia: Q4 1,34–1,37 J/tok, najlepsza ze wszystkich konfiguracji. Przy stałej mocy ~40 W J/tok jest po prostu odwrotnością szybkości generowania.
- Spadek Q4 → Q8 (×1,28 Qwen, ×1,29 Bielik) jest mniejszy niż w pilotażu (1,35 / 1,30). Przyczyna niepewna: inne miejsce i temperatura, a w pilotażu Q4 był uprzywilejowany termicznie (W20), co zawyżało iloraz Qwena.

## W22. Kryterium równowagi termicznej było za słabe: dryf wspólny dla wszystkich konfiguracji

- Rozgrzewka uznała stan ustalony przy 75°C (trend 0,97°C/120 s). W trakcie pomiaru GPU dalej się nagrzewało: runda 1 ~75°C → runda 10 ~82–83°C (koniec przebiegu 82°C). Tempo ~0,25°C/min, czyli ~0,5°C na 120 s, więc mieściło się w kryterium.
- Skutek: generowanie spadało w każdej konfiguracji o **1,3–1,4% na rundę** (próg 0,3%), łącznie ~12% między rundą 1 a 10. Korelacja średniej rundy z temperaturą r = −1,0 dla wszystkich czterech konfiguracji. Czułość: −1,7…−1,9% tok/s na °C (Q4 −0,52 tok/s/°C).
- Mechanizm: moc stała (~40 W, limit), zegar pamięci stały (5501 MHz), a zegar rdzenia spadał (Q4: 540 → 440 MHz). Przy stałym budżecie mocy wyższa temperatura zwiększa prądy upływu, więc na taktowanie zostaje mniej mocy.
- Dlaczego wynik i tak jest ważny: dzięki przeplataniu z rotacją dryf jest wspólny dla wszystkich konfiguracji (średnie temperatury 79,6–80,1°C), a ilorazy liczone w tej samej rundzie go znoszą. Wąskie CI ilorazów (±0,4–1,2%) przy szerokich CI wartości bezwzględnych (±3%) pokazują to wprost.
- Szerokie CI wartości bezwzględnych (±0,6–1,1 tok/s, w pilotażu ±0,02–0,4) to głównie dryf, czyli błąd systematyczny ujawniony przez projekt eksperymentu, a nie większy szum.
- Dla raportu: wartości bezwzględne podawać jako „średnio przy ~80°C, zakres 75–83°C” plus czułość %/°C. Rankingi i ilorazy są wynikiem głównym.

**Decyzja:** przebieg 2 to końcowy wynik E1 dla porównań. Powtórka nie jest potrzebna. Jeśli potrzebne będą lepsze wartości bezwzględne (np. stan w pełni ustalony ~82°C), kolejny przebieg z kryterium: trend ≤1°C w 600 s albo stała rozgrzewka 20 min, oraz z wpisaną temperaturą otoczenia w `--opis`.
