# Plan projektu i projekt benchmarku

Projekt OESK: Qwen 3.5 4B vs Bielik v3 4.5B w Ollamie, laptop z RTX 3060 6 GB.

Wersja planu: 2026-11-23

## 1. Pytanie badawcze

> Która konfiguracja (model × kwantyzacja × tryb myślenia) daje najlepszy kompromis między **wydajnością**, **zużyciem zasobów** i **jakością odpowiedzi** w zadaniach **w języku polskim**, na sprzęcie konsumenckim z 6 GB VRAM?

Wszystkie zadania są po polsku. Bielik był trenowany głównie na języku polskim, więc ma tu przewagę „gospodarza”. To świadomy wybór: badamy przydatność modeli dla polskiego użytkownika. W raporcie jest to opisane jako ograniczenie uogólnienia wyników.

## 2. Ustalenia (decyzje)

| Decyzja | Wybór |
|---|---|
| Język zadań | tylko polski |
| Temperatura | `0`, ta sama dla wszystkich konfiguracji |
| Seed | stały (`42`), ten sam dla wszystkich konfiguracji |
| Pozostałe parametry próbkowania | jawne i identyczne: `top_k 40`, `top_p 0.95`, `min_p 0`, `repeat_penalty 1.1`, `repeat_last_n 64`, `presence_penalty 0`, `frequency_penalty 0` (W19) |
| Tryb myślenia Qwena | domyślnie `think=false`, plus dodatkowa konfiguracja Q4 z `think=true` |
| Przydział warstw | `num_gpu 99` (100% GPU) w eksperymentach głównych |
| Kontekst | `num_ctx 4096` jawnie dla wszystkich |
| Narzędzia | Python 3.13, REST API Ollamy, wyniki w CSV/JSONL |

## 3. Konfiguracje testowe (5)

| ID | Model | Kwantyzacja | Myślenie |
|---|---|---|---|
| Q4 | `qwen3.5:4b` | Q4_K_M | nie |
| Q4T | `qwen3.5:4b` | Q4_K_M | **tak** |
| Q8 | `qwen3.5:4b-q8_0` | Q8_0 | nie |
| B4 | `bielik-4.5b-v3:q4_K_M` | Q4_K_M | n/d |
| B8 | `SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0` | Q8_0 | n/d |

Układ czynnikowy 2² (model × kwantyzacja) to Q4, Q8, B4 i B8. Konfiguracja Q4T odpowiada na pytanie, ile jakości daje tryb myślenia i jakim kosztem czasu.

## 4. Eksperymenty

Benchmark składa się z dwóch rodzajów testów, bo wydajność i jakość wymagają innego projektu pomiaru.

### E1. Wydajność (syntetyczne obciążenie)

Cel: czyste, powtarzalne liczby dotyczące szybkości i zasobów.

| Element | Ustalenie |
|---|---|
| Obciążenie | prompty o kontrolowanej długości: ~128, ~1024, ~3072 tokenów; generowanie ok. 256 tokenów |
| Powtórzenia | rozgrzewka (odrzucana) + 10 pomiarów na wariant |
| Unikanie cache | każdy prompt z unikalnym prefiksem (W4 z testu wstępnego) |
| Metryki | prefill [tok/s], generowanie [tok/s], czas do pierwszego tokenu [ms], całkowity czas [s], VRAM [MiB], pobór mocy GPU [W], **energia na token [J/tok]** |
| Źródło danych | pola odpowiedzi API (`prompt_eval_count`, `prompt_eval_duration`, `eval_count`, `eval_duration`, `load_duration`), `nvidia-smi` próbkowane w tle co 200–500 ms |
| Statystyka | średnia, odchylenie standardowe, mediana, przedział ufności 95% |

### E2. Jakość (zestaw zadań po polsku)

Cel: czy model robi to, o co go proszono, i czy robi to poprawnie. Większość ocen jest automatyczna, żeby wynik był obiektywny i powtarzalny.

| Kategoria | Liczba zadań | Na czym polega | Ocena |
|---|---|---|---|
| K1. Wiedza ogólna | 50 | pytania testowe ABCD z polskich egzaminów państwowych, podzbiór benchmarku **LLMzSzŁ** (losowany ze stałym seedem) | automatyczna (zgodność litery) |
| K2. Rozumowanie | 20 | zadania tekstowe z odpowiedzią liczbową | automatyczna (zgodność liczby) |
| K3. **Praca na danych** | 20 | model dostaje dane (tabela CSV z inwentarzem kamer, log zdarzeń NVR, fragment konfiguracji sieci) i ma wyciągnąć informacje, policzyć, znaleźć anomalię, zwrócić JSON | automatyczna (porównanie pól JSON) |
| K4. Wykonywanie poleceń | 20 | polecenia z weryfikowalnymi ograniczeniami (dokładnie N punktów, limit słów, format JSON, zakazane słowa) | automatyczna (reguły w skrypcie) |
| K5. CCTV i sieci (dziedzinowe) | 15 | pytania otwarte z dziedziny monitoringu i sieci lokalnych, jednoznacznie sformułowane (W11) | **ślepa ocena ekspercka** 0–3 wg rubryki, bez wiedzy, który model odpowiadał |

