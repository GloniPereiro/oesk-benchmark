# Test wstępny (smoke test)

Projekt OESK: Qwen 3.5 4B vs Bielik v3 4.5B, kwantyzacje Q4_K_M i Q8_0.

Data: 2026-11-22. Środowisko i modele: patrz `srodowisko-testowe.md` i `wybor-modeli-i-kwantyzacja.md`.

## 1. Cel

Przed zaprojektowaniem właściwego benchmarku sprawdzić:
- czy wszystkie 4 konfiguracje mieszczą się w całości w VRAM (6 GB),
- rząd wielkości szybkości generowania,
- zjawiska, które mogą zafałszować pomiary.

## 2. Procedura

Dla każdej konfiguracji (Qwen z `--think=false`, Bielik bez trybu myślenia):

```powershell
ollama run <model> [--think=false] --verbose "<prompt 1>"
ollama run <model> [--think=false] --verbose "<prompt 2>"
ollama ps
nvidia-smi --query-gpu=memory.used,memory.total --format=csv
ollama stop <model>
```

Prompty:
- P1: „Opisz w trzech zdaniach, czym jest monitoring wizyjny.”
- P2 (Q4: ponownie P1; Q8: inny prompt, żeby uniknąć cache): „Wymień trzy zalety kamer IP względem analogowych.”

Ustawienia: domyślne dla Ollamy 0.40.16 (kontekst 4096, domyślne parametry próbkowania modeli). n = 1–2 pomiary na konfigurację, więc wyniki są **orientacyjne**, nie statystyczne.

## 3. Wyniki

### 3.1. Wydajność i zasoby (pomiar „na ciepło”)

| Konfiguracja | Generowanie [tok/s] | `ollama ps` SIZE | Podział CPU/GPU | VRAM zajęty (`nvidia-smi`) |
|---|---|---|---|---|
| Qwen Q4_K_M | 65,6 | 3,1 GB | 100% GPU | 4150 MiB |
| Bielik Q4_K_M | 61,2 | 3,2 GB | 100% GPU | 3546 MiB |
| Qwen Q8_0 | 19,5–20,3 | 5,7 GB | **34% / 66%** | 4766 MiB |
| Bielik Q8_0 | 24,3–24,6 | 5,4 GB | **21% / 79%** | 4632 MiB |

VRAM zajęty obejmuje ~250 MiB systemu i pulpitu w spoczynku.

### 3.2. Czasy wczytania modelu

| Konfiguracja | Pierwsze wczytanie (`load duration`) | Model już w VRAM |
|---|---|---|
| Qwen Q4_K_M | 38,7 s (+ 31,1 s pierwszego przetwarzania promptu) | 4 ms |
| Bielik Q4_K_M | 11,0 s (+ 8,0 s pierwszego przetwarzania promptu, generowanie 9,5 tok/s) | 3 ms |
| Qwen Q8_0 | 4,7 s | 4 ms |
| Bielik Q8_0 | 5,4 s | 3 ms |

## 4. Wnioski

### W1. Warianty Q8_0 nie mieszczą się w całości na GPU
Ollama przeniosła na CPU 34% (Qwen) i 21% (Bielik) modelu. Generowanie spadło 2,5–3,3 raza względem Q4, choć Q8 jest tylko ~1,7 raza większy. Część modelu w RAM (DDR4, ~51 GB/s) jest wąskim gardłem w porównaniu z VRAM (~336 GB/s).

### W2. Ollama zostawia niewykorzystany VRAM
Przy częściowym przeniesieniu na CPU zajęte było tylko ~4,6–4,8 GB z 6 GB, czyli ~1,3–1,5 GB pozostało wolne. Estymator pamięci Ollamy działa z dużym zapasem. Do zbadania: wymuszenie większej liczby warstw na GPU (`num_gpu`), mniejszy kontekst lub kwantyzacja cache KV.

