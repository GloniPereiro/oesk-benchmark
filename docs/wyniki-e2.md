# Wyniki E2: K1–K4 (2026-11-24) i K6 (2026-11-28), dom

Pliki: `results/e2_20261124_190051_*` (jeden przebieg, dwie sesje). Sesja 1 (19:00–20:20): K1 + K4, 350 odpowiedzi, commit `971eba3`, 79 min (Q4T 62 min). Sesja 2 (`--wznow`, 21:23–22:10): K2 + K3, 200 odpowiedzi. Razem 550 odpowiedzi, 0 błędów, wszystkie konfiguracje w 100% na GPU, żaden prompt nie przekroczył kontekstu (maks. 934 tokeny w K3).

Ocena po poprawkach z W23 (`--ocen`, 2026-11-24 wieczorem). K1: n = 48 (2 pytania wykluczone, W23).

## Wyniki

| Konf. | K1 trafność | 95% CI | K4 strict | 95% CI | K4 loose | K4 reguły | Ucięte K1 / K4 | Śr. tokeny K1 / K4 | Czas K1+K4 |
|---|---|---|---|---|---|---|---|---|---|
| Q4 | 56,2% | 42–69 | **95%** | 76–99 | 95% | 97,1% | 0 / 0 | 2 / 98 | 0,8 min |
| Q4T | 64,6% | 50–77 | 70% | 48–86 | 70% | 68,6% | 12 / 6 | 1723 / 2033 | 62,2 min |
| Q8 | 58,3% | 44–71 | 90% | 70–97 | 90% | 94,3% | 0 / 0 | 2 / 101 | 1,4 min |
| B4 | **70,8%** | 57–82 | 45% | 26–66 | 65% | 62,9% | 0 / 0 | 225 / 133 | 7,0 min |
| B8 | 60,4% | 46–73 | 40% | 22–61 | 70% | 60,0% | 0 / 0 | 184 / 115 | 7,4 min |

K4 strict = wszystkie reguły zadania spełnione; loose = po usunięciu formatowania Markdown; reguły = odsetek spełnionych pojedynczych reguł (35).

## Porównania sparowane (test McNemara, dokładny)

Liczby: zadania rozwiązane tylko przez pierwszą / tylko przez drugą konfigurację.

| Porównanie | K1 (n = 48) | p | K4 (n = 20) | p |
|---|---|---|---|---|
| Q4 vs B4 | 6 / 13 | 0,17 | **10 / 0** | **0,002** |
| Q8 vs B8 | 9 / 10 | 1,0 | **10 / 0** | **0,002** |
| Q4 vs Q8 | 1 / 2 | 1,0 | 1 / 0 | 1,0 |
| B4 vs B8 | 7 / 2 | 0,18 | 2 / 1 | 1,0 |
| Q4 vs Q4T | 6 / 10 | 0,45 | 5 / 0 | 0,06 |

## Wnioski

