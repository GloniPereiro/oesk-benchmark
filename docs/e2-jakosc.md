# E2: jakość odpowiedzi — projekt i stan

Wersja: 2026-11-24. Stan: **K1 i K4 zmierzone** (`wyniki-e2.md`), **K2 i K3 gotowe do uruchomienia**, K5 i K6 w przygotowaniu.

## Pliki

| Plik | Rola |
|---|---|
| `benchmark/e2_przygotuj_k1.py` | pobiera LLMzSzŁ z Hugging Face, odrzuca pytania nienadające się do testu tekstowego, losuje 50 (seed 42) |
| `data/e2/k1.jsonl` | zadania K1 z treścią — **poza repozytorium** (README zbioru nie podaje licencji) |
| `data/e2/k1_wybor.json` | identyfikatory i SHA-1 wylosowanych pytań — w repozytorium, do weryfikacji odtworzenia |
| `data/e2/k4.jsonl` | 20 poleceń z 35 regułami weryfikowalnymi |
| `benchmark/e2_zadania_k2.py` | 20 zadań K2; poprawne wyniki liczone w kodzie obok treści |
| `data/e2/k2.jsonl` | zadania K2 (w repozytorium) |
| `benchmark/e2_generuj_k3.py` | generator 20 zadań K3: dane syntetyczne i poprawne odpowiedzi liczone kodem |
| `data/e2/k3.jsonl` | zadania K3 (w repozytorium; odtwarzalne generatorem) |
| `benchmark/ocena.py` | automatyczna ocena (K1: litera, K2: liczba, K3: pola JSON, K4: reguły strict i loose) |
| `benchmark/test_ocena.py` | testy oceny: dla każdego zadania K4 odpowiedź poprawna i błędna, 11 przypadków odczytu litery |
| `benchmark/e2_jakosc.py` | przebieg E2: wszystkie pliki `data/e2/k*.jsonl` × 5 konfiguracji |

Zmiana w `wspolne.py`: `zapytanie_strumien` zbiera tekst myślenia (`_myslenie`) i liczbę jego fragmentów (`_fragmenty_myslenia`, ≈ tokeny myślenia). Pola pojawiają się tylko przy myśleniu, więc E1 i E5 działają bez zmian.

## K1. Wiedza ogólna (LLMzSzŁ)

- Źródło: Jassem i in. 2025 (arXiv:2501.02266), `amu-cai/llmzszl-dataset`, ~19 tys. pytań z egzaminów CKE.
- Filtr: dokładnie 4 niepuste odpowiedzi; bez odwołań do rysunków, wykresów, tabel, map i zdjęć (model ich nie widzi); pytanie z odpowiedziami ≤2500 znaków.
- Losowanie proste (nie warstwowe) 50 pytań ze stałym seedem. Rozkład kategorii raportowany po losowaniu.
- Prompt: szablon autorów zbioru („Przykładowe pytanie egzaminacyjne, test jednokrotnego wyboru”) + polecenie „Odpowiedz wyłącznie jedną literą: A, B, C lub D.”
- Odczyt litery: (1) litera na początku odpowiedzi, (2) jawne „odpowiedź: X”, (3) jedyna samodzielna wielka litera A–D w tekście. Tylko wielkie litery (małe „a” to spójnik). „A lub B” = brak odpowiedzi. Nieodczytana = błędna.
- Dodatkowa metryka `format_ok`: odpowiedź to sama litera (≤3 znaki).
- **Ograniczenie porównania z leaderboardem LLMzSzŁ:** autorzy oceniali log-prawdopodobieństwo odpowiedzi (LM Evaluation Harness), my — wygenerowaną literę. Wynik porównujemy tylko orientacyjnie.

## K2. Rozumowanie

20 zadań tekstowych z odpowiedzią liczbową: procenty (obniżka i podwyżka, VAT), proporcje, wspólna praca, prędkość średnia i ruch naprzeciw, wiek, geometria, procent składany, mieszaniny, czas, ułamki, ciąg geometryczny, kombinatoryka (uściski dłoni), prawdopodobieństwo, zbiory (włączania–wyłączania) oraz trzy zadania z realiów CCTV (GB nagrań na dobę, ile dób zmieści dysk). Treści napisane ręcznie, **wyniki liczone w kodzie** obok treści (`e2_zadania_k2.py`).

- Model może rozumować; polecenie: ostatnia linia „Odpowiedź: <liczba>”. Odczyt: ostatnie „Odpowiedź: X”, potem `\boxed{X}`, na końcu ostatnia liczba w tekście. Liczby z przecinkiem i spacją tysięcy („11 025,00”) rozpoznawane.
- Tolerancja 0,01 (K2-15, wynik zaokrąglony do 0,1: tolerancja 0,051). `format_ok`: ostatnia linia to dokładnie „Odpowiedź: <liczba>” (pogrubienie dopuszczalne).
- K2 jest jedyną kategorią, w której rozumowanie na głos jest wprost dozwolone dla wszystkich konfiguracji, więc porównanie Qwen bez myślenia vs Bielik jest tu uczciwsze niż w K1.

## K3. Praca na danych

20 zadań, każde z **własnym zestawem danych** (osobny seed), żeby błąd na jednym zbiorze nie przenosił się na kolejne zadania. Poprawną odpowiedź liczy generator z tych samych danych; jeśli wylosowane dane nie dają jednoznacznej odpowiedzi (np. remis przy „najwięcej”), losuje ponownie.