### W3. Zimny start trzeba mierzyć osobno, w trzech stanach
- **Zimny** (plik modelu czytany z dysku, np. po restarcie systemu): Qwen Q4 38,7 s, plus anomalnie wolny pierwszy prompt i pierwsze generowanie.
- **Ciepły** (plik w pamięci podręcznej systemu, model nie w VRAM): ~5 s.
- **Gorący** (model w VRAM): ~4 ms.

Pomiary wydajności generowania zaczynamy dopiero po rozgrzewce.

### W4. Cache promptu fałszuje pomiar prefill
Przy powtórzeniu tego samego promptu Ollama pominęła większość tokenów (`prompt eval cached: 23/27`, `32/33`). Wtedy `prompt eval rate` jest bezwartościowy. W benchmarku każde powtórzenie dostaje unikalny prompt, a prefill mierzymy na długich promptach (500–2000 tokenów).

### W5. `ollama ps` nie odzwierciedla rzeczywistej zajętości VRAM
Qwen Q4 według `ollama ps` jest mniejszy od Bielika Q4 (3,1 vs 3,2 GB), a według `nvidia-smi` zajmuje ~600 MiB więcej. Pamięć mierzymy przez `nvidia-smi`.

### W6. Kontekst domyślny to 4096 tokenów
W benchmarku `num_ctx` jest ustawiany jawnie.

### W7. Obserwacje jakościowe (anegdotyczne, n = 1)
- **Qwen** (Q4 i Q8): błędy faktyczne i halucynacje (np. „wykrywanie porywania dzieci”, „zapadanie się bagażu”), błędy językowe i kalki („kamerą ruchu (AI)”, „routér”, „IP-ization”). Definicję monitoringu sprowadza do analityki AI.
- **Bielik** (Q4 i Q8): poprawna polszczyzna, odpowiedzi rzeczowe. Zdarzają się nieścisłości merytoryczne (np. analog „zwykle do 1080p”, „eliminuje potrzebę kosztownej infrastruktury kablowej”).
- Wniosek: zadania z dziedziny CCTV i sieci, oceniane przez eksperta dziedzinowego, mogą być jedną z kategorii testu jakości.

### W8. Wymuszenie wszystkich warstw na GPU (`num_gpu 99`): Qwen Q8_0 się mieści

Procedura (tryb interaktywny):

```powershell
ollama run qwen3.5:4b-q8_0 --think=false --verbose
```
```
/set parameter num_gpu 99
Wymień trzy wady kamer analogowych.
```

| Qwen Q8_0 | Domyślnie (Ollama) | `num_gpu 99` |
|---|---|---|
| Podział CPU/GPU | 34% / 66% | **100% GPU** |
| `ollama ps` SIZE | 5,7 GB | 5,0 GB |
| VRAM zajęty (`nvidia-smi`) | 4766 MiB | **5913 MiB** (wolne ~230 MiB) |
| Generowanie [tok/s] | 19,5–20,3 | **46,8–47,1** |

Wnioski:
- Ostrożny estymator pamięci Ollamy kosztuje w tej konfiguracji **~2,3 raza** szybkości generowania.
- Przy pełnym GPU relacja Q4 / Q8 dla Qwena wynosi 65,6 / 47,0 ≈ 1,4×, zgodnie z oczekiwaniem wynikającym z rozmiaru wag.
- Zapas VRAM jest minimalny (~230 MiB). Przy większym `num_ctx` lub dłuższych promptach możliwy jest brak pamięci albo przeniesienie danych przez sterownik do pamięci współdzielonej (spadek wydajności). Każdy pomiar Q8 musi być kontrolowany przez `ollama ps` i `nvidia-smi`.
- Uwaga: w trybie interaktywnym `ollama run` drugi prompt zawiera historię rozmowy (404 tokeny promptu). Skrypt benchmarku wysyła niezależne zapytania.

### W9. Bielik Q8_0 z `num_gpu 99` również się mieści

| Bielik Q8_0 | Domyślnie (Ollama) | `num_gpu 99` |
|---|---|---|
| Podział CPU/GPU | 21% / 79% | **100% GPU** |
| `ollama ps` SIZE | 5,4 GB | 5,3 GB |
| VRAM zajęty (`nvidia-smi`) | 4632 MiB | **5612 MiB** (wolne ~530 MiB) |
| Generowanie [tok/s] | 24,3–24,6 | **44,6–44,9** (~1,8×) |

