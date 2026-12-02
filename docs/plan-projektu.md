# Plan projektu i projekt benchmarku

Projekt OESK: Qwen 3.5 4B vs Bielik v3 4.5B w Ollamie, laptop z RTX 3060 6 GB.

Wersja planu: 2026-11-29. **Zakres zamrożony** (sekcja 7): nowe pomysły trafiają do „Perspektyw rozwoju” (sekcja 8), nie do projektu.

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

Cel: czyste, powtarzalne liczby dotyczące szybkości i zasobów. **Zrobione** (przebieg 2, 2026-11-24, `wyniki-e1.md`).

| Element | Ustalenie |
|---|---|
| Obciążenie | prompty o kontrolowanej długości: ~250, ~1400, ~3200 tokenów (S/M/L); generowanie 256 tokenów |
| Powtórzenia | rozgrzewka do równowagi termicznej + 10 rund przeplatanych z rotacją kolejności konfiguracji |
| Unikanie cache | każdy prompt z unikalnym prefiksem (W4 z testu wstępnego) |
| Metryki | prefill [tok/s], generowanie [tok/s], czas do pierwszego tokenu [ms], całkowity czas [s], VRAM [MiB], pobór mocy GPU [W], **energia na token [J/tok]** |
| Źródło danych | pola odpowiedzi API (`prompt_eval_count`, `prompt_eval_duration`, `eval_count`, `eval_duration`, `load_duration`), `nvidia-smi` próbkowane w tle co 200 ms |
| Statystyka | średnia, 95% CI (t-Studenta), ilorazy sparowane w rundach, efekty układu 2², dryf na rundę |

### E2. Jakość (zestaw zadań po polsku)

Cel: czy model robi to, o co go proszono, i czy robi to poprawnie, oraz jak się z nim rozmawia. Większość ocen jest automatyczna, żeby wynik był obiektywny i powtarzalny. Szczegóły: `e2-jakosc.md`.

| Kategoria | Liczba zadań | Na czym polega | Ocena | Stan |
|---|---|---|---|---|
| K1. Wiedza (egzaminy CKE) | 50 | pytania ABCD z **LLMzSzŁ** (losowane ze stałym seedem). W praktyce wiedza zawodowa: 49/50 pytań z egzaminów zawodowych, bo stanowią one 97% zbioru | automatyczna (zgodność litery) | ✅ gotowe |
| K2. Rozumowanie | 20 | zadania tekstowe z odpowiedzią liczbową | automatyczna (zgodność liczby) | ✅ gotowe |
| K3. **Praca na danych** | 20 | model dostaje dane (CSV z inwentarzem kamer, log zdarzeń NVR, fragment konfiguracji sieci) i ma wyciągnąć informacje, policzyć, znaleźć anomalię, zwrócić JSON. Dane i poprawne odpowiedzi z generatora | automatyczna (porównanie pól JSON) | ✅ gotowe |
| K4. Wykonywanie poleceń | 20 | polecenia z 35 regułami weryfikowalnymi (wzór IFEval) | automatyczna (strict i loose) | ✅ gotowe |
| K5. CCTV i sieci (dziedzinowe) | 15 | pytania otwarte, jednoznacznie sformułowane (W11); 7 z 26 kandydatów (`data/e2/k5_kandydaci.md`) i 8 pytań Bracie z praktyki: problemy najczęstsze i znane oceniającemu | **ślepa ocena 0–3 wg rubryki**: sędzia LLM (`gemini-4-hydrogen`) wszystkich 75 odpowiedzi + ocena ekspercka 25 odpowiedzi do walidacji (W26) | ✅ zmierzone 2026-11-29 (`wyniki-e2.md`) |
| K6. Rozmowa | 16 | rozmowy dwuturowe z MT-Bench PL (`lightblue/mt_bench_polish`, Apache 2.0), kategorie „czatowe”: pisanie, odgrywanie ról, humanistyka, rozumowanie | **ślepe porównanie parami** w parach Q4–B4, Q8–B8, Q4–Q4T (48 porównań, werdykt dla każdej tury; odsetek wygranych, remisy, test znaków). Oceniający: **sędzia LLM** (`gemini-4-hydrogen`, obie kolejności A/B) i człowiek na 16 porównaniach do walidacji (zgodność, kappa Cohena), W24 | ✅ zmierzone 2026-11-28 (`wyniki-e2.md`) |

