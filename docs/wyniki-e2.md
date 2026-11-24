# Wyniki E2: K1 i K4 (2026-11-24 19:00–20:20, dom)

Pliki: `results/e2_20261124_190051_*`. 70 zadań (50 K1 + 20 K4) × 5 konfiguracji = 350 odpowiedzi, 0 błędów, wszystkie konfiguracje w 100% na GPU, commit `971eba3`. Czas przebiegu 79 min, z czego Q4T 62 min.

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