### W10. Podsumowanie: wszystkie 4 konfiguracje w 100% na GPU

| Konfiguracja | Generowanie [tok/s] | VRAM [MiB] | Uwagi |
|---|---|---|---|
| Qwen Q4_K_M | 65,6 | 4150 | domyślnie 100% GPU |
| Bielik Q4_K_M | 61,2 | 3546 | domyślnie 100% GPU |
| Qwen Q8_0 | 47,0 | 5913 | wymaga `num_gpu 99`, zapas ~230 MiB |
| Bielik Q8_0 | 44,7 | 5612 | wymaga `num_gpu 99`, zapas ~530 MiB |

Spadek szybkości przy przejściu Q4 → Q8 jest u obu modeli niemal identyczny: Qwen 1,40×, Bielik 1,37×.

### W11. Obserwacje jakościowe z testu „wady kamer analogowych”
- **Bielik** zinterpretował „kamery analogowe” jako aparaty i kamery na kliszę („filmy fotograficzne”, „wywoływanie filmów”). Qwen zrozumiał kontekst CCTV. Wniosek: prompty w benchmarku muszą być jednoznaczne (np. „analogowe kamery CCTV”), inaczej mierzymy zgadywanie intencji, a nie wiedzę.
- **Bielik dał dwie identyczne odpowiedzi** (`temperature 0.1`, rozkład bliski deterministycznemu), a **Qwen dwie różne** (`temperature 1`). To praktyczna ilustracja wpływu temperatury i potwierdzenie, że parametry próbkowania trzeba ujednolicić.

## 4a. Kalibracja skryptu E1 (2026-11-23)

Przebieg: `python benchmark\e1_wydajnosc.py --powtorzenia 1 --rozgrzewka 1 --konfiguracje Q4 B4`. Pliki: `results/e1_20261123_185217_kalibracja_*`.

| Konf. | Rozmiar (wpisy) | Tokeny promptu | Prefill [tok/s] | Generowanie [tok/s] | TTFT klient [ms] | J/tok |
|---|---|---|---|---|---|---|
| Q4 | S (3) | 261 | 717 | 64,4 | 2513 | 0,90 |
| Q4 | M (30) | 1483 | 1907 | 64,5 | 2919 | 0,89 |
| Q4 | L (95) | **2050 (ucięty)** | 2011 | 62,9 | 3161 | 0,95 |
| B4 | S (3) | 239 | 812 | 63,2 | 2409 | 0,89 |
| B4 | M (30) | 1336 | 1420 | 61,2 | 3081 | 0,99 |
| B4 | L (95) | 4015 | 1599 | 45,6 | 4606 | 1,14 |

### W12. Narzut ~2 s na każde zapytanie przez „localhost” na Windows
Czas po stronie klienta był stale o ~2075 ms dłuższy niż czas raportowany przez serwer, niezależnie od długości promptu (`load_ms` 5–11 ms). Przyczyna: na Windows nazwa `localhost` jest najpierw rozwiązywana na IPv6 `::1`, na którym Ollama nie nasłuchuje, i dopiero po nieudanej próbie połączenia klient przechodzi na IPv4. **Poprawka:** skrypt łączy się z `http://127.0.0.1:11434`. Wartości TTFT z kalibracji są zawyżone o ~2 s.

### W13. Ciche ucinanie promptu przez Ollamę
Prompt L (95 wpisów) dla Qwena miał tylko 2050 tokenów zamiast oczekiwanych ~4400. Ollama ucięła prompt przekraczający `num_ctx` **bez błędu**. **Poprawki:** rozmiar L zmniejszony do 70 wpisów (Qwen ~3300, Bielik ~3000 tokenów) oraz automatyczna kontrola liniowości (tokeny na wpis dla S–M vs S–L) w podsumowaniu skryptu.