Dodatkowa metryka dla wszystkich odpowiedzi otwartych (K4, K5, K6): **liczba błędów językowych na 100 słów** (LanguageTool, reguły dla polskiego, uruchamiany lokalnie). ✅ Zmierzone 2026-11-29 (`e2-jakosc.md`, W27; `wyniki-e2.md`).

Łącznie ok. 141 zadań × 5 konfiguracji, czyli ok. 700 odpowiedzi.

Uwagi:
- Przy `temperature 0` i stałym seedzie odpowiedzi są (prawie) deterministyczne. Dlatego w E2 zamiast powtórzeń stosujemy **więcej zadań**.
- Q4T: `num_predict 3072` (myślenie + odpowiedź mieszczą się w `num_ctx 4096`). Pierwsze odpowiedzi: ~2260 tokenów myślenia, 55–90 s na zadanie, część uciętych limitem. Ucięte odpowiedzi są oceniane normalnie i zliczane jako osobna metryka.
- Metryki E2: odsetek poprawnych odpowiedzi w kategorii z 95% CI Wilsona, liczba tokenów odpowiedzi, czas odpowiedzi, a dla Q4T dodatkowo tokeny myślenia. Porównania par konfiguracji: test McNemara na tych samych zadaniach.
- Licencja LLMzSzŁ: README zbioru jej nie podaje, więc w repozytorium są tylko identyfikatory wylosowanych pytań (`k1_wybor.json`), a treść pobiera skrypt.
- K1 a leaderboard LLMzSzŁ: autorzy oceniali log-prawdopodobieństwo, my generowaną literę. Porównanie tylko orientacyjne.
- K6 a leaderboard Polish MT-Bench (SpeakLeash, sędzia GPT-4): inna metoda oceny (u nas porównanie parami przez sędziego Gemini, walidowane oceną człowieka; tam ocena pojedynczych odpowiedzi), więc też tylko orientacyjnie.

### E3. Zimny, ciepły i gorący start

Czas wczytania modelu w trzech stanach (W3 z testu wstępnego): po restarcie systemu, z pamięci podręcznej systemu i z modelem w VRAM.

**Nie wykonany** (decyzja 2026-12-02): wymaga restartu systemu przed każdym pomiarem zimnego startu, a nie wpływa na pytanie badawcze (szybkość, zasoby i jakość w pracy z wczytanym modelem). Przeniesiony do sekcji 8.

### E4. Koszt domyślnego przydziału warstw (Q8 i B8)

Ustawienia domyślne Ollamy (częściowo na CPU) vs `num_gpu 99`. Pokazuje, ile traci użytkownik, który niczego nie stroi (W8–W9). **Zrobione** (2026-11-29, `wyniki-e1.md`, E4): przy przydziale domyślnym generowanie Qwen Q8 jest 1,67× wolniejsze, Bielik Q8 1,30× wolniejsze.

Metoda (ustalona 2026-11-29, przed pomiarem): skrypt E1 z przełącznikiem `--e4`, konfiguracje Q8, Q8D, B8, B8D. Wariant D to ten sam model bez parametru `num_gpu`: Ollama sama szacuje, ile warstw zmieści w VRAM. Wszystkie pozostałe parametry są identyczne. Reszta jak w E1: rozgrzewka do równowagi termicznej, rundy przeplatane z rotacją kolejności, rozmiary S, M, L.

