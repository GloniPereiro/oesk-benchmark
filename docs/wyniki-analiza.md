# Wyniki analizy (etap 10, 2026-12-02)

Projekt OESK: Qwen 3.5 4B vs Bielik v3 4.5B w Ollamie, laptop z RTX 3060 6 GB. Decyzje analizy: W28 w `plan-projektu.md`, sekcja 5.

```powershell
python analysis/analiza.py      # ok. 6 s; folder oesk, aktywne .venv
```

- **Wejście:** wyłącznie przebiegi końcowe (lista `PLIKI` na górze skryptu).
- **Wyjście:** 15 wykresów (`analysis/wykresy/*.png`, 200 dpi) i 11 tabel (`analysis/tabele/*.csv` z kropką dziesiętną, `*.md` z przecinkiem, do wklejenia w raport).
- **Statystyka:** te same funkcje co skrypty pomiarowe (t-Student, Wilson, bootstrap, dokładne testy Wilcoxona i znaków). Nie ma nowych zależności.
- **Kontrola odtwarzalności:** skrypt porównuje 28 liczb z `wyniki-e1.md` i `wyniki-e2.md` i wszystkie się zgadzają. Przy niezgodności kończy się kodem 1.

## 1. Kompromis jakość–czas

Wykresy 01–02, tabele t05 i t06. Indeks to średnia z K1–K5 z równymi wagami. Czas liczymy jako średni czas na każde ze 123 zadań E2. 95% CI pochodzi z bootstrapu warstwowego po zadaniach.

| Konf. | Indeks K1–K5 | Różnica vs Q4 [p.p.] | Czas na zadanie | Front Pareto |
|---|---|---|---|---|
| Q4 | 67,7% (61,1–73,9) | – | 6,4 s | tak |
| Q4T | **76,9%** (70,4–82,9) | +9,2 (2,1…16,5) | 53,3 s | tak |
| Q8 | 67,0% (60,2–73,6) | −0,7 (−6,1…4,4) | 9,0 s | nie |
| B4 | 56,3% (48,6–63,9) | −11,4 (−20,1…−2,9) | 8,2 s | nie |
| B8 | 54,2% (46,9–61,6) | −13,5 (−21,8…−5,2) | 9,7 s | nie |

- **Front Pareto tworzą tylko Q4 i Q4T.** Q4 jest jednocześnie szybsze i lepsze od Q8, B4 i B8 (na wartościach średnich; w jakości Q8 mieści się w granicach niepewności).
- **Tryb myślenia kosztuje ×8,3 czasu i daje +9,2 p.p. indeksu.** CI różnicy nie obejmuje zera. Zysk pochodzi z K3 (+40 p.p.) i K5 (+18 p.p.), a w K4 Q4T traci 25 p.p. przez ucięcia.
- **Q8 nic nie daje.** Różnica indeksu wynosi −0,7 p.p., a czas na zadanie jest o 40% dłuższy.
- **Bielik traci do Qwena prawie wyłącznie w K4.** Bez K4 różnica Q4–B4 spada z −11,4 do −1,8 p.p. (Q4 60,9%, B4 59,1%). Wykres 02 pokazuje to wprost. W K1 B4 jest najwyżej (70,8%), ale różnica jest nieistotna.
- **Ograniczenie:** czasy E2 nie były mierzone w równowadze termicznej z przeplataniem, jak w E1. Różnice między Q4, Q8, B4 i B8 (6–10 s) wynikają głównie z długości odpowiedzi, a nie z szybkości generowania. Różnica Q4–Q4T (×8) jest o rząd wielkości większa niż efekt temperatury.

## 2. Testy par po korekcie Holma

Tabela t07: 33 porównania. Rodziną jest kategoria (5 par, w K6 3 pary).

| Kategoria | Para | p | p (Holm) |
|---|---|---|---|
| K3 | Q4 vs Q4T | 0,008 | **0,039** |
| K4 | Q4 vs B4 | 0,002 | **0,010** |
| K4 | Q8 vs B8 | 0,002 | **0,010** |
| LanguageTool | Q4 vs B4 | < 0,0001 | **< 0,0001** |
| LanguageTool | Q8 vs B8 | < 0,0001 | **< 0,0001** |

