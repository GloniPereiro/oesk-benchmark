# Wyniki E2: K1–K4 (2026-11-24), K6 (2026-11-28), K5 i LanguageTool (2026-11-29), dom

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
| Wiedza dziedzinowa CCTV i sieci | **Q4T**, ale tylko z weryfikacją | K5: 1,80 vs 1,27 (Q4), p = 0,021; wszystkie konfiguracje słabe (≤ 1,8/3), błędy merytoryczne w 68/75 odpowiedzi |
| Poprawność polszczyzny (teksty dla ludzi bez korekty) | **B4 lub B8** | LanguageTool: 0,28–0,36 vs 0,77–0,86 błędu na 100 słów, p < 0,0001; różnica głównie w pisowni |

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

## K5. Pytania dziedzinowe CCTV i sieci, sędzia LLM z rubryką (2026-11-29)

Metodyka: `e2-jakosc.md`, K5, W25 i W26; pytania, wzorce i rubryki: `k5-pytania.md`. Pliki: `results/e2_20261128_223952_*` — odpowiedzi (limit 3072, W25), strona oceny i klucz (`k5_ocena.html`, `k5_klucz.json`), surowe odpowiedzi sędziego (`k5_sedzia_gemini-4-hydrogen_surowe.jsonl`), oceny sędziego i człowieka (`k5_oceny_gemini-4-hydrogen.json`, `k5_oceny_Karol.json`), `k5_wyniki.csv`, `k5_oceny.csv`.

- Sędzia: `gemini-4-hydrogen`, myślenie `high`, instrukcja `k5-v1` (`3d58cf086904`). 75/75 wywołań bez błędów, 08:38–08:56, płatny plan: 0,16 mln tokenów wejścia, 0,18 mln wyjścia z myśleniem, **1,61 $**.
- Człowiek: 46 odpowiedzi (O01–O66 z pominięciami; 8 pytań w komplecie, 14 z 15 pytań co najmniej częściowo), **26 min** (34 s na odpowiedź). Więcej niż zaplanowane 25 (W26) — wszystkie oceny wchodzą do walidacji.

### Wyniki (sędzia, n = 15 pytań na konfigurację)

| Konf. | Średnia 0–3 | 95% CI (bootstrap) | Oceny 0/1/2/3 | Oceny ≥ 2 | Z błędem merytorycznym | Ucięte |
|---|---|---|---|---|---|---|
| Q4 | 1,27 | 0,93–1,60 | 2 / 7 / 6 / 0 | 40% | 15/15 | 0 |
| Q4T | **1,80** | 1,33–2,20 | 1 / 4 / 7 / 3 | **67%** | **10/15** | 6 (1 pusta) |
| Q8 | 1,40 | 1,00–1,73 | 2 / 5 / 8 / 0 | 53% | 15/15 | 0 |
| B4 | 1,07 | 0,67–1,53 | 4 / 7 / 3 / 1 | 27% | 13/15 | 0 |
| B8 | 1,07 | 0,73–1,40 | 3 / 8 / 4 / 0 | 27% | 15/15 | 0 |

| Para (te same pytania) | X lepsza / remis / Y lepsza | Śr. różnica | p (Wilcoxon, dokładny) |
|---|---|---|---|
| Q4 vs B4 | 5 / 7 / 3 | +0,20 | 0,56 |
| Q8 vs B8 | 7 / 7 / 1 | +0,33 | 0,23 |
| **Q4 vs Q4T** | **1 / 5 / 9** | **−0,53** | **0,021** |
| Q4 vs Q8 | 1 / 11 / 3 | −0,13 | 0,63 |
| B4 vs B8 | 4 / 8 / 3 | 0,00 | 1,0 |

Najtrudniejsze pytania (średnia sędziego wszystkich konfiguracji): K5-15 prawo 0,4, K5-02 rozbudowa systemu 0,6, K5-04 strumienie 0,6, K5-10 VPN i firewall 0,6. Najłatwiejsze: K5-12 NTP 2,4, K5-06 czas nagrań 2,2, K5-01 uplink 2,0.

### Walidacja sędziego (46 wspólnych odpowiedzi)

| Miara | Wynik |
|---|---|
| Zgodność dokładna | 20/46 (43%) |
| Zgodność ±1 poziom | 40/46 (87%) |
| Kappa Cohena ważona kwadratowo | **0,41** (umiarkowana; K6: 0,46) |
| Średnia: człowiek / sędzia | 1,78 / 1,33 — człowiek łagodniejszy średnio o 0,46 poziomu |
| Rozbieżności o ≥ 2 poziomy | 6/46; w 5 z nich wyżej ocenił człowiek, a sędzia wskazał konkretne błędy merytoryczne |
| Odpowiedzi oznaczone jako z błędem merytorycznym | sędzia 68/75 (zwykle 2–4 błędy na odpowiedź), człowiek 19/46 |
| Związek długości z oceną (Spearman, w obrębie pytania) | sędzia 0,28, człowiek 0,40 — sędzia nie nagradza długości bardziej niż człowiek |
| Kolejność konfiguracji wg średniej | sędzia: Q4T > Q8 > Q4 > B4 = B8; człowiek (n = 8–10 na konfigurację): Q4T > Q8 > B8 > B4 > Q4 |