- **K4: Qwen wyraźnie lepiej wykonuje polecenia** (90–95% vs 40–45%, p = 0,002 w obu kwantyzacjach). Około 1/3 porażek Bielika to nawyk formatowania: pogrubione nagłówki, bloki ```json wokół JSON-a, „**Temat:**” przed e-mailem (loose 65–70%). Reszta to ignorowanie ograniczeń: limit słów na punkt, podział na akapity, wymagany początek i koniec tekstu.
- **K1: różnice nieistotne.** B4 ma najwyższy wynik (70,8%), ale przy n = 48 przedziały ufności mają ±13 p.p. i żadne porównanie nie jest istotne (p ≥ 0,17). K1 w tej wielkości nie rozróżnia modeli; ten wniosek trafia do raportu jako ograniczenie.
- **Zmienna zakłócająca w K1: Bielik „myśli na głos”.** Mimo polecenia „odpowiedz wyłącznie jedną literą” Bielik nigdy nie odpowiedział samą literą (format 0%), tylko rozwiązywał zadanie (184–225 tokenów), a odpowiedź podawał na końcu. Qwen bez myślenia odpowiadał samą literą (2 tokeny). Porównanie Q4 vs B4 w K1 to więc częściowo „odpowiedź od razu” vs „rozumowanie krok po kroku”. Ten sam efekt pokazuje Q4T (niżej).
- **Tryb myślenia: duży zysk, gdy się mieści, i duży koszt.** Q4T na 36 nieuciętych pytaniach K1: 31/36 (86%), a Q4 na tych samych: 23/36 (64%). W K4 Q4T rozwiązał wszystkie 14 nieuciętych zadań. Ale 25% odpowiedzi K1 i 30% K4 zostało uciętych limitem 3072 tokenów (pusta odpowiedź = błąd), a cały przebieg trwał 62 min vs 0,8 min dla Q4 (~75×). Ucięcia dotyczą trudnych pytań: Q4 rozwiązał tylko 4/12 z nich.
- **Kwantyzacja Q4 → Q8 nie poprawia jakości** (Qwen: 1/2 i 1/0 zadań różnicy; Bielik: B8 nawet nieco słabszy w K1, 2/7, p = 0,18). Przy 28% niższej szybkości generowania (E1) Q8 nie ma uzasadnienia w tych zadaniach.
- Zadanie K4-09 („co najmniej 60 słów bez przecinka”) nie wyszło nikomu: wszystkie modele napisały 44–50 słów. Unikanie przecinków najwyraźniej skraca odpowiedzi.

## K2 i K3

| Konf. | K2 rozumowanie | 95% CI | K3 dane (wszystkie pola) | 95% CI | K3 pola | Ucięte K2 / K3 | Śr. czas K2 / K3 |
|---|---|---|---|---|---|---|---|
| Q4 | 95% | 76–99 | 50% | 30–70 | 59% | 0 / 0 | 6,8 / 1,0 s |
| Q4T | **100%** | 84–100 | **90%** | 70–97 | 90% | 0 / 2 | 38,2 / 45,8 s |
| Q8 | 95% | 76–99 | 45% | 26–66 | 57% | 0 / 0 | 9,9 / 1,3 s |
| B4 | 90% | 70–97 | 40% | 22–61 | 46% | 0 / 0 | 8,4 / 4,8 s |
| B8 | 95% | 76–99 | 40% | 22–61 | 46% | 0 / 0 | 11,3 / 5,7 s |

McNemar K3: Q4 vs Q4T 0 / 8 (p = 0,008); Q4 vs B4 4 / 2 (p = 0,69). Wszystkie poprawne odpowiedzi Q4 w K3 są też poprawne u Q4T.

- **K2: wszystkie konfiguracje 90–100%, bez różnic.** Zadania tekstowe na poziomie szkolnym okazały się za łatwe, żeby rozróżnić modele (efekt sufitu). Błędy pojedyncze i prawdziwe: pomylone jednostki w K2-05 (GB nagrań: B4 8300, B8 12960, Q8 0,0083 zamiast 129,6), netto z VAT podane z groszami zamiast 500 (B4), 32/3 zamiast 6 w K2-09 (Q4). W K2 rozumowanie na głos było dozwolone dla wszystkich i wszystkie konfiguracje z niego korzystały (~270–300 tokenów), więc to uczciwe porównanie — i różnic nie ma.
- **K3: myślenie Qwena to jedyny czynnik, który robi różnicę** (90% vs 40–50%, p = 0,008). Bez myślenia modele mylą się przy liczeniu i agregacji: średnia z 12 wartości (K3-08), łączny czas przerw (K3-11), wybór „najwięcej” (K3-10 — nie rozwiązał nikt), „pierwsze zdarzenie po” (K3-13), budżet PoE (K3-20). Typowe błędy Bielika: pominięty element listy (K3-04), suma z niewłaściwych wierszy (K3-02: 53,8 W zamiast 22,4 W).
- Różnica Qwen vs Bielik bez myślenia w K3 jest nieistotna (50% vs 40%). Kwantyzacja znów bez wpływu.
- **Format:** Bielik nigdy nie zwrócił samego JSON-a (K3) ani samej linii „Odpowiedź: X” (K2): JSON zawsze w bloku ```json z komentarzem, wynik w `\boxed{}` z LaTeX-em. Wartości odczytane poprawnie dzięki łagodnej ekstrakcji (W23).
- Oczekiwane odpowiedzi K3, które nie wyszły nikomu lub prawie nikomu (K3-08, K3-10, K3-13), sprawdzone ręcznie na danych z promptu: generator liczy poprawnie.