**Zmiana względem `wyniki-e2.md`:** K5 Q4 vs Q4T ma p = 0,021, a po korekcie 0,107. To już tylko tendencja, a nie wynik istotny. Jest zgodna z K3 (jedyny istotny efekt myślenia) i z oceną człowieka (Q4T najwyżej). Skutek był znany przed decyzją W28. Pozostałe wnioski E2 się nie zmieniają.

## 3. Roofline: co naprawdę ogranicza szybkość generowania

Wykres 08, tabela t04. Limit to przepustowość pamięci podzielona przez bajty czytane z VRAM na jeden token.

| Element | Qwen 3.5 4B | Bielik v3 4.5B |
|---|---|---|
| Wagi czytane na token (Q4 / Q8) | 2,64 / 4,47 GB (osadzenia związane z wyjściem, czytane w całości) | 2,84 / 4,99 GB (bez `token_embd`, czytany 1 wiersz) |
| Enkoder obrazu | osobny plik 0,68 GB, nieużywany przy tekście (jest w VRAM) | brak |
| Cache KV (f16) na token kontekstu | 32 KiB: architektura hybrydowa, tylko 8 z 32 warstw ma pełną uwagę | 60 KiB: 60 warstw, 2 głowice KV |
| Stan rekurencyjny | ~0,1 GB odczytu i zapisu na token (24 warstwy Gated DeltaNet, szacunek) | brak |

Źródło: nagłówki GGUF (`analysis/rozmiary_gguf.py`). Przepustowość: zegar pamięci 5501 MHz z `nvidia-smi` (stały w E1 i E4). GDDR6 to 11 Gb/s na pin, czyli przy szynie 192 bitów **264 GB/s**.

| Pomiar | Odsetek limitu | Osiągnięta przepustowość |
|---|---|---|
| E1, 40 W, ~80°C: Q4 / B4 | 31–32% | 82–85 GB/s |
| E1, 40 W, ~80°C: Q8 / B8 | 40–43% | 107–112 GB/s |
| E5, boost ~60 W: Q4 | **67%** | 176 GB/s |

- **W pracy ciągłej szybkość generowania ogranicza budżet mocy GPU, a nie pamięć.** Przy 40 W zegar rdzenia spada do 440–540 MHz (W22), a generowanie wykorzystuje tylko 31–43% przepustowości. Sam boost do ~60 W podwaja szybkość Q4 (×1,95) przy tej samej liczbie bajtów na token.
- **Dlatego Q4 jest tylko ×1,28 szybsze od Q8, choć czyta 1,7 raza mniej bajtów.** Q8 osiąga wyższą przepustowość (107–112 vs 82–85 GB/s), bo dekwantyzacja Q8_0 wymaga mniej obliczeń na bajt niż Q4_K_M. Gdy brakuje mocy obliczeniowej, ta różnica zjada część zysku z mniejszego rozmiaru.
- **Architektura wyjaśnia, czemu Bielik zwalnia z długością kontekstu szybciej niż Qwen.** Na token kontekstu przypada u niego 60 KiB cache KV, a u Qwena 32 KiB. Model czysto pamięciowy przewiduje spadek S → L o 5,6% dla B4 i 3,5% dla Q4. Zmierzono 3,5% i 1,9%, czyli ok. 55–65% przewidywanego. To zgadza się z częściowym ograniczeniem przez pamięć.
- **Przepustowość potwierdzona (2026-12-02):** `nvidia-smi -q -d CLOCK` pokazuje w „Max Clocks” zegar pamięci 6001 MHz, czyli 12 Gb/s na pin i 288 GB/s. To zgadza się z danymi katalogowymi wariantu 65 W (pełny RTX 3060 Laptop: 336 GB/s). Podczas obliczeń CUDA sterownik trzymał pamięć na 5501 MHz (264 GB/s), w stanie wydajności niższym niż maksymalny, typowym dla obliczeń na kartach GeForce. Limit w roofline to więc przepustowość faktycznie dostępna w trakcie pomiarów. Względem maksymalnych 288 GB/s odsetki byłyby o 8% niższe, więc wniosek tylko by się wzmocnił.
- **Hipoteza do sekcji 8:** na GPU bez limitu mocy (desktop) zysk z Q4 powinien zbliżyć się do ×1,7.