### W14. Różna efektywność tokenizerów na tekście polskim
Ten sam tekst: Qwen ~45 tokenów na wpis, Bielik ~41 (ok. 10% mniej). Bielik przetwarza ten sam polski tekst w mniejszej liczbie tokenów, co przy tej samej liczbie tok/s oznacza szybsze przetworzenie treści. Do raportu: porównywać także czas na jednostkę treści, nie tylko tok/s.

### W15. Inne obserwacje
- Prefill rośnie z długością promptu (Q4: 717 → 1907 → 2011 tok/s), bo krótkie prompty nie wykorzystują w pełni równoległości GPU.
- Bielik przy ~4000 tokenach kontekstu: generowanie spada z ~61 do 45,6 tok/s (koszt uwagi na długim kontekście, dodatkowo przekroczenie `num_ctx` w trakcie generowania). Do zweryfikowania w pełnym pomiarze z L=70.

### W16. Obniżony limit mocy GPU (40 W zamiast 60 W)
Drugi przebieg kalibracji (`results/e1_20261123_185827_kalibracja_40W_*`): generowanie ~36 tok/s zamiast ~64, moc ~40 W, obciążenie GPU 89–95%, temperatura bez zmian. `nvidia-smi -q -d POWER`: `Current Power Limit 40.00 W`, `Default 60.00 W`, `Max 65.00 W`. Liczniki `Clocks Event Reasons Counters`: SW Power Capping ~556 s, SW Thermal Slowdown ~477 s od startu systemu. Przy tej samej pracy zużycie energii było wyższe: 1,03–1,20 J/tok przy 40 W vs 0,89–0,99 J/tok przy ~58 W.

**Poprawki w skrypcie:** kontrola limitu mocy przed startem, limit próbkowany w trakcie pomiaru (kolumna `limit_mocy_min_w`), stan zasilania na początku i na końcu w `_meta.json`. Uwaga: po przełączeniu trybu zasilania na „Najlepsza wydajność” sterownik raportuje `power.limit = [N/A]`, więc weryfikacja odbywa się na podstawie zmierzonej mocy.

### W17. Boost i stan ustalony: GPU laptopa utrzymuje pełną moc tylko ~30 s
Przebieg `results/e1_20261123_191333_przerwany_boost_*` (Dell Inspiron 16 Plus 7610, zasilacz, tryb „Najlepsza wydajność”):

| Pomiary | Czas | Moc przy generowaniu | Temp. | Taktowanie | Generowanie |
|---|---|---|---|---|---|
| 1–4 | 0–~20 s | 58–60 W | 62→67°C | ~1300 MHz | ~64 tok/s |
| 5 | ~25 s | 58 W | 68°C | 1219 MHz | 57 tok/s |
| 6–8 | od ~30 s | ~40 W | 66–68°C | ~590 MHz | ~36 tok/s |

Platforma laptopa pozwala na boost ~60 W przez ~30 s obciążenia (do ~68°C), potem utrzymuje limit ~40 W. Wydajność w stanie ustalonym jest o ~44% niższa niż w boost. Pomiary mieszające oba stany są bezwartościowe.

**Decyzje:**
1. E1 mierzony w **stanie ustalonym**: przed pomiarami każda konfiguracja jest rozgrzewana ciągłym obciążeniem (min. 90 s), aż 3 kolejne zapytania mieszczą się w ±5% tok/s. Przebieg rozgrzewki jest zapisywany w `_meta.json`, a pomiary z mocą >15% powyżej stanu ustalonego oznaczane.
2. Nowy eksperyment **E5 „boost vs stan ustalony”**: start z ostygniętego GPU (≤50°C), 300 s ciągłej generacji, szereg czasowy 1 s (tok/s, W, °C, MHz).

### W18. Pierwszy przebieg E5: boost zależy od „pamięci” platformy, a stan ustalony dryfuje z temperaturą
Pliki: `results/e5_20261123_192938_pierwszy_*` (szereg 1 s, 300 s na konfigurację).