## Wnioski po K1–K4 (wstępne)

| Zastosowanie | Najlepsza konfiguracja | Podstawa |
|---|---|---|
| Wykonywanie poleceń, format wyjścia (integracje, automatyzacje) | **Q4** | K4 95%, p = 0,002 vs Bielik; 0,8 min na cały zestaw |
| Analiza danych, liczenie, logi | **Q4T** | K3 90% vs ≤50%, p = 0,008; koszt ~45 s na zadanie i ryzyko ucięcia |
| Wiedza zawodowa (egzaminy CKE) | bez rozstrzygnięcia | K1: B4 najwyżej (71%), ale p ≥ 0,17 |
| Proste rozumowanie | dowolna | K2: 90–100% wszędzie |
| Q8 zamiast Q4 | nieuzasadnione | brak zysku jakości w K1–K4, −28% szybkości (E1) |
| Rozmowa, pisanie, odgrywanie ról (czat) | bez rozstrzygnięcia | K6: żadna para nie różni się istotnie (p ≥ 0,23), sędzia LLM zwalidowany na podzbiorze |

## K6. Rozmowa (MT-Bench PL), sędzia LLM (2026-11-28)

Metodyka: `e2-jakosc.md`, K6 i W24. Pliki: `results/e2_20261124_190051_k6_*` — strona porównań i klucz, surowe odpowiedzi sędziego (`sedzia_gemini-4-hydrogen_surowe.jsonl`), oceny sędziego i człowieka (`oceny_gemini-4-hydrogen.json`, `k6_oceny_Karol.json`), `wyniki.csv`, `werdykty.csv`.

- Sędzia: `gemini-4-hydrogen`, myślenie `high`, instrukcja `k6-v1` (`1cb4eca8a832`). 96 wywołań (48 porównań × kolejność AB i BA), 0 błędów, 20:06–20:48. 17 wywołań w darmowym planie (dzienny limit projektu ok. 17–20 zapytań), 79 w płatnym: 0,25 mln tokenów wejścia, 0,17 mln wyjścia z myśleniem, **1,66 $**.
- Człowiek: 16 porównań (32 werdykty: podzbiór warstwowy z W24 + P01, P02, P04, P05), **69 min**, czyli ok. 4,3 min na porównanie. Ręczna ocena wszystkich 48 porównań zajęłaby ok. 3,5 h, nie szacowane 1,5 h.

### Wyniki (sędzia, n = 16 rozmów na parę)

| Para | Zakres | X wygr. | Remis | Y wygr. | Odsetek X | 95% CI* | p |
|---|---|---|---|---|---|---|---|
| Q4 vs B4 | tura 1 | 3 | 5 | 8 | 34,4% | 9,7–56,6 | 0,23 |
| Q4 vs B4 | tura 2 | 6 | 8 | 2 | 62,5% | 40,9–92,9 | 0,29 |
| Q4 vs B4 | **rozmowa** | 5 | 5 | 6 | **46,9%** | 21,3–72,0 | **1,0** |
| Q8 vs B8 | tura 1 | 5 | 3 | 8 | 40,6% | 17,7–64,5 | 0,58 |
| Q8 vs B8 | tura 2 | 6 | 6 | 4 | 56,2% | 31,3–83,2 | 0,75 |
| Q8 vs B8 | **rozmowa** | 5 | 5 | 6 | **46,9%** | 21,3–72,0 | **1,0** |
| Q4 vs Q4T | tura 1 | 7 | 1 | 8 | 46,9% | 24,8–69,9 | 1,0 |
| Q4 vs Q4T | tura 2 | 9 | 0 | 7 | 56,2% | 33,2–76,9 | 0,80 |
| Q4 vs Q4T | **rozmowa** | 6 | 5 | 5 | **53,1%** | 28,0–78,7 | **1,0** |