- **Różnica między oceniającymi to głównie wykrywanie błędów merytorycznych.** Przykłady z dużych rozbieżności: odpowiedź na K5-15 twierdzi, że Kodeks pracy nie określa terminu, i powołuje się na nieistniejące rozporządzenie (człowiek 3, sędzia 0); odpowiedzi na K5-08 zawierają m.in. „bioluminescencję” jako źródło światła w nocy i odbijanie IR „lustrzanie” pod kątem (człowiek 3, sędzia 1). Rubryka odejmuje poziom za błąd, więc sędzia czytający każde zdanie jest konsekwentnie surowszy. W jednym przypadku (K5-09) surowszy był człowiek.
- Oba wyniki wskazują ten sam kierunek: najwyżej Q4T, potem Q8. U człowieka nie ma istotnych różnic (n = 8 pytań na parę, wszystkie p ≥ 0,06).
- Walidacja ma ograniczoną moc: 46 ocen jednego eksperta. Wynik główny (sędzia) raportujemy razem z tą zgodnością.

### Wnioski K5

- **Wiedza dziedzinowa CCTV i sieci jest słaba we wszystkich konfiguracjach:** średnio 1,1–1,8 na 3, a sędzia znalazł błędy merytoryczne w 68 z 75 odpowiedzi (m.in. zmyślone przepisy, odwrócone zależności H.265/H.264, porady sprzeczne z fizyką). Lokalny model 4B nie nadaje się na samodzielnego „eksperta CCTV” — tylko jako pomoc z weryfikacją albo z dokumentacją w kontekście (RAG, sekcja 8 planu).
- **Tryb myślenia to jedyna istotna różnica** (Q4T lepszy w 9 pytaniach, gorszy w 1, p = 0,021), mimo 6 uciętych odpowiedzi. Q4T ma też najmniej odpowiedzi z błędami (10/15). Ten sam wzór co w K3.
- **Qwen vs Bielik: brak istotnej różnicy** (p = 0,56 i 0,23); opisowo Qwen nieco wyżej (1,27–1,40 vs 1,07). Przewaga „gospodarza” Bielika w języku polskim nie przekłada się na wiedzę dziedzinową.
- **Kwantyzacja bez wpływu** (Q4 vs Q8 p = 0,63, B4 vs B8 p = 1,0), jak w K1–K4 i K6.

## Błędy językowe: LanguageTool (2026-11-29)

Metodyka: `e2-jakosc.md`, W27. Pliki: `results/e2_lt_20261129_103826_*` (wynik główny) i `results/e2_lt_20261129_103239_przed_w27b_*` (przed poprawką cudzysłowów, W27b). 212 odpowiedzi: K4 13 zadań, K5 15, K6 16; Q4T bez 8 pustych odpowiedzi.

### Wyniki (błędy na 100 słów, K4 + K5 + K6)

| Konf. | Słowa | Błędy / 100 słów | 95% CI | Pisownia | Gramatyka | Leksyka | Interpunkcja | Odp. z błędem | Przed W27b |
|---|---|---|---|---|---|---|---|---|---|
| Q4 | 18 236 | 0,86 | 0,72–1,01 | 0,54 | 0,14 | 0,02 | 0,15 | 80% | 1,93 |
| Q4T | 14 293 | 0,77 | 0,61–0,91 | 0,48 | 0,17 | 0,02 | 0,10 | 69% | 1,62 |
| Q8 | 18 126 | 0,78 | 0,63–0,97 | 0,45 | 0,15 | 0,02 | 0,17 | 75% | 1,96 |
| B4 | 12 171 | **0,36** | 0,23–0,49 | 0,07 | 0,17 | 0,01 | 0,12 | 46% | 0,41 |
| B8 | 12 277 | **0,28** | 0,16–0,42 | 0,05 | 0,07 | 0,01 | 0,15 | 36% | 0,31 |

| Kategoria | Q4 | Q4T | Q8 | B4 | B8 |
|---|---|---|---|---|---|
| K4 (krótkie odpowiedzi, n = 13) | 0,52 | 0,54 | 0,63 | 0,28 | 0,32 |
| K5 (n = 15) | 0,82 | 0,61 | 0,65 | 0,22 | 0,15 |
| K6 (n = 16) | 0,92 | 0,97 | 0,93 | 0,49 | 0,36 |

### Porównania sparowane (te same zadania, dokładny test Wilcoxona)