- **5 rund zamiast 10.** Oczekiwany efekt (~1,8–2,3×, W8–W9) jest o dwa rzędy wielkości większy niż rozrzut ilorazów sparowanych w E1 (±0,4–1,2%), więc 15 par na konfigurację wystarcza.
- **Wynik główny:** ilorazy `num_gpu 99` / domyślny w tej samej rundzie i rozmiarze dla generowania, prefill, TTFT i czasu całkowitego, a do tego udział modelu na GPU (`/api/ps`) i VRAM.
- **J/tok tylko orientacyjnie:** mierzymy wyłącznie GPU, a przy przydziale domyślnym część pracy wykonuje CPU.

```powershell
python benchmark\e1_wydajnosc.py --e4 --test                                   # ~3 min: czy Q8D i B8D są częściowo na CPU
python benchmark\e1_wydajnosc.py --e4 --rundy 5 --opis "dom, otoczenie ~XX°C"  # ~35-40 min, wyniki: results/e4_<data>_*
```

### E5. Boost vs stan ustalony

GPU laptopa utrzymuje ~60 W tylko przez ~30 s, potem ~40 W (W17). E5 zaczyna od ostygniętego GPU (≤50°C), prowadzi 300 s ciągłej generacji i rejestruje szereg czasowy z rozdzielczością 1 s: tok/s, moc, temperaturę i taktowanie. Wynik: wydajność w fazie boost, w stanie ustalonym, procentowy spadek i moment spadku. Skrypt: `benchmark/e5_boost_vs_ustalony.py`. Jest przebieg z 2026-11-23 (`e5_20261123_192938_pierwszy_*`).

E5 uruchamiany osobno dla każdego modelu, po min. 10 min bezczynności i ostygnięciu GPU do ≤50°C (W18).

**Konsekwencja dla E1:** pomiary w równowadze termicznej, konfiguracje przeplatane w 10 rundach z rotacją kolejności (W18, W20–W22 w `wyniki-e1.md`).

## 5. Analiza i prezentacja

- Tabele zbiorcze dla każdej konfiguracji i metryki.
- Wykresy: generowanie tok/s, VRAM, J/tok, trafność w kategoriach, odsetek wygranych w K6.
- **Wykres kompromisu**: jakość (oś Y) względem szybkości (oś X) dla 5 konfiguracji.
- Analiza układu 2²: efekt modelu, efekt kwantyzacji, interakcja (wydajność i jakość).
- Porównanie z teoretycznym limitem przepustowości pamięci (model typu roofline).
- Kontrola wiarygodności: K1 vs leaderboard LLMzSzŁ, K6 vs Polish MT-Bench (orientacyjnie).
- Rekomendacja dla zastosowań: która konfiguracja do czego (asystent wiedzy, przetwarzanie danych, chatbot).

### W28. Decyzje analizy (2026-12-02, przed policzeniem indeksu i wykresu kompromisu)

