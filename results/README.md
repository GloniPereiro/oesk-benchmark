# Wyniki surowe

Pliki ze wszystkich przebiegów, także pomocniczych. Wykresy i tabele z raportu powstają z nich poleceniem `python analysis/analiza.py` (pliki wejściowe: słownik `PLIKI` na początku skryptu).

Nazwa pliku: `<eksperyment>_<data>_<godzina>[_opis]_<rodzaj>`. Każdy przebieg ma plik `_meta.json` z wersjami oprogramowania, parametrami modeli i warunkami pomiaru.

## Przebiegi użyte w raporcie

| Eksperyment | Pliki | Opis wyników |
|---|---|---|
| E1 wydajność (przebieg 2, wynik końcowy) | `e1_20261124_085842_*` | [wyniki-e1.md](../docs/wyniki-e1.md), W22 |
| E4 przydział warstw GPU/CPU | `e4_20261129_122426_*` | [wyniki-e1.md](../docs/wyniki-e1.md), sekcja E4 |
| E5 boost i stan ustalony | `e5_20261123_192938_pierwszy_*` | [test-wstepny.md](../docs/test-wstepny.md), W18 |
| E2 jakość: K1–K4 i K6 | `e2_20261124_190051_*` | [wyniki-e2.md](../docs/wyniki-e2.md) |
| E2 jakość: K5 (limit 3072 tokenów, W25) | `e2_20261128_223952_*` | [wyniki-e2.md](../docs/wyniki-e2.md) |
| Błędy językowe (LanguageTool) | `e2_lt_20261129_103826_*` | [wyniki-e2.md](../docs/wyniki-e2.md), W27 |
| Walidacja ręczna sędziego LLM | `k5_oceny_Karol.json`, `k6_oceny_Karol.json` | [e2-jakosc.md](../docs/e2-jakosc.md), W24, W26 |

## Rodzaje plików

| Końcówka | Zawartość |
|---|---|
| `_meta.json` | wersje (Ollama, Python, system), sprzęt, parametry modeli, warunki i czas przebiegu |
| `_pomiary.csv` (E1, E4) | jeden wiersz na pomiar: prefill, generowanie, TTFT, VRAM, moc, energia, temperatura, taktowanie |
| `_surowe.jsonl` | to samo co pomiary, a do tego prompt, pełna odpowiedź modelu i statystyki serwera |
| `_szereg.csv`, `_zapytania.csv`, `_wykres.png` (E5) | szereg czasowy co 1 s (tok/s, moc, temperatura, taktowanie), lista zapytań, podgląd |
| `_odpowiedzi.jsonl` (E2) | odpowiedź każdej konfiguracji na każde zadanie, z treścią myślenia i oceną automatyczną |
| `_wyniki.csv`, `_podsumowanie.csv` (E2) | ocena pojedynczych zadań oraz trafność na konfigurację i kategorię z 95% CI |
| `_k5_*`, `_k6_*` (E2) | strona ślepej oceny (`.html`, otwiera się w przeglądarce), klucz konfiguracji, surowe odpowiedzi sędziego, oceny i werdykty |
| `e2_lt_*` | zgłoszenia LanguageTool, błędy na 100 słów, słowa spoza słownika, kontrola trafności zgłoszeń |

## Przebiegi pomocnicze

Nie wchodzą do wyników raportu. Zostały w repozytorium, bo dokumentacja powołuje się na nie jako na podstawę decyzji metodycznych.

| Pliki | Co to jest | Opis |
|---|---|---|
| `e1_20261123_185217_kalibracja_*` | kalibracja skryptu E1 (Q4 i B4, 1 powtórzenie) | [test-wstepny.md](../docs/test-wstepny.md), W12–W15 |
| `e1_20261123_185827_kalibracja_40W_*` | kalibracja powtórzona po wykryciu limitu mocy 40 W | [test-wstepny.md](../docs/test-wstepny.md), W16 |
| `e1_20261123_191333_przerwany_boost_*` | przebieg przerwany: spadek mocy GPU po ~30 s boostu | [test-wstepny.md](../docs/test-wstepny.md), W17 |
| `e1_20261123_194414_przerwany_petla_*` | przebieg przerwany: pętla powtórzeń Bielika | [test-wstepny.md](../docs/test-wstepny.md), W19 |
| `e1_20261123_201327_*` | przebieg 1 E1: pilotaż odrzucony | [wyniki-e1.md](../docs/wyniki-e1.md), W20 |
| `e2_lt_20261129_103239_przed_w27b_*` | LanguageTool przed poprawką cudzysłowów | [e2-jakosc.md](../docs/e2-jakosc.md), W27b |