| Para | n | X mniej błędów / remis / Y mniej | Śr. różnica X − Y [na 100 słów] | p |
|---|---|---|---|---|
| **Q4 vs B4** | 44 | 2 / 8 / 34 | +0,57 | **< 0,0001** |
| **Q8 vs B8** | 44 | 3 / 11 / 30 | +0,57 | **< 0,0001** |
| Q4 vs Q4T | 36 | 12 / 6 / 18 | +0,12 | 0,29 |
| Q4 vs Q8 | 44 | 16 / 6 / 22 | −0,01 | 0,42 |
| B4 vs B8 | 44 | 10 / 20 / 14 | −0,01 | 0,49 |

Qwen vs Bielik w kategoriach: K5 15/15 i 14/15 zadań z większą liczbą błędów u Qwena (p = 0,0001 w obu kwantyzacjach), K6 15/16 i 14/16 (p = 0,0002 i 0,005), K4 nieistotne (p = 0,31 i 0,63; krótkie teksty, 8–9 remisów).

### Kontrola odporności

| Wariant | Q4 | Q4T | Q8 | B4 | B8 | p: Q4 vs B4 | p: Q8 vs B8 |
|---|---|---|---|---|---|---|---|
| główny (wyjątki automatyczne + słownik) | 0,86 | 0,77 | 0,78 | 0,36 | 0,28 | < 0,0001 | < 0,0001 |
| bez słownika (tylko wyjątki automatyczne) | 1,67 | 2,00 | 1,64 | 1,32 | 1,08 | 0,005 | 0,003 |
| bez żadnych wyjątków (surowy LanguageTool) | 2,93 | 3,37 | 2,76 | 2,67 | 2,19 | 0,29 | 0,10 |
| przed W27b (cudzysłowy liczone jako interpunkcja) | 1,93 | 1,62 | 1,96 | 0,41 | 0,31 | < 0,0001 | < 0,0001 |

### Typografia cudzysłowów (poza wynikiem)

| Konf. | Cytaty otwarte „ | Zamknięte ” lub “ | „ bez pary (zamknięte prostym ") | Cudzysłowy proste " |
|---|---|---|---|---|
| Q4 | 99 | 0 | 99 (100%) | 272 |
| Q4T | 63 | 2 | 61 (97%) | 254 |
| Q8 | 106 | 0 | 106 (100%) | 228 |
| B4 | 8 | 11 | 0 | 137 |
| B8 | 4 | 2 | 2 | 132 |

### Wnioski LanguageTool

- **Bielik pisze poprawniejszą polszczyzną: ok. 2,4 raza mniej błędów na 100 słów** (0,28–0,36 vs 0,77–0,86), w obu kwantyzacjach, w K5 i K6 prawie w każdym zadaniu (łącznie p < 0,0001). To pierwsza kategoria, w której widać przewagę „gospodarza”, zgodnie z obserwacją z testu wstępnego (W7). U Qwena to średnio jeden błąd na 115–130 słów, u Bielika jeden na 280–360 słów.
- **Różnica to prawie wyłącznie pisownia.** Wyrazy nieistniejące i źle odmienione zdarzają się u Qwena ok. 8 razy częściej (0,45–0,54 vs 0,05–0,07 na 100 słów), np. „natychkastiwej”, „infraczerwionej”, „nagraniów”, „pingsować”, „powinieneście”. Są też słowa z mieszanym alfabetem („osobисто”, „powinny遵循”). W gramatyce i interpunkcji różnic nie ma (0,07–0,17 i 0,10–0,17), a tam LanguageTool ma najwięcej fałszywych alarmów.
- **Kontrola trafności wzmacnia wniosek.** Zgłoszenia u Qwena są trafne częściej (20/30) niż u Bielika (4/10). Po odjęciu fałszywych alarmów różnica byłaby więc większa, nie mniejsza (orientacyjnie, próba 40 zgłoszeń).
- **Wniosek nie zależy od słownika**, czyli od jedynej decyzji oceniającego: bez słownika p = 0,005 i 0,003. Zależy natomiast od pominięcia skrótów, nazw i słów z polecenia. Surowy LanguageTool nie rozróżnia modeli (p = 0,29 i 0,10), bo w tekstach technicznych większość jego zgłoszeń pisowni to fałszywe alarmy (NVR, RTSP, Hikvision, imiona z MT-Bench).
- **Tryb myślenia i kwantyzacja bez wpływu** (Q4 vs Q4T p = 0,29, Q4 vs Q8 p = 0,42, B4 vs B8 p = 0,49), jak w K1–K6.
- **Poprawna polszczyzna nie przekłada się na ocenę całościową.** W K6 sędzia nie znalazł różnicy Qwen–Bielik (p = 1,0), a w K5 Qwen był opisowo wyżej. Błędy Qwena są widoczne przy czytaniu, ale rzadko zmieniają sens odpowiedzi.
- **Typografia:** Qwen otwiera cytat polskim „ i zamyka prostym " w 97–100% przypadków. Przed poprawką W27b ten jeden nawyk ponad dwukrotnie zawyżał jego wynik (Q4: 1,93 vs 0,86).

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
