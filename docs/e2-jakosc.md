# E2: jakość odpowiedzi — projekt i stan

Wersja: 2026-11-24. Stan: **K1 i K4 gotowe do uruchomienia**, K2, K3 i K5 w przygotowaniu.

## Pliki

| Plik | Rola |
|---|---|
| `benchmark/e2_przygotuj_k1.py` | pobiera LLMzSzŁ z Hugging Face, odrzuca pytania nienadające się do testu tekstowego, losuje 50 (seed 42) |
| `data/e2/k1.jsonl` | zadania K1 z treścią — **poza repozytorium** (README zbioru nie podaje licencji) |
| `data/e2/k1_wybor.json` | identyfikatory i SHA-1 wylosowanych pytań — w repozytorium, do weryfikacji odtworzenia |
| `data/e2/k4.jsonl` | 20 poleceń z 35 regułami weryfikowalnymi |
| `benchmark/ocena.py` | automatyczna ocena (K1: litera, K4: reguły strict i loose) |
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

1. `python benchmark/test_ocena.py`, potem `python benchmark/e2_przygotuj_k1.py` (sprawdzić rozpoznany format zbioru i przykładowe zadanie).
2. `python benchmark/e2_jakosc.py --test`, potem pełny przebieg K1 + K4 (szac. 40–70 min, najdłużej Q4T).
3. K3 (generator danych CCTV), K2 (zadania liczbowe do przejrzenia), K5 (pytania eksperckie Bracie + skrypt ślepej oceny).