## 4. Koszt trybu myślenia

Tabela t10, wykres 15. Limit wynosi 3072 tokeny na myślenie i odpowiedź.

| Kategoria | Tokeny myślenia (śr.) | Czas Q4T / Q4 | Ucięte Q4T |
|---|---|---|---|
| K1 | 1538 | 50,2 / 0,2 s (×299) | 25% |
| K2 | 852 | 38,2 / 6,8 s (×5,6) | 0% |
| K3 | 1322 | 45,8 / 1,0 s (×48) | 10% |
| K4 | 1687 | 59,4 / 2,0 s (×29) | 30% |
| K5 | 1477 | 85,3 / 39,2 s (×2,2) | 40% |
| K6 (rozmowa, 2 tury) | 3752 | 154 / 37 s (×4,2) | 75% rozmów z uciętą turą |

Krotność czasu zależy głównie od tego, jak krótko odpowiada Q4. W K1 jest to jedna litera, a w K5 długi tekst. Ucięcia rosną z długością oczekiwanej odpowiedzi. Przy `num_ctx 4096` myślenie najczęściej nie mieści się w zadaniach otwartych.

## 5. Pliki

| Wykres | Treść |
|---|---|
| 01 | kompromis jakość–czas, front Pareto |
| 02 | jakość i czas w każdej kategorii (5 paneli) |
| 03–05 | E1: generowanie; prefill i TTFT; VRAM i J/tok |
| 06 | E1: ilorazy sparowane i efekty 2² |
| 07 | E1: dryf termiczny (W22) |
| 08 | roofline |
| 09 | E4: domyślny przydział warstw |
| 10 | E5: boost vs stan ustalony |
| 11 | mapa jakości konfiguracja × kategoria |
| 12 | K5: rozkład ocen 0–3, sędzia i człowiek |
| 13 | K6: wygrane w parach z CI |
| 14 | LanguageTool: błędy na 100 słów |
| 15 | czas odpowiedzi w kategoriach |

Tabele: t01 E1, t02 ilorazy i efekty 2², t03 E4 ilorazy, t04 roofline, t05 jakość, t06 kompromis, t07 wszystkie testy par z Holmem, t08 K6, t09 LanguageTool, t10 koszt myślenia, t11 E4 średnie.

Wygląd wykresów:
- kolor oznacza rodzinę modelu (Qwen niebieski, Bielik pomarańczowy, Q4T morski);
- Q8 jest zaznaczone jaśniejszym wypełnieniem z teksturą 45° albo pustym znacznikiem;
- kształt znacznika też oznacza rodzinę, więc identyfikacja nie zależy tylko od koloru;
- paleta jest sprawdzona walidatorem CVD (wszystkie pary: ΔE ≥ 12,6).

## 6. Ograniczenia analizy

- **Równe wagi indeksu to decyzja, nie fakt.** Przy samym K1 najwyżej byłby B4. Dlatego wykres 02 pokazuje wszystkie kategorie.
- **K6 i LanguageTool nie wchodzą do indeksu.** K6 nie różnicuje konfiguracji (p = 1,0). Według LanguageTool Bielik pisze poprawniej, więc dla tekstów dla ludzi bez korekty ranking jest odwrotny (tabela t09).
- **Roofline:** cache KV liczony jako f16 (domyślne `OLLAMA_KV_CACHE_TYPE`). Stan rekurencyjny Qwena to szacunek z metadanych. Oba składniki to 2–8% bajtów, więc nie zmieniają wniosku.