- **Oś Y wykresu kompromisu: indeks jakości K1–K5.** Średnia pięciu wyników kategorii z równymi wagami (po 1/5): trafność K1, K2, K3 (wszystkie pola), K4 (strict) oraz średnia ocena sędziego w K5 podzielona przez 3. Skala 0–100%. 95% CI: bootstrap warstwowy po zadaniach (zadania losowane w obrębie każdej kategorii, ten sam zestaw dla wszystkich konfiguracji), 10 000 losowań, seed 42. Uzupełnienie: pięć paneli, po jednym na kategorię, żeby indeks niczego nie ukrywał.
- **K6 i LanguageTool poza indeksem.** K6 to tylko porównania parami, bez wyniku bezwzględnego konfiguracji, a LanguageTool mierzy inny wymiar (poprawność języka). Oba pokazujemy osobno.
- **Oś X: średni czas na zadanie w E2**, na tych samych 123 zadaniach K1–K5, w skali logarytmicznej. Obejmuje myślenie Q4T i długość odpowiedzi, czyli koszt odczuwany przez użytkownika. Generowanie tok/s z E1 tego nie pokazuje, bo Q4T ma te same tok/s co Q4. Czasy E2 nie były mierzone w równowadze termicznej z przeplataniem (jak E1), ale różnice między konfiguracjami (do ok. dwóch rzędów wielkości) są dużo większe niż efekt temperatury (~12% w E1, W22).
- **Front Pareto:** konfiguracje, których żadna inna nie przewyższa jednocześnie pod względem jakości i czasu (na wartościach średnich; nakładanie się CI opisane obok).
- **Korekta na wielokrotne porównania: Holm w obrębie kategorii.** Rodzina to 5 par (Q4–B4, Q8–B8, Q4–Q8, B4–B8, Q4–Q4T) w K1–K5 i LanguageTool oraz 3 pary w K6. W tabeli podajemy p surowe i skorygowane, a wnioski formułujemy na skorygowanych. Skutek znany przed decyzją: w K5 Q4 vs Q4T p = 0,021 zmienia się na ok. 0,10, czyli tendencję zgodną z K3, a nie wynik istotny.
- Analiza: `analysis/analiza.py` (jedno polecenie generuje wszystkie wykresy i tabele, czyta wyłącznie przebiegi końcowe, korzysta z tych samych funkcji statystycznych co skrypty pomiarowe).

## 6. Etapy

| # | Etap | Stan |
|---|---|---|
| 0 | Środowisko, modele, kwantyzacja, test wstępny | ✅ zrobione |
| 1 | Plan i projekt benchmarku (ten dokument) | ✅ zrobione |
| 2 | Struktura repozytorium i środowisko Python (venv) | ✅ zrobione |
| 3 | E1 (wydajność) i E5 (boost vs stan ustalony), monitor GPU | ✅ E1 końcowy: przebieg 2 (W22); E5: jeden przebieg |
| 4 | E2: skrypt, ocena automatyczna, K1 i K4 | ✅ przebieg K1 + K4 2026-11-24, poprawki oceny W23 (`wyniki-e2.md`) |
| 5 | E2: K2 (zadania liczbowe) i K3 (generator danych) | ✅ przebieg 2026-11-24 (`wyniki-e2.md`) |
| 6 | E2: K5 (wybór 15 pytań przez Bracie) i narzędzie ślepej oceny | ✅ zestaw 15 pytań (`e2_zadania_k5.py`, `k5-pytania.md`) i strona ślepej oceny (`e2_k5_ocena.py`) gotowe 2026-11-28 |
| 7 | E2: K6 (MT-Bench PL, porównanie parami) i LanguageTool | ✅ K6 zmierzone 2026-11-28: sędzia LLM + walidacja ręczna (W24, `wyniki-e2.md`); ✅ LanguageTool zmierzony 2026-11-29 (W27, poprawka konieczna W27b) |
| 8 | Pełny przebieg E2 (K2, K3, K5, K6 dopisane do przebiegu `--wznow`), oceny ludzkie K5 i K6 | ✅ K2, K3, K5 i K6 zmierzone i ocenione (K5: osobny przebieg z limitem 3072, W25; ocena: sędzia LLM + walidacja ekspercka, W24 i W26) |
| 9 | Eksperymenty E3 i E4 | ✅ E4 2026-11-29 (`wyniki-e1.md`); E3 pominięty (decyzja 2026-12-02, sekcja 8) |
| 10 | Analiza statystyczna i wykresy | ✅ 2026-12-02: `analysis/analiza.py` (15 wykresów, 11 tabel, 28/28 liczb zgodnych z dokumentacją), decyzje W28, wyniki: `wyniki-analiza.md` |
| 11 | Raport końcowy, README z instrukcją odtworzenia, publikacja repozytorium (portfolio) | |

## 7. Zakres (zamrożony 2026-11-24)

