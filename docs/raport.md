# Lokalne modele językowe po polsku na laptopie z 6 GB VRAM: Qwen 3.5 4B vs Bielik v3 4.5B

**Raport z projektu.** Przedmiot: Ocena efektywności systemów komputerowych (projekt własny). Pomiary: 22–29 listopada 2026, analiza: 2 grudnia 2026.

Repozytorium: kod, dane, wyniki surowe i ten raport. Instrukcja odtworzenia: [README](../README.md).

---

## Streszczenie

Porównano dwa małe modele językowe uruchamiane lokalnie w Ollamie na laptopie z kartą RTX 3060 Laptop (6 GB VRAM):

- **Qwen 3.5 4B:** model ogólny, wielojęzyczny;
- **Bielik v3 4.5B:** model trenowany pod język polski.

Badano dwie kwantyzacje (Q4_K_M i Q8_0) oraz tryb myślenia Qwena. Daje to **5 konfiguracji**. Benchmark ma dwie części:

- **wydajność** (E1, E4, E5): szybkość, VRAM, energia, zachowanie termiczne;
- **jakość** (E2): 141 zadań po polsku w 6 kategoriach, ponad 700 odpowiedzi.

Najważniejsze wyniki:

1. **Najlepszy kompromis daje Qwen Q4_K_M bez myślenia (Q4).** Indeks jakości 67,7% przy średnio 6,4 s na zadanie. Jest szybszy od wszystkich pozostałych konfiguracji i wśród konfiguracji bez myślenia ma najwyższy indeks.
2. **Tryb myślenia podnosi jakość o 9,2 p.p., ale kosztuje 8,3 raza więcej czasu.** Istotnie pomaga tylko w pracy na danych (K3: 90% vs 50%). Przy kontekście 4096 tokenów 25–40% odpowiedzi w zadaniach otwartych zostaje uciętych.
3. **Kwantyzacja Q8_0 nie poprawia jakości w żadnej kategorii**, a generowanie jest 1,28 raza wolniejsze. Na tym sprzęcie Q8 nie ma uzasadnienia.
4. **Qwen istotnie lepiej wykonuje polecenia** (K4: 90–95% vs 40–45%), a **Bielik pisze poprawniejszą polszczyzną** (2,4 raza mniej błędów na 100 słów). W pozostałych kategoriach (wiedza, rozumowanie, praca na danych, rozmowa, wiedza dziedzinowa) różnice między modelami są nieistotne.
5. **Żaden model nie nadaje się na samodzielnego eksperta CCTV i sieci.** Średnia ocena wynosi 1,1–1,8 na 3, a w 68 z 75 odpowiedzi są błędy merytoryczne.
6. **Wydajność ogranicza budżet mocy laptopa, nie pamięć.** Po ok. 30 s GPU schodzi z ~60 W do 40 W, generowanie spada o połowę i wykorzystuje tylko 31–43% przepustowości pamięci.
7. **Domyślny przydział warstw w Ollamie kosztuje 23–40% szybkości** w wariantach Q8 i odwraca ranking modeli. Parametr `num_gpu` trzeba ustawiać jawnie.

![Kompromis jakość–czas](../analysis/wykresy/01_kompromis_jakosc_czas.png)

---

## 1. Cel i pytanie badawcze

> Która konfiguracja (model × kwantyzacja × tryb myślenia) daje najlepszy kompromis między **wydajnością**, **zużyciem zasobów** i **jakością odpowiedzi** w zadaniach **w języku polskim** na sprzęcie konsumenckim z 6 GB VRAM?

Motywacja jest praktyczna. Mały model lokalny działa bez wysyłania danych do chmury i bez kosztów API, a to ma znaczenie przy danych firmowych, na przykład konfiguracjach sieci czy logach rejestratorów. Pytanie brzmi, czy na typowym laptopie taki model jest wystarczająco szybki i dobry i którą konfigurację wybrać.

Bielik był trenowany głównie na tekstach polskich, więc ma w tym badaniu przewagę „gospodarza”. To świadomy wybór: badamy przydatność modeli dla polskiego użytkownika. Wyniki nie przenoszą się wprost na inne języki.

## 2. Środowisko testowe

| Element | Wartość |
|---|---|
| Laptop | Dell Inspiron 16 Plus 7610 |
| CPU | Intel Core i7-11800H, 8 rdzeni / 16 wątków |
| RAM | 32 GB DDR4 3200 MT/s, dwa kanały |
| GPU | NVIDIA GeForce RTX 3060 Laptop, 6 GB GDDR6, szyna 192 bity, TGP 65 W |
| Pamięć GPU | maks. 6001 MHz (12 Gb/s, 288 GB/s); w obliczeniach CUDA 5501 MHz (264 GB/s) |
| Zasilanie GPU w praktyce | boost ~60 W przez ok. 30 s, potem stały limit ~40 W (W17) |
| System | Windows 11 Pro 25H2, sterownik NVIDIA 596.36 |
| Oprogramowanie | Ollama 0.40.16, Python 3.13, llama.cpp b12602 (kwantyzacja Bielika), LanguageTool 6.8 |

Warunki każdego pomiaru: zasilacz podłączony, tryb zasilania „Najlepsza wydajność”, zamknięte aplikacje używające GPU, jeden model w pamięci. Wersje Ollamy i modeli zostały zamrożone na czas całego projektu.

## 3. Modele i konfiguracje