Odsetek X: wygrane X + 0,5 × remisy. 95% CI*: Wilson dla odsetka wygranych X wśród porównań rozstrzygniętych. p: dokładny test znaków (bez remisów). Wynik główny: rozmowa. Rozbicie na podkategorie (n = 4) w `k6_wyniki.csv`, tylko opisowo.

### Walidacja sędziego

| Miara | Wynik | Odniesienie: MT-Bench, tab. 5a (tura 1) |
|---|---|---|
| Zgodność człowiek–sędzia, z remisami | **21/32 (66%)**, 95% CI 48–80%; **kappa Cohena 0,46** | GPT-4–człowiek 66%, człowiek–człowiek 63% |
| Zgodność, gdy obaj rozstrzygnęli (bez remisów) | **19/23 (83%)** | GPT-4–człowiek 85%, człowiek–człowiek 81% |
| Werdykty przeciwne (jeden X, drugi Y) | 4/32 | — |
| Zgodność w parach | Q4 vs Q4T 9/10, Q8 vs B8 7/12, Q4 vs B4 5/10 | — |
| Stabilność sędziego (ten sam werdykt w AB i BA) | 79/96 tur (82%); 17 niezgodnych → remis | — |
| Pozycja (surowe werdykty) | pierwsza 89, druga 77, remis 26 (p = 0,39) | — |
| Długość (rozstrzygnięte, bez pustych) | sędzia wybrał dłuższą w 35/63 (56%, p = 0,45); człowiek w 12/26 | — |
| Puste (ucięte) odpowiedzi Q4T | 10/10 przegrywają, w obu kolejnościach | — |

- **Sędzia zgadza się z człowiekiem na poziomie raportowanym w MT-Bench** (66% z remisami, 83% bez remisów). Kappa 0,46 to zgodność umiarkowana (skala Landisa i Kocha: 0,41–0,60). Porównanie z MT-Bench jest orientacyjne: tam angielski, modele o większych różnicach jakości i ok. 1300 głosów, tu 32.
- Zgodność jest najniższa w parach Qwen vs Bielik (12/22), gdzie odpowiedzi różnią się drobiazgami. Rozbieżności to tam głównie remis vs wygrana, a przeciwnych werdyktów jest mało (4/32).
- Skrzywienie pozycją i długością: słabe i nieistotne. Puste odpowiedzi sędzia ocenia zgodnie z regułą.
- **Ucięcia odpowiedzi bez myślenia (W25)** nie zmieniają wniosku. Ucięte tury: Q4 6/32, Q8 7/32, B4 2/32, B8 1/32. Po wykluczeniu rozmów z uciętą turą Qwena lub Bielika (6 z 16 w każdej parze): Q4 vs B4 4/4/2 (p = 0,69), Q8 vs B8 4/3/3 (p = 1,0). Ucięcia lekko szkodzą Qwenowi, ale żadna para nie staje się istotna.
- **Wniosek „brak różnicy” nie zależy od oceniającego.** Na swoim podzbiorze człowiek też nie znalazł istotnych różnic (rozmowa: Q4 vs B4 1/1/3, Q8 vs B8 2/2/2, p ≥ 0,63; Q4 vs Q4T 4/0/1, p = 0,38).

### Wnioski K6