| | Boost (pierwsze 20 s) | Stan ustalony (ostatnie 60 s) | Spadek | Moment spadku |
|---|---|---|---|---|
| Q4 (start 50°C, po 5 s oczekiwania) | 62,9 tok/s, 57,9 W, 60°C | 32,6 tok/s, 39,9 W, 74°C | 48,1% | 35 s |
| B4 (start 50°C, po 240 s chłodzenia, bezpośrednio po Q4) | 36,2 tok/s, 38,1 W, 57°C | 30,6 tok/s, 40,0 W, 75°C | 15,4% | brak boostu |

Wnioski:
- Q4 dostał boost ~60 W przez 35 s. B4, mimo ochłodzenia GPU do 50°C, od pierwszej sekundy pracował przy 40 W. **O boost decyduje coś więcej niż temperatura GPU** (prawdopodobnie temperatura obudowy lub budżet energii z ostatnich minut). **Decyzja:** E5 uruchamiany osobno dla każdego modelu, z min. 10 min bezczynności przed startem.
- Przy stałej mocy 40 W szybkość nadal spada wraz z temperaturą: Q4 ~36 → ~33 tok/s, B4 ~37 → ~31 tok/s w ciągu 5 min (GPU 57 → 75°C). Konfiguracja mierzona później pracuje na cieplejszym GPU, więc pomiary blokowe (najpierw cały Q4, potem cały B4) faworyzują model mierzony jako pierwszy.
- **Decyzja dla E1:** (1) rozgrzewka do równowagi termicznej (zmiana temp. ≤1°C w 60 s oraz 3 zapytania w ±5% tok/s, min. 180 s); (2) konfiguracje przeplatane w rundach z rotacją kolejności (runda 1: Q4→B4→Q8→B8, runda 2: B4→Q8→B8→Q4, …).

### W19. Pętla powtórzeń Bielika i niejednakowe parametry próbkowania
Przebieg E1 `results/e1_20261123_194414_przerwany_petla_*` zakończył Q4 i Q8 (po 30 pomiarów, stan ustalony: Q4 ~31,5 tok/s, Q8 ~24,1 tok/s przy 40 W i ~77°C), po czym przerwał się przy B4: `RuntimeError: prediction aborted, token repeat limit reached`. Bielik przy `temperature 0` wpadł w pętlę powtórzeń, a Ollama przerwała generowanie.

Przyczyna: skrypt ustawiał jawnie tylko `temperature`, `seed`, `num_ctx`, `num_gpu` i `num_predict`, więc pozostałe parametry brały się z Modelfile. **Qwen miał `presence_penalty 1.5`** (kara za powtórzenia), a **Bielik nie miał żadnej kary**. Parametry nie były więc identyczne, wbrew założeniu.

**Poprawki:**
- wszystkie parametry próbkowania podawane jawnie i identycznie: `top_k 40`, `top_p 0.95`, `min_p 0`, `repeat_penalty 1.1`, `repeat_last_n 64`, `presence_penalty 0`, `frequency_penalty 0`,
- błąd generowania nie przerywa skryptu: pomiar jest zapisywany z kolumną `blad`, liczony osobno i pomijany w średnich.

Wyniki Q4 i Q8 z tego przebiegu są nieporównywalne z nowymi: inne parametry próbkowania i brak równowagi termicznej.

## 5. Konsekwencje dla projektu benchmarku

1. Rozgrzewka przed każdą serią pomiarów; zimny, ciepły i gorący start jako osobny eksperyment.
2. Unikalne prompty w każdym powtórzeniu; osobne prompty długie do pomiaru prefill.
3. VRAM z `nvidia-smi`, podział CPU/GPU z `ollama ps`.
4. Jawne `num_ctx`, `temperature`, `seed`, `num_predict`; dla Qwena `think` ustawione jawnie.
5. Propozycja: eksperyment główny z `num_gpu 99` (wszystkie konfiguracje w 100% na GPU, czyste porównanie modeli i kwantyzacji) oraz eksperyment dodatkowy dla Q8_0: domyślny przydział warstw vs `num_gpu 99` (koszt ostrożnego estymatora Ollamy).