| | Qwen 3.5 4B | Bielik v3 4.5B Instruct |
|---|---|---|
| Parametry | 4,2 mld + enkoder obrazu 0,33 mld | 4,8 mld |
| Architektura | hybrydowa: 24 warstwy rekurencyjne (Gated DeltaNet) + 8 warstw z pełną uwagą | llama, 60 warstw z pełną uwagą; model powstał przez skalowanie Qwen2.5 3B (Depth Up-Scaling) |
| Kontekst | 262 144 tokeny | 8192 tokeny |
| Tryb myślenia | tak (domyślnie włączony) | nie |
| Licencja | Apache 2.0 | Apache 2.0 |

| ID | Model w Ollamie | Kwantyzacja | Wagi (GGUF) | Myślenie | Źródło |
|---|---|---|---|---|---|
| **Q4** | `qwen3.5:4b` | Q4_K_M | 2,64 GB | nie | biblioteka Ollamy |
| **Q4T** | `qwen3.5:4b` | Q4_K_M | 2,64 GB | **tak** | biblioteka Ollamy |
| **Q8** | `qwen3.5:4b-q8_0` | Q8_0 | 4,47 GB | nie | biblioteka Ollamy |
| **B4** | `bielik-4.5b-v3:q4_K_M` | Q4_K_M | 2,88 GB | n/d | kwantyzacja własna z FP16 (`llama-quantize`) |
| **B8** | `SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0` | Q8_0 | 5,06 GB | n/d | SpeakLeash |

Q4, Q8, B4 i B8 tworzą **układ czynnikowy 2²** (model × kwantyzacja), który pozwala oddzielić efekt modelu, efekt kwantyzacji i ich interakcję. Q4T odpowiada na osobne pytanie: ile jakości daje tryb myślenia i jakim kosztem.

Kwantyzacja zapisuje wagi na mniejszej liczbie bitów. Q8_0 używa ok. 8,5 bita na wagę i jest praktycznie nieodróżnialna od FP16. Q4_K_M używa ok. 4,8 bita na wagę i zostawia najbardziej wrażliwe tensory w wyższej precyzji. Mniej bitów to mniej bajtów do przeczytania na każdy token i mniejsze zużycie VRAM. Ceną może być spadek jakości.

## 4. Metodyka

### 4.1. Parametry wspólne

Wszystkie konfiguracje mają te same, jawnie ustawione parametry:

- `temperature 0`, `seed 42`;
- `top_k 40`, `top_p 0.95`, `min_p 0`;
- `repeat_penalty 1.1`, `repeat_last_n 64`, `presence_penalty 0`, `frequency_penalty 0`;
- `num_ctx 4096`, `num_gpu 99`, czyli cały model na GPU.

Jawne parametry są konieczne, bo Ollama bierze pominięte wartości z pliku modelu, a te się różnią. Qwen ma domyślnie karę za powtórzenia 1,5, a Bielik żadnej. Przy niejednakowych parametrach Bielik wpadł w pętlę powtórzeń (W19).

### 4.2. E1: wydajność

| Element | Ustalenie |
|---|---|
| Obciążenie | prompty o kontrolowanej długości: S ~250, M ~1400, L ~3200 tokenów; generowanie 256 tokenów |
| Unikanie cache | każdy prompt zaczyna się unikalnym prefiksem, bo Ollama pomija powtórzone tokeny i zawyża prefill (W4) |
| Powtórzenia | 10 rund; w rundzie każda konfiguracja raz z każdym rozmiarem, kolejność konfiguracji rotuje |
| Stan termiczny | rozgrzewka do równowagi (trend temperatury ≤1°C w 120 s i 3 zapytania w ±5% tok/s, min. 180 s); po zmianie modelu zapytanie dogrzewające |
| Metryki | prefill i generowanie [tok/s] z liczników Ollamy, TTFT i czas całkowity po stronie klienta, VRAM, moc, temperatura i zegary z `nvidia-smi` co 200 ms, energia na token [J/tok] |
| Statystyka | średnia z 95% CI (t-Studenta), **ilorazy sparowane** w tej samej rundzie i rozmiarze, efekty układu 2², dryf na rundę |

Przeplatanie rund to najważniejsza decyzja projektu E1. Pilotaż z pomiarami blokowymi (najpierw cały Q4, potem Q8, B4 i B8) zawyżył przewagę Qwena z 4% do 12%. Q4 był mierzony na chłodniejszym GPU, a temperatura obniża szybkość (W20).

### 4.3. E4 i E5

- **E4: koszt domyślnego przydziału warstw.** Q8 i B8 z `num_gpu 99` porównane z tymi samymi modelami bez tego parametru (Ollama sama szacuje, ile warstw zmieści w VRAM). Metoda jak w E1, 5 rund.
- **E5: boost vs stan ustalony.** Start z ostygniętego GPU (≤50°C), 300 s ciągłego generowania, zapis co 1 s: tok/s, moc, temperatura, taktowanie. Jeden przebieg dla Q4 i B4, wynik opisowy.

Eksperyment E3 (zimny, ciepły i gorący start modelu) nie został wykonany. Wymagał restartu systemu przed każdym pomiarem, a nie wpływa na pytanie badawcze. Trafił do perspektyw rozwoju.

### 4.4. E2: jakość

