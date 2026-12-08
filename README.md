# Qwen 3.5 4B vs Bielik v3 4.5B: benchmark lokalnych LLM po polsku na laptopie z 6 GB VRAM

Benchmark wydajności i jakości dwóch małych modeli językowych uruchamianych lokalnie w [Ollamie](https://ollama.com) na laptopie z kartą RTX 3060 Laptop (6 GB). Porównuje 5 konfiguracji: model × kwantyzacja (Q4_K_M, Q8_0) oraz tryb myślenia Qwena.

- **Wydajność:** szybkość, VRAM, energia, zachowanie termiczne.
- **Jakość:** 141 zadań po polsku w 6 kategoriach, ponad 700 odpowiedzi.

Projekt na przedmiot „Ocena efektywności systemów komputerowych”.

## Dla prowadzącego

| Co | Gdzie |
|---|---|
| Film z omówieniem projektu | przekazany osobno (nie jest częścią repozytorium) |
| Raport końcowy: metodyka, wyniki, wnioski, ograniczenia | [docs/raport.md](docs/raport.md) |
| Wykresy i tabele z raportu | [analysis/wykresy/](analysis/wykresy/), [analysis/tabele/](analysis/tabele/) |
| Wyniki surowe i opis plików | [results/README.md](results/README.md) |
| Odtworzenie projektu krok po kroku | [sekcja poniżej](#odtworzenie-krok-po-kroku) |

> **English summary.** A reproducible benchmark of two small local LLMs (Qwen 3.5 4B and the Polish Bielik v3 4.5B) in Ollama on a 6 GB laptop GPU. It covers speed, VRAM and energy with thermally controlled, interleaved runs, and quality on 141 Polish tasks: exam knowledge, reasoning, data extraction to JSON, instruction following, domain questions on CCTV and networking, and conversation. Open answers are graded by a validated LLM judge. The best overall trade-off is Qwen Q4_K_M without thinking. Q8_0 adds no quality. In sustained use the laptop is limited by GPU power, not memory bandwidth.

![Kompromis jakość–czas](analysis/wykresy/01_kompromis_jakosc_czas.png)

## Najważniejsze wyniki

| | Wynik |
|---|---|
| Najlepszy kompromis | **Qwen Q4_K_M bez myślenia:** indeks jakości 67,7%, 6,4 s na zadanie |
| Tryb myślenia Qwena | +9,2 p.p. jakości za 8,3 raza dłuższy czas; istotnie pomaga tylko w pracy na danych (90% vs 50%) |
| Kwantyzacja Q8_0 | zero zysku jakości w 6 kategoriach, generowanie 1,28 raza wolniejsze, +1,7 GB VRAM |
| Qwen vs Bielik | Qwen lepiej wykonuje polecenia (95% vs 45%), Bielik pisze poprawniejszą polszczyzną (2,4 raza mniej błędów); reszta bez istotnych różnic |
| Wiedza dziedzinowa CCTV i sieci | słaba we wszystkich konfiguracjach (1,1–1,8 na 3, błędy w 68 z 75 odpowiedzi) |
| Co ogranicza szybkość | budżet mocy laptopa (40 W po ~30 s boostu), nie pamięć: 31–43% przepustowości |
| Ustawienia domyślne Ollamy | modele Q8 częściowo na CPU: 23–40% wolniej i odwrócony ranking modeli |

Pełne omówienie, wykresy i zagrożenia dla trafności: **[raport](docs/raport.md)**.

## Co jest mierzone

| Eksperyment | Pytanie | Wynik |
|---|---|---|
| E1 Wydajność | prefill, generowanie, TTFT, VRAM, J/tok dla promptów ~250 / 1400 / 3200 tokenów | 10 rund przeplatanych, równowaga termiczna, ilorazy sparowane |
| E2 Jakość | K1 wiedza (egzaminy CKE), K2 rozumowanie, K3 praca na danych, K4 wykonywanie poleceń, K5 CCTV i sieci, K6 rozmowa, błędy językowe | ocena automatyczna, sędzia LLM z walidacją, LanguageTool |
| E4 Przydział warstw | ile kosztuje domyślny przydział warstw GPU/CPU w Ollamie | Q8: ×1,67 (Qwen), ×1,30 (Bielik) |
| E5 Boost | wydajność w pierwszych sekundach i w stanie ustalonym | boost ~60 W przez 35 s, potem 40 W i spadek o 48% |

Konfiguracje:

| ID | Model | Kwantyzacja | Myślenie |
|---|---|---|---|
| Q4 | `qwen3.5:4b` | Q4_K_M | nie |
| Q4T | `qwen3.5:4b` | Q4_K_M | tak |
| Q8 | `qwen3.5:4b-q8_0` | Q8_0 | nie |
| B4 | `bielik-4.5b-v3:q4_K_M` (kwantyzacja własna) | Q4_K_M | n/d |
| B8 | `SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0` | Q8_0 | n/d |

## Dokumentacja

| Dokument | Treść |
|---|---|
| [docs/raport.md](docs/raport.md) | **raport końcowy**: metodyka, wyniki, rekomendacje, ograniczenia |
| [docs/plan-projektu.md](docs/plan-projektu.md) | pytanie badawcze, plan eksperymentów, decyzje W28, zakres |
| [docs/srodowisko-testowe.md](docs/srodowisko-testowe.md) | sprzęt, oprogramowanie, warunki pomiarów |
| [docs/wybor-modeli-i-kwantyzacja.md](docs/wybor-modeli-i-kwantyzacja.md) | modele, kwantyzacja, przygotowanie Bielika Q4_K_M |
| [docs/test-wstepny.md](docs/test-wstepny.md) | test wstępny i wnioski W1–W19 |
| [docs/wyniki-e1.md](docs/wyniki-e1.md) | wyniki E1 i E4 (W20–W22) |
| [docs/e2-jakosc.md](docs/e2-jakosc.md) | metodyka E2: kategorie, ocena, sędzia LLM, LanguageTool (W23–W27) |
| [docs/wyniki-e2.md](docs/wyniki-e2.md) | wyniki E2 |
| [docs/k5-pytania.md](docs/k5-pytania.md) | pytania K5 z wzorcami i rubrykami |
| [docs/wyniki-analiza.md](docs/wyniki-analiza.md) | analiza: kompromis, korekta Holma, roofline |

## Struktura repozytorium

```
benchmark/            skrypty pomiarowe i oceny
  wspolne.py            konfiguracje, parametry, klient API Ollamy, monitor GPU
  e1_wydajnosc.py       E1 i E4 (--e4)
  e5_boost_vs_ustalony.py
  e2_jakosc.py          przebieg E2 (wszystkie kategorie × 5 konfiguracji), ponowna ocena
  ocena.py, test_ocena.py   automatyczna ocena K1–K4 i jej testy
  e2_przygotuj_k1.py    pobranie LLMzSzŁ i losowanie K1
  e2_zadania_k2.py, e2_generuj_k3.py, e2_zadania_k5.py, e2_przygotuj_k6.py   zestawy zadań
  e2_k5_ocena.py, e2_k6_porownanie.py   strony ślepej oceny i statystyka K5, K6
  e2_sedzia_k5.py, e2_sedzia.py         sędzia LLM (Gemini API) dla K5 i K6
  e2_languagetool.py, test_e2_languagetool.py   błędy językowe i testy przygotowania tekstu
data/e2/              zadania (K1: tylko identyfikatory pytań, patrz „Licencje danych”)
results/              wyniki surowe wszystkich przebiegów (CSV, JSONL, meta JSON), opis w results/README.md
analysis/
  analiza.py            wszystkie wykresy i tabele jednym poleceniem
  rozmiary_gguf.py      rozmiary wag i architektura z nagłówków GGUF (roofline)
  wykresy/, tabele/     wyniki analizy
docs/                 dokumentacja i raport
models/               Modelfile dla Bielika Q4_K_M (plik GGUF poza repozytorium)
```

## Wymagania

| Element | Wersja użyta w projekcie | Uwagi |
|---|---|---|
| GPU NVIDIA | RTX 3060 Laptop 6 GB | `nvidia-smi` w PATH (monitor GPU) |
| System | Windows 11 | polecenia poniżej w PowerShellu; skrypty Pythona są przenośne |
| Ollama | **0.40.16** | nie aktualizować w trakcie pomiarów |
| Python | 3.13 | pakiety w `requirements.txt` |
| llama.cpp | b12602 | tylko do przygotowania Bielika Q4_K_M |
| Java | 17+ (Temurin 21) | tylko LanguageTool |
| Klucz Gemini API | `gemini-4-hydrogen` | tylko sędzia K5 i K6; koszt w projekcie 3,27 $ |
| Dysk | ~30 GB w szczycie | 4 modele (~17 GB) + Bielik FP16 (~10 GB) na czas kwantyzacji |

## Odtworzenie krok po kroku

Wszystkie polecenia uruchamia się w folderze repozytorium, z aktywnym środowiskiem `.venv`.

### 1. Repozytorium i Python

```powershell
git clone https://github.com/GloniPereiro/oesk-benchmark.git oesk
cd oesk
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Ollama i modele

```powershell
winget install Ollama.Ollama          # potem: ollama --version  (projekt: 0.40.16)
ollama pull qwen3.5:4b
ollama pull qwen3.5:4b-q8_0
ollama pull SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0
```

**Bielik Q4_K_M** nie jest publikowany w Ollamie. Powstaje z wersji FP16 narzędziem `llama-quantize`, a szablon czatu i parametry są kopiowane z oficjalnego Q8_0, żeby oba warianty różniły się tylko kwantyzacją. Pełna procedura z weryfikacją: [docs/wybor-modeli-i-kwantyzacja.md](docs/wybor-modeli-i-kwantyzacja.md), sekcja 4. W skrócie:

```powershell
winget install llama.cpp                                   # potem nowe okno PowerShella
ollama pull SpeakLeash/bielik-4.5b-v3.0-instruct:FP16
$out = "$PWD\models\Bielik-4.5B-v3.0-Instruct.Q4_K_M.gguf"
$src = ((ollama show SpeakLeash/bielik-4.5b-v3.0-instruct:FP16 --modelfile | Select-String '^FROM ').Line -replace '^FROM ','').Trim()
llama-quantize $src $out Q4_K_M
$mf = ollama show SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0 --modelfile | ForEach-Object { if ($_ -match '^FROM ') { "FROM $out" } else { $_ } }
[IO.File]::WriteAllLines("$PWD\models\Modelfile-bielik-q4", $mf)
ollama create bielik-4.5b-v3:q4_K_M -f models\Modelfile-bielik-q4
ollama rm SpeakLeash/bielik-4.5b-v3.0-instruct:FP16       # po weryfikacji
```

### 3. Warunki pomiarów (E1, E4, E5)

- Zasilacz podłączony i tryb zasilania „Najlepsza wydajność”.
- Laptop na twardym, płaskim podłożu, z odsłoniętymi wlotami powietrza.
- Zamknięte aplikacje używające GPU (przeglądarki, komunikatory).
- W trakcie pomiaru laptop nie jest używany do niczego innego.
- Temperaturę otoczenia wpisz w `--opis`.

Skrypty same sprawdzają limit mocy GPU, rozgrzewają kartę do równowagi termicznej i kontrolują, czy model jest w 100% na GPU.

### 4. Wydajność: E1, E4, E5

```powershell
python benchmark\e1_wydajnosc.py --test                                  # ~1 min: czy wszystko działa
python benchmark\e1_wydajnosc.py --opis "biurko, otoczenie ~22°C"        # E1: ~50–60 min
python benchmark\e1_wydajnosc.py --e4 --rundy 5 --opis "otoczenie ~22°C" # E4: ~25–40 min
python benchmark\e5_boost_vs_ustalony.py                                 # E5: Q4 i B4 po 300 s + chłodzenie
```

E5 najlepiej uruchamiać po co najmniej 10 minutach bezczynności laptopa. Boost zależy od stanu całej platformy, nie tylko od temperatury GPU (W18).

### 5. Jakość: przebieg E2

```powershell
python benchmark\e2_przygotuj_k1.py          # pobiera LLMzSzŁ z Hugging Face i losuje 50 pytań K1 (seed 42)
python benchmark\test_ocena.py               # testy automatycznej oceny (sekundy)
python benchmark\e2_jakosc.py --test         # 3 zadania z każdej kategorii, Q4 i B4
python benchmark\e2_jakosc.py --opis "dom"   # pełny przebieg: ~4,5 h, z czego ~60% to Q4T
```

- Zestawy K2–K6 są w repozytorium (`data/e2/`). Tworzące je skrypty są deterministyczne.
- Przerwany przebieg dokańcza się poleceniem `--wznow results\e2_<data>_odpowiedzi.jsonl`.
- Ponowną ocenę bez uruchamiania modeli wykonuje się przez `--ocen` z tym samym plikiem.
- Wynik zawiera tabelę `results/e2_<data>_podsumowanie.csv` (K1–K4 oceniane automatycznie).

### 6. Ocena K5 i K6: sędzia LLM i walidacja

```powershell
$env:GEMINI_API_KEY = "<twój klucz>"       # tylko w zmiennej środowiskowej, nigdy w kodzie

# K6: strona porównań parami + klucz, sędzia (obie kolejności A/B), podzbiór do walidacji
python benchmark\e2_k6_porownanie.py przygotuj results\e2_<data>_odpowiedzi.jsonl
python benchmark\e2_sedzia.py results\e2_<data>_k6_porownania.html --limit 4   # próba
python benchmark\e2_sedzia.py results\e2_<data>_k6_porownania.html             # ~45 min, wznawia się sam
python benchmark\e2_k6_porownanie.py podzbior results\e2_<data>_k6_klucz.json

# K5: strona ślepej oceny 0–3 + klucz, sędzia z rubryką
python benchmark\e2_k5_ocena.py przygotuj results\e2_<data>_odpowiedzi.jsonl
python benchmark\e2_sedzia_k5.py results\e2_<data>_k5_ocena.html               # 75 wywołań, ~20 min
```

Walidacja ręczna:

1. Otwórz `results\e2_<data>_k6_porownania.html` i `results\e2_<data>_k5_ocena.html` w przeglądarce. Oceń wskazany podzbiór, zanim zobaczysz oceny sędziego.
2. Pobierz oceny ze strony do `results\` jako `k6_oceny_<imię>.json` i `k5_oceny_<imię>.json`.
3. Policz wyniki:

```powershell
python benchmark\e2_k6_porownanie.py wyniki results\e2_<data>_k6_klucz.json results\e2_<data>_k6_oceny_gemini-4-hydrogen.json results\k6_oceny_<imię>.json
python benchmark\e2_k5_ocena.py wyniki results\e2_<data>_k5_klucz.json results\e2_<data>_k5_oceny_gemini-4-hydrogen.json results\k5_oceny_<imię>.json
```

### 7. Błędy językowe: LanguageTool

```powershell
winget install EclipseAdoptium.Temurin.21.JRE        # Java 17+, potem nowy terminal
python benchmark\e2_languagetool.py sprawdz --zrodla results/e2_<data>_odpowiedzi.jsonl:K4,K5,K6
python benchmark\e2_languagetool.py wyniki results\e2_lt_<data>_surowe.jsonl
```

Pierwsze uruchomienie pobiera LanguageTool 6.8 (~260 MB). Bez `--zrodla` skrypt czyta pliki przebiegu z tego repozytorium.

### 8. Analiza: wszystkie wykresy i tabele

```powershell
python analysis\analiza.py
```

Skrypt działa ok. 6 s i zapisuje:

- 15 wykresów do `analysis/wykresy/`;
- 11 tabel do `analysis/tabele/` (CSV oraz Markdown do raportu);
- wynik kontroli zgodności z dokumentacją.

Dla własnego przebiegu zmień nazwy plików w słowniku `PLIKI` na górze skryptu. W pełnym przebiegu z punktu 5 K5 jest w tym samym pliku co pozostałe kategorie, więc `e2` i `e2_k5` mogą wskazywać na ten sam plik. Kontrola zgodności porównuje wtedy wyniki z liczbami z tego projektu, więc różnice są oczekiwane i nie są błędem.

### Czas i koszt całości

| Etap | Czas |
|---|---|
| Przygotowanie modeli | ~30–60 min (głównie pobieranie ~27 GB, zależnie od łącza) |
| E1 + E4 + E5 | ~2 h |
| E2 (pełny przebieg) | ~4,5 h |
| Sędzia LLM K5 + K6 | ~1 h, ok. 3,3 $ |
| Walidacja ręczna (K6: 16 porównań, K5: 46 odpowiedzi) | ~1,5 h |
| LanguageTool i analiza | kilka minut |

## Pułapki, które zmieniały wyniki

- **`num_gpu` ustawiaj jawnie.** Domyślnie Ollama przenosi część warstw Q8 na CPU i zostawia ~1,4 GB VRAM wolne. Sprawdzaj `ollama ps` (kolumna PROCESSOR).
- **Wszystkie parametry próbkowania podawaj jawnie.** Pominięte wartości są brane z Modelfile i różnią się między modelami (W19).
- **Na Windows łącz się z `127.0.0.1`, nie z `localhost`.** Inaczej każde zapytanie traci ~2 s na próbę połączenia przez IPv6 (W12).
- **Za długi prompt Ollama ucina bez błędu** do `num_ctx` (W13).
- **GPU laptopa ma dwa stany:** boost ~60 W przez ok. 30 s i 40 W potem. Pomiar bez rozgrzewki mierzy boost (W17).
- **Konfiguracje mierz w rundach przeplatanych, nie blokami.** Nagrzewanie się GPU w trakcie pomiaru faworyzuje konfigurację mierzoną jako pierwszą (W20, W22).

## Licencje danych

- **LLMzSzŁ (K1):** README zbioru nie podaje licencji, więc repozytorium zawiera tylko identyfikatory i skróty SHA-1 wylosowanych pytań (`data/e2/k1_wybor.json`). Treść pobiera `e2_przygotuj_k1.py`.
- **MT-Bench PL (K6):** `lightblue/mt_bench_polish`, Apache 2.0. Wybrane 16 rozmów jest w `data/e2/k6.jsonl`.
- **K2–K5:** zadania własne. K3 pochodzi z generatora danych syntetycznych.
- **Modele:** Qwen 3.5 i Bielik v3 są na licencji Apache 2.0.