| Dane | Zadania |
|---|---|
| Inwentarz kamer (CSV, `;`, przecinek dziesiętny) | K3-01–08: liczenie wg producenta, suma poboru PoE w lokalizacji, zduplikowany IP, kamery offline, maksimum poboru, firmware starszy niż wersja (porównanie liczbowe V5.7.10 > V5.7.3), IP spoza podsieci, średnia rozdzielczość |
| Dziennik zdarzeń rejestratora | K3-09–13: liczba utrat sygnału kanału, kanał z największą liczbą detekcji, łączny czas bez sygnału [min], zdarzenia nocne 22:00–05:59, pierwsza detekcja po zasłonięciu obiektywu |
| Konfiguracja switcha (składnia Cisco IOS) | K3-14–17: porty w VLAN 20, porty wyłączone, port/VLAN/PoE/stan urządzenia o danym opisie, kamery bez PoE |
| Łączenie źródeł i inne | K3-18: inwentarz + dziennik (kamera z największą liczbą utrat, przez kanał NVR); K3-19: tablica ARP (konflikt IP, dwa MAC); K3-20: budżet PoE switcha (suma, zapas, czy wystarcza) |

- Odpowiedź: obiekt JSON z podanymi polami. **Ocena wartości**, nie formatu: JSON wyciągany także z bloku ```json lub spośród tekstu (format bada K4). Liczby z tolerancją 0,006 (także zapis z przecinkiem), napisy bez wielkości liter (Gi1/0/3 = GigabitEthernet1/0/3, 5:23 = 05:23), listy jako zbiory (bez duplikatów), bool także jako „tak/nie”.
- Metryki: **wszystkie pola poprawne** (wynik główny), odsetek poprawnych pól (częściowe), `format_ok` (sam czysty JSON z dokładnie tymi kluczami).
- Długość promptów 458–1713 znaków. Limit 1900 znaków, bo Q4T potrzebuje 3072 tokenów na myślenie i odpowiedź w `num_ctx 4096`, a Qwen koduje cyfry pojedynczo (dane liczbowe ≈ 2 znaki/token). `e2_jakosc.py` zapisuje `ryzyko_kontekstu`, gdy prompt + limit odpowiedzi przekracza `num_ctx`.

## K4. Wykonywanie poleceń

Wzór: IFEval (Zhou i in. 2023), reguły sprawdzane programem, bez oceny przez człowieka ani przez LLM. 20 zadań, 1–3 reguły w zadaniu, 35 reguł łącznie, 23 typy reguł (liczba punktów, limit słów, zakazane i wymagane słowa, JSON z typami pól, początek i koniec tekstu, akapity, wielkie i małe litery, sekcje, cudzysłów, P.S. …).

- Zakazane i wymagane słowa sprawdzane **rdzeniem** (np. `kamer` → kamera, kamery, kamerze), bo polski się odmienia.
- Metryki: **strict** (wynik główny: wszystkie reguły zadania spełnione dokładnie), **loose** (po usunięciu formatowania Markdown: bloki ```, `**`, nagłówki `#`, punkty `*`/`•` → `-`, `1)` → `1.`), **reguły strict** (odsetek spełnionych pojedynczych reguł). Różnica strict − loose pokazuje, ile błędów to tylko nawyki formatowania.

## Przebieg

- Parametry: `OPCJE_BAZOWE` (temperatura 0, seed 42, jawne próbkowanie, `num_ctx 4096`, `num_gpu 99`). `num_predict` 1024, dla Q4T 3072 (myślenie wlicza się do limitu).
- Konfiguracje po kolei (Q4, Q4T, Q8, B4, B8): wyładowanie modeli, zapytanie rozgrzewające, kontrola udziału GPU, potem wszystkie zadania w jednej losowej kolejności (seed 42), takiej samej dla każdej konfiguracji. Przeplatanie jak w E1 niepotrzebne: temperatura GPU nie wpływa na treść odpowiedzi.
- Każda odpowiedź zapisywana od razu (`_odpowiedzi.jsonl`), więc przerwany przebieg można dokończyć (`--wznow`). Odpowiedzi z błędem są przy wznowieniu powtarzane.
- `--ocen` ocenia zapisane odpowiedzi ponownie aktualną wersją `ocena.py` bez uruchamiania modeli. Każda odpowiedź ma SHA-1 definicji zadania; zmiana zadania po przebiegu daje ostrzeżenie.
- Odpowiedź z błędem generowania liczona jako błędna i raportowana w kolumnie `bledow`. Odpowiedzi ucięte limitem (`done_reason=length`) oceniane normalnie i zliczane osobno.
- Statystyka: trafność z 95% CI Wilsona (przy n = 20–50 i wynikach bliskich 0 lub 100% przybliżenie normalne zawodzi). Porównania par konfiguracji (test McNemara na tych samych zadaniach) w etapie analizy.

Test na atrapie Ollamy (2026-11-24): zapis, wznowienie po błędzie HTTP 500, myślenie Q4T, ponowna ocena, podsumowanie — działa.

## Kolejne kroki

1. ~~Przebieg K1 + K4~~ — zrobione 2026-11-24.
2. ~~K2 i K3~~ — gotowe 2026-11-24, przebieg `--wznow` tego samego wieczoru.
3. K5 (wybór pytań przez Bracie + skrypt ślepej oceny), K6 (MT-Bench PL + porównanie parami).
4. Przebieg `--wznow results/e2_20261124_190051_odpowiedzi.jsonl` dla K5 i K6.