Projekt obejmuje dokładnie: E1–E5 i K1–K6 opisane wyżej, analizę i raport. Nowe eksperymenty, kategorie, modele i poprawki metodyki, które nie są konieczne do poprawności istniejących wyników, **nie wchodzą do projektu**, tylko do sekcji 8. Poprawka jest konieczna, gdy bez niej wynik byłby błędny (np. W13, W20), a nie gdy byłby tylko lepszy.

Wyjątek zapisany jawnie: **W24 (2026-11-28)** przeniósł z sekcji 8 ocenę K6 przez sędziego LLM i zgodność ocen (kappa). Nie dodaje eksperymentu, tylko zmienia metodę oceny w kroku, który nie był jeszcze wykonany: sędzia zastąpił pełną ocenę ręczną (96 werdyktów jednego oceniającego, który zna style modeli), a człowiek ocenia podzbiór do walidacji. Decyzja przed policzeniem jakichkolwiek werdyktów; uzasadnienie w `e2-jakosc.md`, W24.

Drugi wyjątek tego samego rodzaju: **W26 (2026-11-29)** — w K5 sędzia LLM z rubryką ocenia wszystkie 75 odpowiedzi zamiast pełnej oceny ręcznej, a ekspert ocenia losowy podzbiór 25 odpowiedzi do walidacji. Decyzja przed policzeniem jakichkolwiek ocen K5; uzasadnienie w `e2-jakosc.md`, W26.

## 8. Perspektywy rozwoju

Pomysły na rozwinięcie projektu (np. w pracę magisterską), poza obecnym zakresem:

- **E3: zimny, ciepły i gorący start** (czas wczytania modelu po restarcie systemu, z pamięci podręcznej i z VRAM); pominięty 2026-12-02.
- **Q4T z większym budżetem myślenia** (`num_ctx 8192`, ~7000 tokenów): trafność w zależności od budżetu myślenia; czy myślenie pomaga, czy tylko brakuje mu miejsca.
- **K1 losowany warstwowo** (egzaminy zawodowe vs matura, gimnazjum, ósma klasa), żeby mierzyć też wiedzę ogólną szkolną.
- ~~**Ocena K6 przez sędziego LLM**~~ — weszło do projektu w W24 (sekcja 7). Zostaje: ocena pojedynczych odpowiedzi w skali 1–10 metodą Polish MT-Bench, dla bezpośredniego porównania z leaderboardem.
- **Wielu oceniających i zgodność ocen** (kappa Cohena) w K5. W K6 zrobione w W24 (człowiek i sędzia LLM); zostaje kilku ludzkich oceniających.
- **K6 na większej próbie** (np. wszystkie 80 pytań MT-Bench PL): sprawdzenie hipotezy z K6, że Bielik częściej wygrywa pierwszą odpowiedź, a Qwen odpowiedź na polecenie dodatkowe (przy n = 16 w obu kwantyzacjach łącznie: tura 1 Bielik 16 do 8, tura 2 Qwen 12 do 6, p = 0,15 i 0,24, nieistotne), oraz wyniki w podkategoriach, które przy n = 4 są tylko opisowe.
- **Więcej modeli** w tej samej klasie rozmiaru (np. Gemma 3 4B, PLLuM, Llama 3.2 3B) i inne kwantyzacje (Q5_K_M, Q6_K).
- **Inny sprzęt**: drugie GPU, desktop bez limitu mocy laptopa, tryb tylko CPU; czy wnioski nie są specyficzne dla jednego laptopa.
- **E1 w stanie w pełni ustalonym** (rozgrzewka ~20 min lub trend ≤1°C w 600 s) i z zapisem temperatury otoczenia.
- **Dłuższy kontekst i RAG** (np. odpowiedzi na podstawie dokumentacji kamer).
- **Praca magisterska**: przegląd literatury (benchmarki LLM, kwantyzacja, ewaluacja po polsku), testy statystyczne (model mieszany dla wydajności), publikacja polskiego zestawu zadań dziedzinowych CCTV/sieci jako wkład własny.