| Kategoria | Zadań | Na czym polega | Ocena |
|---|---|---|---|
| K1. Wiedza (egzaminy CKE) | 50 (48 ocenianych) | pytania ABCD ze zbioru LLMzSzŁ, losowane ze stałym seedem; w praktyce głównie egzaminy zawodowe | automatyczna: zgodność litery |
| K2. Rozumowanie | 20 | zadania tekstowe z odpowiedzią liczbową; wyniki liczone w kodzie | automatyczna: liczba z tolerancją |
| K3. Praca na danych | 20 | CSV z inwentarzem kamer, dziennik zdarzeń rejestratora, konfiguracja switcha; odpowiedź w JSON; dane i poprawne odpowiedzi z generatora | automatyczna: wszystkie pola JSON |
| K4. Wykonywanie poleceń | 20 | 35 reguł sprawdzanych programem, wzór IFEval | automatyczna: strict i loose |
| K5. CCTV i sieci | 15 | pytania otwarte z praktyki autora, z wzorcem i rubryką 0–3 | sędzia LLM + walidacja ekspercka |
| K6. Rozmowa | 16 | rozmowy dwuturowe z MT-Bench PL (pisanie, odgrywanie ról, humanistyka, rozumowanie) | porównanie parami: sędzia LLM + walidacja człowieka |
| Język | K4–K6 | błędy na 100 słów | LanguageTool (pl-PL) |

Szczegóły kategorii:

- **Wielkość zestawu:** 141 zadań × 5 konfiguracji, ponad 700 odpowiedzi. Przy `temperature 0` odpowiedzi są praktycznie deterministyczne, więc zamiast powtórzeń jest więcej zadań.
- **Ocena automatyczna** (`benchmark/ocena.py`) ma testy jednostkowe. Została poprawiona po przeglądzie prawdziwych odpowiedzi (W23): na przykład Bielik podawał odpowiedź w formacie LaTeX `\boxed{B}`, czego testy napisane przed przebiegiem nie przewidziały.
- **Limit tokenów:** 1024 dla K1–K4 i 3072 dla K5 (W25). Q4T zawsze ma 3072 tokeny na myślenie i odpowiedź razem, tyle mieści się w `num_ctx 4096`.

**Sędzia LLM (K5, K6).** Ręczna ocena 75 odpowiedzi K5 i 96 werdyktów K6 zajęłaby jednemu oceniającemu ok. 4 h. Ten oceniający znał już style modeli, więc nie byłby w pełni ślepy. Dlatego wszystkie odpowiedzi ocenił model `gemini-4-hydrogen` (W24, W26):

- sędzia widzi tylko dane ze strony oceny, a klucz konfiguracji jest w osobnym pliku;
- w K6 każde porównanie jest oceniane w obu kolejnościach A/B, a gdy werdykty się różnią, liczy się remis;
- człowiek ocenia losowy podzbiór do walidacji, zanim zobaczy oceny sędziego;
- decyzję o użyciu sędziego podjęto przed policzeniem jakichkolwiek ocen;
- koszt API: 3,27 $.