Łącznie ok. 125 zadań × 5 konfiguracji, czyli ok. 625 odpowiedzi. Szacowany czas: 1–2 h, z czego najdłużej potrwa Q4T.

Uwagi:
- Przy `temperature 0` i stałym seedzie odpowiedzi są (prawie) deterministyczne. Dlatego w E2 zamiast powtórzeń stosujemy **więcej zadań**.
- Q4T: limit `num_predict` (np. 2048), bo przy temperaturze 0 tryb myślenia może wpaść w pętlę. Ucięte odpowiedzi są zliczane jako osobna metryka.
- Metryki E2: odsetek poprawnych odpowiedzi w kategorii i ogółem, liczba tokenów odpowiedzi, czas odpowiedzi, a dla Q4T dodatkowo tokeny myślenia.
- Do sprawdzenia: licencja zbioru LLMzSzŁ (Hugging Face: `amu-cai/llmzszl-dataset`).

### E3. Zimny, ciepły i gorący start

Czas wczytania modelu w trzech stanach (W3 z testu wstępnego): po restarcie systemu, z pamięci podręcznej systemu i z modelem w VRAM.

### E4. Koszt domyślnego przydziału warstw (Q8 i B8)

Ustawienia domyślne Ollamy (częściowo na CPU) vs `num_gpu 99`. Pokazuje, ile traci użytkownik, który niczego nie stroi (W8–W9).

### E5. Boost vs stan ustalony

GPU laptopa utrzymuje ~60 W tylko przez ~30 s, potem ~40 W (W17). E5 zaczyna od ostygniętego GPU (≤50°C), prowadzi 300 s ciągłej generacji i rejestruje szereg czasowy z rozdzielczością 1 s: tok/s, moc, temperaturę i taktowanie. Wynik: wydajność w fazie boost, w stanie ustalonym, procentowy spadek i moment spadku. Skrypt: `benchmark/e5_boost_vs_ustalony.py`.

E5 uruchamiany osobno dla każdego modelu, po min. 10 min bezczynności i ostygnięciu GPU do ≤50°C (W18).

**Konsekwencja dla E1:** pomiary w równowadze termicznej (trend temp. ≤1°C w 120 s, liczony ze średnich 20 s, oraz ±5% tok/s; min. 180 s, maks. 900 s rozgrzewki), konfiguracje przeplatane w 10 rundach z rotacją kolejności (W18, W20–W21 w `wyniki-e1.md`).

## 5. Analiza i prezentacja

- Tabele zbiorcze dla każdej konfiguracji i metryki.
- Wykresy: generowanie tok/s, VRAM, J/tok, trafność w kategoriach.
- **Wykres kompromisu**: jakość (oś Y) względem szybkości (oś X) dla 5 konfiguracji.
- Analiza układu 2²: efekt modelu, efekt kwantyzacji, interakcja.
- Porównanie z teoretycznym limitem przepustowości pamięci (model typu roofline).
- Kontrola wiarygodności: wynik K1 porównany z publicznym leaderboardem LLMzSzŁ (jeśli są tam te modele).

## 6. Etapy

| # | Etap | Stan |
|---|---|---|
| 0 | Środowisko, modele, kwantyzacja, test wstępny | ✅ zrobione |
| 1 | Plan i projekt benchmarku (ten dokument) | ✅ zrobione |
| 2 | Struktura repozytorium i środowisko Python (venv) | ✅ zrobione |
| 3 | Skrypty E1 (wydajność, stan ustalony) i E5 (boost vs stan ustalony), monitor GPU, pierwsze wyniki | ⏳ w toku: skrypt E1 v2 gotowy (W21), przebieg 1 = pilotaż (W20), przebieg końcowy 2026-11-24 |
| 4 | Zestaw zadań E2 (K1–K5) | |
| 5 | Skrypt E2 i automatyczna ocena | |
| 6 | Ślepa ocena ekspercka K5 | |
| 7 | Eksperymenty E3 i E4 | |
| 8 | Analiza statystyczna i wykresy | |
| 9 | Raport końcowy, README z instrukcją odtworzenia, publikacja repozytorium (portfolio) | |