- **W rozmowie po polsku konfiguracje są nierozróżnialne przy n = 16.** Żadna para nie różni się istotnie (rozmowa: p = 1,0 we wszystkich trzech parach). Odsetek wygranych Qwena z Bielikiem to 46,9% w obu kwantyzacjach. Przewaga Qwena w wykonywaniu poleceń z K4 (p = 0,002) nie przenosi się na ocenę całościową rozmowy.
- **Wzór opisowy, nieistotny:** Bielik częściej wygrywa pierwszą odpowiedź, a Qwen odpowiedź na polecenie dodatkowe, w obu kwantyzacjach. Tura 1: Bielik 16, Qwen 8 (p = 0,15); tura 2: Qwen 12, Bielik 6 (p = 0,24); Q4/B4 i Q8/B8 łącznie. Pary kwantyzacji nie są niezależne (te same pytania), więc to hipoteza do sprawdzenia na większym n, a nie wynik.
- **Tryb myślenia: ten sam mechanizm co w K1–K4.** 7 z 16 rozmów Q4T ma co najmniej jedną pustą turę: myślenie zużyło limit 3072 tokenów. W tych rozmowach Q4T nie wygrał ani razu (4 przegrane, 3 remisy). W 9 pełnych rozmowach Q4T wygrał 5, przegrał 2, zremisował 2 (tury: 12 do 6). Myślenie poprawia jakość, gdy się mieści, ale ucięcia zerują zysk.
- **Koszt oceny:** sędzia LLM 1,66 $ i 26 min czasu wywołań, bez udziału człowieka, a walidacja zajęła 69 min pracy człowieka. Ocena ręczna całości to ok. 3,5 h jednego oceniającego bez miary zgodności.

## W23. Poprawki oceny po przeglądzie odpowiedzi

Przegląd odpowiedzi przed wyciąganiem wniosków ujawnił trzy błędy oceny i dwa wadliwe pytania. Wszystkie poprawki są konieczne (bez nich wynik byłby błędny, sekcja 7 planu) i nie zależą od tego, który model odpowiadał.

| Problem | Skutek przed poprawką | Poprawka |
|---|---|---|
| Bielik podaje odpowiedź w LaTeX: `\boxed{B}` | nieodczytane = błędne: B4 5, B8 7 odpowiedzi (po poprawce: B4 1 niejednoznaczna, K1-42 „C lub B”; B8 0) | `\boxed{X}` odczytywane przed „Odpowiedź: X” (oznacza wersję końcową, gdy model zmienia zdanie); kilka różnych `\boxed` = niejednoznaczna |
| „Odpowiedź: C lub B” | odczytane jako C | „X lub/albo Y” po wskazaniu = niejednoznaczna |
| Pusta odpowiedź (myślenie zużyło limit) | spełniała reguły typu „maks. N słów”, zawyżając metrykę „reguły” Q4T | pusta odpowiedź nie spełnia żadnej reguły |
| K1-19 (azymut z punktu B do A) i K1-26 („przedstawiony symbol graficzny”) | pytania wymagają mapy lub rysunku, którego nie ma; filtr ich nie wychwycił | wykluczone z oceny (`WYKLUCZONE_PO_PRZEGLADZIE` w `e2_przygotuj_k1.py`), zestaw bez ponownego losowania, n = 48 |

Wpływ na K1 (przed → po): Q4 54,0 → 56,2%, Q4T 62,0 → 64,6%, Q8 56,0 → 58,3%, B4 64,0 → 70,8%, B8 52,0 → 60,4%. K4 bez zmian poza Q4T: „reguły” 85,7 → 68,6%, strict 75 → 70% (pusta, ucięta odpowiedź na K4-02 spełniała wcześniej obie reguły: limit słów i zakazane słowo). Testy w `test_ocena.py` rozszerzone o te przypadki (16 przypadków K1).

Wniosek metodyczny do raportu: **automatyczna ocena wymaga przeglądu prawdziwych odpowiedzi**. Testy na przykładach napisanych przed przebiegiem nie przewidziały nawyków konkretnego modelu (`\boxed`).