**LanguageTool.** Liczy błędy na 100 słów w odpowiedziach otwartych. Odpowiedzi przygotowano tak, żeby nie liczyć bloków kodu, adresów IP, nazw z polecenia ani słów ze słownika dziedzinowego (330 słów, np. NVR, RTSP, Hikvision). Poprawka W27b wyłączyła regułę kształtu cudzysłowów. Ten jeden nawyk Qwena (otwiera „, zamyka ") ponad dwukrotnie zawyżał jego wynik.

### 4.5. Statystyka

| Wynik | Metoda |
|---|---|
| Średnie wydajności | 95% CI t-Studenta |
| Porównania wydajności | ilorazy sparowane w tej samej rundzie i rozmiarze (dryf termiczny znosi się w ilorazie) |
| Trafność K1–K4 | odsetek z 95% CI Wilsona |
| Pary w K1–K4 | dokładny test McNemara (na tych samych zadaniach) |
| K5 | średnia 0–3, CI z bootstrapu; pary: dokładny test Wilcoxona |
| K6 | odsetek wygranych z CI Wilsona; dokładny test znaków |
| LanguageTool | błędy na 100 słów, CI z bootstrapu; pary: dokładny test Wilcoxona |
| Zgodność oceniających | kappa Cohena (K6), kappa ważona kwadratowo (K5) |
| Wielokrotne porównania | **korekta Holma** w obrębie kategorii (5 par, w K6 3 pary) |
| Indeks jakości | średnia K1–K5 z równymi wagami, CI z bootstrapu warstwowego po zadaniach (10 000 losowań) |

### 4.6. Zasady rzetelności

- **Decyzje przed wynikami.** Każda zmiana metody jest zapisana w dokumentacji jako decyzja W1–W28 z datą, uzasadnieniem i informacją, czy zapadła przed policzeniem wyników.
- **Zamrożony zakres.** Od 24 listopada nowe pomysły trafiały do „Perspektyw rozwoju”, a do projektu wchodziły tylko poprawki konieczne, bez których wynik byłby błędny.
- **Kontrola odtwarzalności.** Skrypt analizy liczy wszystko od nowa z surowych danych i sprawdza 28 liczb z dokumentacji. Wszystkie się zgadzają.

## 5. Wyniki: wydajność

### 5.1. Szybkość generowania (E1)

| Konf. | Generowanie S / M / L [tok/s] | Prefill L [tok/s] | TTFT L [s] | VRAM [MiB] | J/tok |
|---|---|---|---|---|---|
| Q4 | 29,9 / 29,7 / 29,3 | 1416 | 2,43 | 4020 | 1,34–1,37 |
| Q8 | 23,3 / 23,2 / 22,9 | 1378 | 2,50 | 5776 | 1,71–1,74 |
| B4 | 28,9 / 28,5 / 27,9 | 1010 | 3,02 | 3418 | 1,38–1,44 |
| B8 | 22,3 / 22,1 / 21,7 | 962 | 3,17 | 5468 | 1,79–1,85 |

Średnie z 10 rund przy ~80°C (zakres 75–83°C), 95% CI ±0,6–1,1 tok/s. Pełna tabela: `analysis/tabele/t01_e1_wydajnosc.md`.

![Szybkość generowania](../analysis/wykresy/03_e1_generowanie.png)

**Ilorazy sparowane i układ 2².** Ilorazy z tej samej rundy znoszą dryf termiczny, więc są wynikiem głównym E1:

| Porównanie | Iloraz generowania (95% CI) |
|---|---|
| Q4 / B4 | 1,043 ± 0,005 |
| Q8 / B8 | 1,051 ± 0,004 |
| Q4 / Q8 | 1,282 ± 0,006 |
| B4 / B8 | 1,291 ± 0,004 |
| **efekt modelu** (Qwen / Bielik) | **1,047 ± 0,004** |
| **efekt kwantyzacji** (Q4 / Q8) | **1,286 ± 0,003** |
| interakcja | 0,993 ± 0,006 |

![Ilorazy sparowane](../analysis/wykresy/06_e1_ilorazy.png)

- **Kwantyzacja waży ok. 5,5 raza więcej niż wybór modelu** (w skali logarytmicznej). Interakcji praktycznie nie ma: oba modele tracą na Q8 tyle samo.
- **Qwen generuje o 4–5% szybciej**, a jego przewaga rośnie z długością kontekstu (S +3,4%, L +5,2%). Wyjaśnia to architektura (sekcja 5.3).
- **Prefill Qwena jest przy długich promptach o 33–40% szybszy.** Dlatego mimo ~11% więcej tokenów na ten sam polski tekst (W14) Qwen ma krótszy czas do pierwszego tokenu przy M i L.
- **Bielik zajmuje mniej VRAM** (B4 3418 vs Q4 4020 MiB). Qwen trzyma w pamięci także enkoder obrazu. Warianty Q8 mieszczą się w 6 GB z zapasem tylko 370–680 MiB.
- **Energia:** przy stałej mocy ~40 W energia na token to po prostu odwrotność szybkości. Q4 zużywa ok. 22% mniej energii na token niż Q8.

![Prefill i TTFT](../analysis/wykresy/04_e1_prefill_ttft.png)

![VRAM i energia](../analysis/wykresy/05_e1_vram_energia.png)

### 5.2. Dryf termiczny: wąski przedział ufności nie znaczy poprawny wynik

Mimo rozgrzewki GPU nagrzewało się przez cały przebieg: od 75°C w rundzie 1 do 83°C w rundzie 10. Przy stałej mocy 40 W wyższa temperatura zwiększa prądy upływu, więc na taktowanie zostaje mniej mocy. Generowanie spadało o **1,3–1,4% na rundę** we wszystkich konfiguracjach (czułość −1,7…−1,9% na °C, korelacja z temperaturą r = −1,0).

![Dryf termiczny](../analysis/wykresy/07_e1_dryf_termiczny.png)

Dryf jest wspólny dla wszystkich konfiguracji, bo rundy były przeplatane, a średnie temperatury konfiguracji różnią się tylko o 0,5°C. W ilorazach dryf się znosi: ich CI to ±0,4–1,2%, a CI wartości bezwzględnych ±3%. W pilotażu z pomiarami blokowymi CI były wąskie (±0,02–0,4 tok/s), a mimo to przewaga Qwena była zawyżona trzykrotnie. **Wąski przedział ufności mierzy tylko rozrzut losowy i nie chroni przed błędem systematycznym.** Przed nim chroni projekt eksperymentu.

### 5.3. Roofline: co ogranicza szybkość generowania

Przy generowaniu każdy token wymaga odczytu z VRAM wszystkich wag modelu oraz cache KV. Górny limit szybkości to więc przepustowość pamięci podzielona przez liczbę bajtów czytanych na token. Rozmiary wag i architekturę odczytano z nagłówków plików GGUF (`analysis/rozmiary_gguf.py`).

| | Qwen 3.5 4B | Bielik v3 4.5B |
|---|---|---|
| Wagi czytane na token, Q4 / Q8 | 2,64 / 4,47 GB | 2,84 / 4,99 GB |
| Cache KV na token kontekstu (f16) | 32 KiB (tylko 8 z 32 warstw ma pełną uwagę) | 60 KiB (60 warstw) |

![Roofline](../analysis/wykresy/08_roofline.png)

| Pomiar | Odsetek limitu 264 GB/s | Osiągnięta przepustowość |
|---|---|---|
| E1, 40 W: Q4, B4 | 31–32% | 82–85 GB/s |
| E1, 40 W: Q8, B8 | 40–43% | 107–112 GB/s |
| E5, boost ~60 W: Q4 | 67% | 176 GB/s |

Wnioski:

- **W pracy ciągłej szybkość ogranicza budżet mocy GPU, nie pamięć.** Przy 40 W zegar rdzenia spada do 440–540 MHz, a generowanie wykorzystuje jedną trzecią przepustowości. Sam boost do ~60 W podwaja szybkość przy tej samej liczbie bajtów na token.
- **To wyjaśnia, dlaczego Q4 jest tylko 1,28 raza szybsze od Q8, choć czyta 1,7 raza mniej bajtów.** Dekwantyzacja Q4_K_M wymaga więcej obliczeń na bajt niż Q8_0. Gdy brakuje mocy obliczeniowej, ta różnica zjada część zysku z mniejszego rozmiaru. Q8 osiąga więc wyższą przepustowość (107–112 vs 82–85 GB/s).
- **Architektura wyjaśnia, czemu Bielik zwalnia z długością kontekstu szybciej niż Qwen.** Na każdy token kontekstu Bielik czyta prawie dwa razy więcej cache KV. Model czysto pamięciowy przewiduje spadek S → L o 5,6% dla B4 i 3,5% dla Q4. Zmierzono 3,5% i 1,9%, czyli ok. 55–65% przewidywanego. Generowanie jest więc ograniczone przez pamięć tylko częściowo.

### 5.4. Boost i stan ustalony (E5)

![Boost vs stan ustalony](../analysis/wykresy/10_e5_boost.png)

- **Qwen Q4 utrzymał boost przez 35 s:** 62,9 tok/s przy 58 W. Potem GPU zeszło do limitu 40 W, a generowanie spadło o 48% do 32,6 tok/s.
- **Bielik, mierzony zaraz po Qwenie, nie dostał boostu wcale.** GPU zdążyło ostygnąć do 50°C, ale od pierwszej sekundy pracowało przy 40 W. O boost decyduje więc nie tylko temperatura GPU, ale też stan całej platformy, na przykład temperatura obudowy lub budżet energii z ostatnich minut.

Konsekwencje dla metodyki: krótkie testy bez rozgrzewki mierzą boost, a nie typową pracę. Pomiary mieszające oba stany są bezwartościowe.

### 5.5. Koszt domyślnego przydziału warstw (E4)

![E4](../analysis/wykresy/09_e4_przydzial_warstw.png)

Bez parametru `num_gpu` Ollama zostawia ok. 1,4 GB VRAM wolne i przenosi część warstw na CPU:

| | Qwen Q8 | Bielik Q8 |
|---|---|---|
| Model na GPU (przydział domyślny) | 65,5% | 79,3% |
| Spowolnienie generowania (S / M / L) | ×1,60 / ×1,65 / ×1,76 | ×1,21 / ×1,29 / ×1,41 |
| Spowolnienie łącznie | **×1,67** | **×1,30** |

- Część modelu na CPU korzysta z pamięci DDR4 (~51 GB/s zamiast 264 GB/s), więc ona wyznacza tempo. Strata rośnie z długością kontekstu.
- **Przy ustawieniach domyślnych ranking modeli się odwraca.** Bielik Q8 jest o 22% szybszy od Qwena Q8, bo Ollama zostawia mu na GPU większą część modelu. Porównania szybkości modeli bez kontroli przydziału warstw mierzą estymator pamięci Ollamy, a nie modele.
- Strata jest mniejsza niż w teście wstępnym (2,3× i 1,8×), bo tamten pomiar był w fazie boost. W stanie ustalonym zwalnia ta część pracy, którą wykonuje GPU, a część wykonywana na CPU nie, więc udział wolnej części w całkowitym czasie maleje (prawo Amdahla).

## 6. Wyniki: jakość

### 6.1. Przegląd kategorii

| Konf. | K1 wiedza | K2 rozumowanie | K3 dane | K4 polecenia | K5 CCTV i sieci | **Indeks K1–K5** |
|---|---|---|---|---|---|---|
| Q4 | 56,2% | 95,0% | 50,0% | **95,0%** | 42,2% | 67,7% |
| Q4T | 64,6% | **100%** | **90,0%** | 70,0% | **60,0%** | **76,9%** |
| Q8 | 58,3% | 95,0% | 45,0% | 90,0% | 46,7% | 67,0% |
| B4 | **70,8%** | 90,0% | 40,0% | 45,0% | 35,6% | 56,3% |
| B8 | 60,4% | 95,0% | 40,0% | 40,0% | 35,6% | 54,2% |

K5 to średnia ocena sędziego podzielona przez 3. Przedziały ufności: `analysis/tabele/t05_jakosc.md`. Przy n = 15–48 mają one ±10–20 p.p.

![Mapa jakości](../analysis/wykresy/11_jakosc_mapa.png)

**Testy par po korekcie Holma** (wszystkie 33 porównania: `analysis/tabele/t07_testy_par.md`). Istotne są tylko:

| Kategoria | Para | Bilans zadań (X lepsza / remis / Y lepsza) | p | p (Holm) |
|---|---|---|---|---|
| K3 | Q4 vs Q4T | 0 / 12 / 8 | 0,008 | 0,039 |
| K4 | Q4 vs B4 | 10 / 10 / 0 | 0,002 | 0,010 |
| K4 | Q8 vs B8 | 10 / 10 / 0 | 0,002 | 0,010 |
| LanguageTool | Q4 vs B4 | 2 / 8 / 34 | < 0,0001 | < 0,0001 |
| LanguageTool | Q8 vs B8 | 3 / 11 / 30 | < 0,0001 | < 0,0001 |

Wnioski z kategorii:

- **K1: różnice nieistotne.** B4 ma najwyższy wynik (70,8%), ale p ≥ 0,17. Dochodzi zmienna zakłócająca: mimo polecenia „odpowiedz jedną literą” Bielik zawsze rozwiązywał zadanie na głos (184–225 tokenów), a Qwen bez myślenia odpowiadał samą literą.
- **K2: efekt sufitu.** Wszystkie konfiguracje mają 90–100%. Zadania na poziomie szkolnym nie rozróżniają modeli.
- **K3: tryb myślenia to jedyny czynnik, który robi różnicę** (90% vs 40–50%). Bez myślenia modele mylą się przy liczeniu i agregacji: średnia z 12 wartości, łączny czas przerw, wybór „najwięcej”.
- **K4: Qwen wyraźnie lepiej wykonuje polecenia.** Około jednej trzeciej porażek Bielika to nawyki formatowania: pogrubienia i bloki kodu wokół JSON-a (wynik loose 65–70%). Reszta to ignorowanie ograniczeń: limitu słów, podziału na akapity, wymaganego początku tekstu.
- **K5: tendencja na korzyść Q4T** (1,80 vs 1,27; p = 0,021, po korekcie 0,107). Jest zgodna z K3 i z oceną eksperta, ale po korekcie nie jest istotna.
- **Kwantyzacja Q4 → Q8 nie zmienia jakości w żadnej kategorii.** Wszystkie p po korekcie wynoszą ≥ 0,83.

![Jakość i czas w kategoriach](../analysis/wykresy/02_kompromis_kategorie.png)

### 6.2. K5: wiedza dziedzinowa CCTV i sieci

![K5](../analysis/wykresy/12_k5_rozklad_ocen.png)

**Żadna konfiguracja nie jest ekspertem.** Najwyższa średnia to 1,80 na 3 (Q4T). Sędzia wskazał błędy merytoryczne w 68 z 75 odpowiedzi, m.in.:

- zmyślone przepisy;
- odwrócone zależności między kodekami H.265 i H.264;
- „bioluminescencję” jako źródło światła w nocy.

Lokalny model 4B może być pomocą tylko z weryfikacją albo z dokumentacją podaną w kontekście (RAG).

**Walidacja sędziego (46 wspólnych ocen):**

- zgodność ±1 poziom: 87%;
- kappa ważona: 0,41, czyli zgodność umiarkowana;
- człowiek oceniał średnio o 0,46 poziomu łagodniej;
- w 5 z 6 dużych rozbieżności sędzia wskazał konkretne błędy, które przeszły przy ocenie ręcznej.

Człowiek przy długich odpowiedziach sprawdza głównie, czy są kluczowe elementy, a sędzia czyta każde zdanie. Kolejność na górze jest u obu oceniających ta sama: najwyżej Q4T, potem Q8.

### 6.3. K6: rozmowa

![K6](../analysis/wykresy/13_k6_rozmowa.png)

W rozmowie po polsku konfiguracje są nierozróżnialne. W każdej parze odsetek wygranych to 47–53%, a test znaków daje p = 1,0. Przewaga Qwena w wykonywaniu poleceń (K4) nie przenosi się na ocenę całościową rozmowy.

- **Wzór opisowy (nieistotny):** Bielik częściej wygrywa pierwszą odpowiedź (16 do 8), a Qwen odpowiedź na polecenie dodatkowe (12 do 6). To hipoteza do sprawdzenia na większej próbie.
- **Walidacja sędziego (32 werdykty):** zgodność z człowiekiem 66%, bez remisów 83%, kappa 0,46. W oryginalnej pracy MT-Bench GPT-4 zgadzał się z ludźmi w 66% i 85%, a ludzie między sobą w 63% i 81%.

### 6.4. Poprawność polszczyzny

![LanguageTool](../analysis/wykresy/14_languagetool.png)

**Bielik robi ok. 2,4 raza mniej błędów na 100 słów** (0,28–0,36 vs 0,77–0,86). To jedyna kategoria, w której widać przewagę „gospodarza”. Różnica dotyczy prawie wyłącznie pisowni. U Qwena wyrazy nieistniejące i źle odmienione zdarzają się ok. 8 razy częściej, np. „infraczerwionej”, „nagraniów”, a nawet słowa z mieszanym alfabetem. W gramatyce i interpunkcji różnic nie ma.

Kontrola odporności:

- wniosek nie zależy od słownika dziedzinowego (bez słownika p = 0,005 i 0,003);
- surowy LanguageTool bez żadnych wyjątków nie rozróżnia modeli, bo w tekstach technicznych większość jego zgłoszeń pisowni to fałszywe alarmy (nazwy, skróty).

### 6.5. Koszt trybu myślenia

![Czas w kategoriach](../analysis/wykresy/15_czas_kategorie.png)

| Kategoria | Tokeny myślenia (śr.) | Czas Q4T / Q4 | Ucięte odpowiedzi Q4T |
|---|---|---|---|
| K1 | 1538 | 50,2 / 0,2 s | 25% |
| K2 | 852 | 38,2 / 6,8 s | 0% |
| K3 | 1322 | 45,8 / 1,0 s | 10% |
| K4 | 1687 | 59,4 / 2,0 s | 30% |
| K5 | 1477 | 85,3 / 39,2 s | 40% |
| K6 (2 tury) | 3752 | 154 / 37 s | 75% rozmów z uciętą turą |

- **Myślenie pomaga, gdy się mieści.** Na nieuciętych pytaniach K1 Q4T rozwiązał 86%, a Q4 na tych samych 64%. W K4 Q4T rozwiązał wszystkie nieucięte zadania.
- **Przy `num_ctx 4096` myślenie często zużywa cały limit**, a odpowiedź nie powstaje: ucięta, pusta odpowiedź przegrywa z każdą inną. Ucięcia dotyczą przede wszystkim trudnych pytań.
- Wynik Q4T dotyczy więc tej konkretnej konfiguracji. Większy kontekst prawdopodobnie zwiększyłby zysk, ale także koszt.

## 7. Kompromis jakość–czas: odpowiedź na pytanie badawcze

| Konf. | Indeks K1–K5 (95% CI) | Różnica vs Q4 [p.p.] | Czas na zadanie | Front Pareto |
|---|---|---|---|---|
| **Q4** | 67,7% (61,1–73,9) | – | **6,4 s** | tak |
| **Q4T** | **76,9%** (70,4–82,9) | +9,2 (2,1…16,5) | 53,3 s | tak |
| Q8 | 67,0% (60,2–73,6) | −0,7 (−6,1…4,4) | 9,0 s | nie |
| B4 | 56,3% (48,6–63,9) | −11,4 (−20,1…−2,9) | 8,2 s | nie |
| B8 | 54,2% (46,9–61,6) | −13,5 (−21,8…−5,2) | 9,7 s | nie |

Indeks to średnia z K1–K5 z równymi wagami, a czas to średnia z tych samych 123 zadań (decyzje W28, podjęte przed policzeniem indeksu).

- **Front Pareto tworzą Q4 i Q4T.** Nie da się poprawić jakości bez wydłużenia czasu ani skrócić czasu bez utraty jakości.
- **Q8 jest zdominowane przez Q4:** ta sama jakość w granicach niepewności, czas o 40% dłuższy, VRAM większy o 1,7 GB.
- **Bielik traci w indeksie prawie wyłącznie przez K4.** Bez K4 różnica Q4–B4 spada z −11,4 do −1,8 p.p. Bielik jest też wolniejszy na zadanie niż Q4, choć generuje prawie tak samo szybko, bo pisze dłuższe odpowiedzi.

**Odpowiedź:** na laptopie z 6 GB VRAM najlepszy kompromis ogólny daje **Qwen 3.5 4B w Q4_K_M bez trybu myślenia**. Tryb myślenia warto włączać tylko tam, gdzie jakość jest ważniejsza niż czas, a zadanie wymaga liczenia na danych. Bielik jest lepszym wyborem tam, gdzie liczy się poprawność polszczyzny tekstu czytanego przez ludzi.

### Rekomendacje zastosowań

| Zastosowanie | Konfiguracja | Podstawa |
|---|---|---|
| Automatyzacje, integracje, wymagany format (JSON, listy, limity) | **Q4** | K4: 95% vs 40–45%, p (Holm) = 0,010; najszybszy |
| Analiza danych, logów, konfiguracji (liczenie, agregacja) | **Q4T**; przy dłuższych danych większy `num_ctx` (nie testowano) | K3: 90% vs ≤ 50%, p (Holm) = 0,039; ok. 46 s na zadanie |
| Teksty dla ludzi bez korekty (e-maile, opisy) | **B4** | 2,4 raza mniej błędów językowych; B8 bez zysku |
| Czat ogólny | **Q4** (dowolna jakościowo) | K6: brak różnic; Q4 najszybszy |
| Wiedza dziedzinowa CCTV i sieci | żadna samodzielnie | błędy w 68/75 odpowiedzi; tylko z weryfikacją lub RAG |
| Wybór kwantyzacji | **Q4_K_M** | Q8: zero zysku jakości, −22% szybkości, +1,7 GB VRAM |
| Konfiguracja Ollamy | `num_gpu` jawnie, kontrola `ollama ps` | domyślny przydział: −23 do −40% szybkości w Q8 |

## 8. Zagrożenia dla trafności

**Trafność wewnętrzna**

- **Czasy E2 nie były mierzone w równowadze termicznej z przeplataniem**, jak w E1. Różnice między Q4, Q8, B4 i B8 (6–10 s) wynikają jednak głównie z długości odpowiedzi, a różnica Q4–Q4T (8 razy) jest dużo większa niż efekt temperatury (~12%).
- **Bielik Q4_K_M został skwantyzowany lokalnie**, a Qwen Q4_K_M przez zespół Ollamy. Format jest ten sam, ale proces mógł się różnić (np. użycie macierzy ważności).
- **Sędzia LLM ma własne skrzywienia.** Pozycję kontrolowano zamianą kolejności, długość instrukcją i pomiarem. Walidacja objęła 32 werdykty K6 i 46 ocen K5 jednego eksperta, więc mówi o zgodności, ale nie dowodzi równoważności z człowiekiem.
- **Ekspert K5 to autor projektu**, który znał style modeli. Wynik główny pochodzi od ślepego sędziego, a ocena eksperta służy do walidacji.

**Trafność zewnętrzna**

- Jeden laptop, jedna wersja Ollamy (0.40.16) i GPU z limitem mocy. Wnioski o wydajności, zwłaszcza o ograniczeniu przez moc, mogą nie przenosić się na desktop.
- Tylko język polski. K1 to w praktyce egzaminy zawodowe (49 z 50 pytań), a nie wiedza szkolna.
- Kontekst 4096 tokenów i limit 3072 tokenów myślenia: wyniki Q4T dotyczą tej konfiguracji.

**Trafność konstruktu**

- **K1 ocenia wygenerowaną literę.** Leaderboard LLMzSzŁ ocenia log-prawdopodobieństwo odpowiedzi, a Polish MT-Bench ocenia pojedyncze odpowiedzi w skali 1–10. Zaplanowanego porównania z tymi leaderboardami nie wykonano, bo nie znaleziono wyników obu badanych wariantów uzyskanych tą samą metodą.
- **LanguageTool liczy tylko błędy wykrywalne regułami.** Nie mierzy naturalności tekstu ani kalk.
- **Równe wagi indeksu to decyzja, nie fakt.** Przy innych wagach ranking Bielika może się zmienić (np. sam K1). Dlatego raport pokazuje każdą kategorię osobno.

**Trafność statystyczna**

- Małe próby (15–48 zadań na kategorię) dają szerokie przedziały ufności. Brak istotnej różnicy nie dowodzi, że modele są równoważne.
- Korekta Holma ogranicza fałszywe odkrycia w obrębie kategorii, ale nie między kategoriami.

## 9. Lekcje metodyczne

| # | Lekcja | Skąd |
|---|---|---|
| 1 | **Wąski CI nie oznacza poprawnego wyniku.** Pomiary blokowe dały ±0,02 tok/s i zawyżoną trzykrotnie przewagę jednego modelu. Pomaga przeplatanie rund i ilorazy sparowane. | W20, W22 |
| 2 | **Laptop to dwa różne systemy: boost i stan ustalony.** Test krótszy niż 30 s mierzy boost. | W17, W18 |
| 3 | **Domyślne ustawienia mierzą narzędzie, nie model.** Estymator pamięci Ollamy, parametry z Modelfile i ciche ucinanie promptu zmieniały wyniki bez żadnego komunikatu. | W8, W13, W19 |
| 4 | **„localhost” na Windows dodawał ~2 s do każdego zapytania** (najpierw próba IPv6). | W12 |
| 5 | **Automatyczną ocenę trzeba sprawdzić na prawdziwych odpowiedziach.** Testy napisane przed przebiegiem nie przewidziały `\boxed{}` u Bielika. | W23 |
| 6 | **Limit tokenów musi pasować do zadania.** Za mały limit sprawiłby, że K5 mierzyłoby długość odpowiedzi zamiast wiedzy. | W25 |
| 7 | **Narzędzie oceny może mierzyć coś innego, niż się wydaje.** Jeden nawyk z cudzysłowami ponad dwukrotnie zawyżał liczbę błędów Qwena. | W27b |
| 8 | **Sędzia LLM jest użyteczny dopiero po walidacji.** Kosztował 3,27 $ i zastąpił ok. 4 h oceny ręcznej, ale wynik jest wiarygodny dzięki walidacji. | W24, W26 |
| 9 | **Korekta na wielokrotne porównania zmienia wnioski.** K5 przestało być istotne. | W28 |

## 10. Perspektywy rozwoju

- Q4T z większym budżetem myślenia (`num_ctx 8192`): czy myślenie pomaga, czy tylko brakuje mu miejsca.
- Inny sprzęt: desktop bez limitu mocy (hipoteza z roofline: zysk z Q4 bliższy 1,7 raza) oraz tryb tylko CPU.
- E3: zimny, ciepły i gorący start modelu.
- Większe próby: K6 na wszystkich 80 pytaniach MT-Bench PL, K1 losowany warstwowo, kilku ludzkich oceniających.
- Więcej modeli tej klasy (np. Gemma, PLLuM) i kwantyzacji (Q5_K_M, Q6_K).
- RAG z dokumentacją kamer jako odpowiedź na słabą wiedzę dziedzinową.

## Załącznik A. Decyzje i wnioski W1–W28

| W | Treść w jednym zdaniu | Dokument |
|---|---|---|
| W1–W2 | Q8 domyślnie nie mieści się na GPU, a Ollama zostawia ~1,4 GB VRAM wolne | `test-wstepny.md` |
| W3 | Zimny, ciepły i gorący start to trzy różne pomiary | `test-wstepny.md` |
| W4 | Cache promptu zawyża prefill, więc każdy prompt jest unikalny | `test-wstepny.md` |
| W5–W6 | VRAM mierzony przez `nvidia-smi`, a nie `ollama ps`; `num_ctx` ustawiany jawnie | `test-wstepny.md` |
| W7, W11 | Pierwsze obserwacje jakościowe; prompty muszą być jednoznaczne | `test-wstepny.md` |
| W8–W10 | `num_gpu 99` mieści wszystkie 4 konfiguracje w 100% na GPU | `test-wstepny.md` |
| W12 | „localhost” na Windows: +2 s na zapytanie; połączenie z 127.0.0.1 | `test-wstepny.md` |
| W13 | Ollama ucina za długi prompt bez błędu; rozmiar L zmniejszony | `test-wstepny.md` |
| W14–W15 | Bielik zużywa ~10% mniej tokenów na polski tekst; prefill rośnie z długością promptu | `test-wstepny.md` |
| W16–W18 | Limit mocy 40 W, boost ~30 s, E5 i przeplatanie rund | `test-wstepny.md` |
| W19 | Wszystkie parametry próbkowania jawne i identyczne | `test-wstepny.md` |
| W20–W22 | Pilotaż blokowy był stronniczy; skrypt E1 v2; dryf wspólny znoszony przez ilorazy | `wyniki-e1.md` |
| W23 | Poprawki oceny po przeglądzie odpowiedzi; 2 pytania K1 wykluczone | `wyniki-e2.md` |
| W24, W26 | Sędzia LLM w K6 i K5 z walidacją na podzbiorze | `e2-jakosc.md` |
| W25 | Limit 3072 tokenów w K5 | `e2-jakosc.md` |
| W27 | LanguageTool; W27b: cudzysłowy poza wynikiem | `e2-jakosc.md` |
| W28 | Indeks, oś czasu, front Pareto, korekta Holma | `plan-projektu.md` |

## Załącznik B. Pliki

| Co | Gdzie |
|---|---|
| Plan i decyzje | `docs/plan-projektu.md` |
| Środowisko, modele, test wstępny | `docs/srodowisko-testowe.md`, `docs/wybor-modeli-i-kwantyzacja.md`, `docs/test-wstepny.md` |
| Wyniki szczegółowe | `docs/wyniki-e1.md` (E1, E4), `docs/wyniki-e2.md` (E2), `docs/wyniki-analiza.md` |
| Metodyka E2, pytania K5 | `docs/e2-jakosc.md`, `docs/k5-pytania.md` |
| Skrypty pomiarowe | `benchmark/` |
| Zadania | `data/e2/` (K1 tylko identyfikatory pytań) |
| Wyniki surowe | `results/` |
| Analiza, wykresy, tabele | `analysis/analiza.py`, `analysis/wykresy/`, `analysis/tabele/` |

Źródło informacji o pochodzeniu Bielika v3 (skalowanie z Qwen2.5 3B): K. Ociepa i in., *Bielik v3 Small: Technical Report*, arXiv:2505.02550 (2025).
