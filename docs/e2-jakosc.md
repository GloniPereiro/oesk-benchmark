# E2: jakość odpowiedzi — projekt i stan

Wersja: 2026-11-29. Stan: **K1–K4 zmierzone** (`wyniki-e2.md`), **K6 zmierzone** (sędzia LLM + walidacja na podzbiorze, W24), **K5 zmierzone** (limit 3072, W25; sędzia LLM + walidacja ekspercka, W26), **błędy językowe zmierzone** (LanguageTool, W27).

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
| `benchmark/e2_przygotuj_k6.py` | pobiera MT-Bench PL z Hugging Face, losuje 4 rozmowy z każdej z 4 kategorii (seed 42) |
| `data/e2/k6.jsonl`, `data/e2/k6_wybor.json` | zadania K6 z treścią (Apache 2.0, w repozytorium) i identyfikatory MT-Bench z SHA-1 |
| `benchmark/e2_k6_porownanie.py` | K6: `przygotuj` (strona HTML do ślepej oceny + klucz), `wyniki` (odsetek wygranych, test znaków, zgodność i kappa Cohena oceniających), `podzbior` (porównania do walidacji sędziego) |
| `benchmark/e2_sedzia.py` | K6: sędzia LLM (Gemini API) na danych ze strony porównań, obie kolejności A/B, wznawianie (W24) |
| `benchmark/e2_zadania_k5.py` | K5: 15 pytań z wzorcami i rubrykami 0–3 (jedno źródło) → `data/e2/k5.jsonl` i `docs/k5-pytania.md` |
| `benchmark/e2_k5_ocena.py` | K5: `przygotuj` (strona HTML do ślepej oceny 0–3 + klucz), `wyniki` (średnie z CI bootstrap, rozkład ocen, pary: test Wilcoxona, zgodność oceniających: kappa ważona) |
| `benchmark/e2_sedzia_k5.py` | K5: sędzia LLM (Gemini API) z rubryką 0–3 na danych ze strony oceny, wznawianie (W26) |
| `benchmark/e2_languagetool.py` | błędy językowe w K4, K5, K6 (LanguageTool 6.8, `pl-PL`): `sprawdz`, `slowa` (ślepa lista do słownika), `wyniki` (błędy na 100 słów, pary, warianty odporności, typografia cudzysłowów), `porownaj` (zgodność dwóch przebiegów), W27 |
| `benchmark/test_e2_languagetool.py` | testy przygotowania tekstu i klasyfikacji zgłoszeń (bez LanguageTool) |
| `data/e2/lt_slownik.txt` | słownik dziedzinowy: 330 słów zgłaszanych przez LanguageTool, które nie są błędem (nazwy, żargon IT, wyrazy obce), z kryteriami w nagłówku |
| `benchmark/e2_jakosc.py` | przebieg E2: wszystkie pliki `data/e2/k*.jsonl` × 5 konfiguracji |

Zmiany w `wspolne.py`: `zapytanie_strumien` zbiera tekst myślenia (`_myslenie`) i liczbę jego fragmentów (`_fragmenty_myslenia`, ≈ tokeny myślenia). Pola pojawiają się tylko przy myśleniu, więc E1 i E5 działają bez zmian. Dla K6 doszła osobna funkcja `zapytanie_czat_strumien` (`/api/chat` z historią rozmowy); `zapytanie_strumien` bez zmian.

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

## K5. Pytania dziedzinowe CCTV i sieci

- Zestaw: `docs/k5-pytania.md` (generowany przez `e2_zadania_k5.py`, wersja 2026-11-28). 15 pytań otwartych: 7 z listy 26 kandydatów (`data/e2/k5_kandydaci.md`) i 8 napisanych przez Bracie, w tym 6 wprost z jego pracy (zgłoszenia, naprawy, rozbudowa systemu). Obszary: obliczenia i projekt 2, obraz i nagrywanie 4, diagnostyka 4, sieć i bezpieczeństwo 4, prawo 1.
- Kryterium wyboru: problemy najczęstsze w praktyce **i znane oceniającemu z własnej pracy**. Ocena ślepa 0–3 wymaga, żeby ekspert rozpoznał poprawną odpowiedź, dlatego odpadły tematy spoza jego doświadczenia (np. restart kamery PoE w nocy, odbicie IR od kopuły, WDR a BLC), choć były na liście kandydatów.
- Każde pytanie: jednoznaczny kontekst CCTV w treści (W11), jedno polecenie na końcu, wzorzec obejmujący wszystkie poprawne odpowiedzi i rubryka 0–3 z konkretnymi elementami. Zasady wspólne (błąd merytoryczny −1 poziom, elementy wykluczone treścią bez punktów, liczy się treść, nie długość) są zapisane w polu `ocena` każdego zadania, więc wchodzą do SHA-1 zadania.
- Poprawki przed zamrożeniem (2026-11-28): kontekst „kamery IP CCTV” wprost w pytaniach o uplink, strumienie, NTP, VLAN i zdalny dostęp; w pytaniu o uplink dopisane „Jeśli nie, co zaproponujesz?”, bo rubryka nagradza rozwiązanie; w wzorcu uplinku: rezygnacja ze strumienia pomocniczego nie wystarcza (192 Mb/s).
- Prompt = samo pytanie, bez dodatkowych poleceń (jak w K6). Te same `OPCJE_BAZOWE` co w K1–K4, ale limit odpowiedzi **3072 tokeny dla wszystkich konfiguracji** (W25).
- Ocena (`e2_k5_ocena.py`): ślepa, po jednej odpowiedzi na ekranie, odpowiedzi jednego pytania po kolei; kolejność pytań i odpowiedzi losowa (seed 42), identyfikatory O01–O75, klucz osobno, nazwy modeli zamaskowane. Informacja o ucięciu nie jest pokazywana (zdradzałaby konfigurację). Ocena 0–3 już po odjęciu poziomu za błąd merytoryczny, osobne pole „błąd merytoryczny” do analizy. Metryki: średnia z 95% CI (bootstrap), rozkład ocen, odsetek ocen ≥ 2, pary konfiguracji na tych samych pytaniach (dokładny test Wilcoxona, n = 15). Strona sprawdzona w Chromium: oceny klawiszami i kliknięciem, zapis po odświeżeniu, pobranie pliku, brak błędów JS.

## K6. Rozmowa (MT-Bench PL)

- Źródło: MT-Bench (Zheng i in. 2023, arXiv:2306.05685) w tłumaczeniu `lightblue/mt_bench_polish` (Apache 2.0; GPT-4o + korekta rodzimej użytkowniczki polskiego). 80 pytań, 8 kategorii po 10, każde pytanie to dwie tury: polecenie i polecenie dodatkowe odwołujące się do pierwszej odpowiedzi.
- Wybór: kategorie „czatowe” writing, roleplay, humanities, reasoning, po 4 pytania losowane ze stałym seedem (jeden generator, kategorie po kolei). Math, extraction i stem pokrywają się z K2, K3 i K1, coding jest poza zakresem. Przy numeracji MT-Bench 81–160 wychodzą pytania: pisanie 81, 82, 85, 90; odgrywanie ról 92, 93, 94, 96; humanistyka 151, 152, 157, 159; rozumowanie 101, 102, 104, 109 (rozumowanie ma odpowiedzi wzorcowe).
- Przebieg: każda tura przez `/api/chat` z całą historią. Model dostaje w historii **swoją** odpowiedź z tury 1, bez tekstu myślenia (zalecenie Qwen3, praktyka MT-Bench). Te same `OPCJE_BAZOWE` i limity co w K1–K4.
- Kontekst: druga tura niesie całą rozmowę, więc prompt + limit odpowiedzi mógłby przekroczyć `num_ctx 4096` (u Q4T: limit 3072). Przed każdą turą skrypt szacuje długość rozmowy (odpowiedzi modelu dokładnie: fragmenty strumienia; nowe polecenie zawyżająco: 2,5 znaku/token) i w razie potrzeby zmniejsza `num_predict` tej tury (`limit_tury`). W praktyce dotyczy to tylko Q4T po długiej pierwszej odpowiedzi; użyty limit jest zapisany przy każdej turze. `prompt_eval_count` drugiej tury bywa zaniżony (Ollama nie liczy tokenów z pamięci podręcznej promptu), więc kontrola opiera się na szacunku.
- Zapis: pole `tury` (odpowiedź, myślenie, tokeny, czas, `num_predict`, ucięcie dla każdej tury); `odpowiedz` = obie odpowiedzi razem (do LanguageTool); tokeny i czas w wierszu = suma tur. Błąd w turze przerywa rozmowę, a `--wznow` powtarza ją w całości.
- Ocena: **ślepe porównanie parami** przez człowieka (`e2_k6_porownanie.py`), na wzór oceny ludzkiej w MT-Bench. Pary odpowiadają pytaniom badawczym: **Q4 vs B4** (model), **Q8 vs B8** (model w drugiej kwantyzacji), **Q4 vs Q4T** (tryb myślenia). Par różniących się tylko kwantyzacją nie ma: w K1–K4 kwantyzacja nie dała żadnej istotnej różnicy, a każda para to 16 porównań do oceny ręcznej. Razem 48 porównań, 96 werdyktów, ok. 1,5 h oceny. **Zmienione w W24:** wszystkie porównania ocenia sędzia LLM, człowiek ocenia podzbiór 12 porównań do walidacji sędziego.
- Zaślepienie: w każdej parze 8 porównań ma pierwszą konfigurację jako A i 8 jako B (losowo które), kolejność porównań przemieszana (seed 42), klucz w osobnym pliku. Nazwy modeli w odpowiedziach (np. „Jestem Bielik”) zastąpione „[model]”, liczba zamian w kluczu. Strona to jeden plik HTML bez zależności: Markdown lub surowy tekst, skróty klawiszowe, postęp w przeglądarce i w pobieranym pliku JSON, czas oceny każdego porównania.
- Werdykt osobno dla tury 1 i 2 (A lepsza / remis / B lepsza). Kryteria dla oceniającego: przydatność, trafność, poprawność, głębia, kreatywność, szczegółowość, poprawność i naturalność polszczyzny; długość, pozycja i samo formatowanie nie są zaletą; w rozumowaniu zgodność z odpowiedzią wzorcową.
- Metryki: odsetek wygranych X (remis = 0,5), odsetek wśród rozstrzygniętych z 95% CI Wilsona, **dokładny test znaków** (bez remisów). Osobno tura 1, tura 2 i **rozmowa** (wygrywa konfiguracja z większą liczbą wygranych tur). Rozmowy są niezależne, tury jednej rozmowy nie, więc wynik główny to „rozmowa” (n = 16 na parę). Rozbicie na podkategorie (n = 4) tylko opisowo. Przy kilku oceniających: wyniki dla każdego osobno i odsetek zgodnych werdyktów.
- Ograniczenia: jeden oceniający (autor projektu), który zna style obu modeli z K1–K4, więc pełne zaślepienie nie jest możliwe (np. nawyk `**pogrubień**` i `\boxed{}` u Bielika). Odpowiedzi Q4 występują w dwóch parach (z B4 i z Q4T), więc oceniający może rozpoznać powtórzony tekst. Pusta, ucięta odpowiedź Q4T przegrywa z każdą niepustą. Sędzia LLM (W24) usuwa ograniczenie „jeden oceniający, który zna style modeli” dla wyniku głównego, ale ma własne skrzywienia (niżej).

## W24. K6: sędzia LLM i walidacja na podzbiorze (2026-11-28)

**Problem.** Odpowiedzi w parach często różnią się drobiazgami. 96 subtelnych werdyktów jednego, męczącego się oceniającego (~1,5 h) to głównie szum, a jedyny oceniający zna style modeli z K1–K4.

**Decyzja** (podjęta przed policzeniem jakichkolwiek werdyktów, niezależna od wyników):
- Wszystkie 48 porównań ocenia sędzia LLM: `benchmark/e2_sedzia.py`, model `gemini-4-hydrogen`, darmowy plan Gemini API. To wynik główny K6.
- Człowiek ocenia na tej samej stronie **warstwowy podzbiór 12 porównań** (po 4 z każdej pary, `e2_k6_porownanie.py podzbior`, seed 42): **P03 P06 P08 P09 P10 P16 P18 P27 P32 P34 P36 P39**, zanim zobaczy werdykty sędziego. Do tego P01, P02, P04 i P05, ocenione przed decyzją W24 (pierwsze porównania w kolejności przemieszanej seedem, więc też losowe). Razem 16 porównań (pary: Q4:B4 5, Q8:B8 6, Q4:Q4T 5), 32 werdykty. `wyniki` z oboma plikami ocen podaje zgodność i kappę Cohena na wspólnych werdyktach.

**Metodyka sędziego** (wzór: MT-Bench, Zheng i in. 2023 — tam sędzia LLM zgadzał się z ludźmi tak często jak ludzie między sobą):

| Element | Ustalenie |
|---|---|
| Wejście | dane wbudowane w stronę porównań: te same strony A/B, nazwy modeli zastąpione „[model]”, odpowiedzi wzorcowe w rozumowaniu. Skrypt **nie czyta klucza**, więc zaślepienie wynika z konstrukcji |
| Kryteria | identyczne z instrukcją dla człowieka na stronie (zgodność człowiek–sędzia jest porównywalna) |
| Skrzywienie pozycją | każde porównanie w kolejności AB i BA (96 wywołań). Werdykt tury = zgodny w obu kolejnościach, inaczej remis. Odsetek zgodnych kolejności = miara stabilności sędziego |
| Wywołanie | jedno na porównanie i kolejność, obie tury naraz (jak człowiek, który widzi całe porównanie). Odstępstwo od MT-Bench (tam tury osobno): połowa wywołań przy nieznanym limicie darmowego planu |
| Format | structured output (schemat JSON): dla każdej tury uzasadnienie przed werdyktem `A` / `B` / `remis`; myślenie `high` |
| Wybór modelu | inna rodzina niż Qwen i Bielik (brak faworyzowania „swoich” odpowiedzi), wielokrotnie silniejszy od modeli 4B, jedyny model Gemini 4 w darmowym planie (stan 2026-11-28), więc każdy odtworzy ocenę bez kosztów |
| Dane | w darmowym planie Google używa treści do ulepszania produktów. Dopuszczalne: MT-Bench PL jest publiczny (Apache 2.0), odpowiedzi modeli nie zawierają danych osobowych |
| Odtwarzalność | Gemini 4 ignoruje `temperature`, `top_p`, `top_k`, więc ocena nie jest deterministyczna. Każda surowa odpowiedź trafia do `results/e2_<data>_k6_sedzia_<model>_surowe.jsonl` (wersja modelu, poziom myślenia, SHA-1 instrukcji i promptu, tokeny). Skrypt odmawia dopisania wpisów z inną instrukcją lub poziomem myślenia do tego samego pliku |
| Limity | darmowy plan nie publikuje RPD (widać je tylko w AI Studio, bywają zmieniane). Przy limicie na minutę skrypt czeka (`RetryInfo`), przy dziennym zapisuje postęp i kończy; wznowienie tym samym poleceniem po 9:00 (północ czasu pacyficznego). Model spoza darmowego planu (`limit: 0`) i błędy 400/403 przerywają przebieg od razu |
| Klucz API | tylko zmienna środowiskowa `GEMINI_API_KEY`, nigdy w kodzie ani w repozytorium |

**Przebieg (2026-11-28).** 96/96 wywołań bez błędów. Darmowy plan wyczerpał się po 17 wywołaniach (dzienny limit projektu ok. 17–20 zapytań), resztę (79) wykonano w płatnym planie: ten sam model i ta sama instrukcja, koszt 1,66 $. Wyniki i walidacja: `wyniki-e2.md`, K6.

**Ograniczenia.** Sędzia LLM ma znane skrzywienia: pozycja (kontrolowana zamianą stron), długość odpowiedzi (tylko instrukcją), słabsza ocena rozumowania (stąd odpowiedzi wzorcowe). Zamiana niezgodnych kolejności na remis zmniejsza liczbę rozstrzygnięć, więc test znaków jest konserwatywny. Walidacja na 32 werdyktach ma szeroki przedział niepewności — raportujemy ją jako kontrolę, nie dowód równoważności z człowiekiem.

Uruchomienie (folder `oesk`, aktywne `.venv`):

```powershell
python benchmark/e2_sedzia.py results/e2_20261124_190051_k6_porownania.html --limit 4   # próba: 2 porównania
python benchmark/e2_sedzia.py results/e2_20261124_190051_k6_porownania.html             # całość; wznawia od miejsca przerwania
python benchmark/e2_k6_porownanie.py wyniki results/e2_20261124_190051_k6_klucz.json results/e2_20261124_190051_k6_oceny_gemini-4-hydrogen.json results/k6_oceny_<imię>.json
```

Test na atrapie Gemini API (2026-11-28): 96 wywołań; limit na minutę z `RetryInfo` (czekanie i ponowienie), HTTP 500 (ponowienie), werdykt spoza schematu (zapis błędu, powtórzenie przy wznowieniu), limit dzienny (przerwanie i wznowienie od miejsca przerwania), `limit: 0` (przerwanie bez pliku ocen), odmowa mieszania poziomów myślenia; części `thought` w odpowiedzi pomijane. Zamiana stron sprawdzona sędzią zgodnym z samym sobą: 100% zgodnych kolejności po odwzorowaniu BA → AB. `wyniki` z plikiem sędziego i częściowym plikiem człowieka: zgodność i kappa liczone na wspólnych werdyktach.

## W25. Limit tokenów za mały dla odpowiedzi otwartych (2026-11-28)

**Problem.** `NUM_PREDICT = 1024` dobrano do K1–K4 z założeniem, że wystarcza na każdą odpowiedź bez myślenia. W K5 (pytania otwarte) to założenie nie zachodzi: limit uciął **13 z 15 odpowiedzi Q4 i Q8** (Qwen pisze długo, ok. 3300 znaków do miejsca ucięcia), 1 z 30 odpowiedzi Bielika i 6 z 15 odpowiedzi Q4T (limit 3072 na myślenie i odpowiedź, jedna odpowiedź pusta). Oba modele kodują polski podobnie (ok. 3,2–3,6 znaku na token), więc to różnica długości odpowiedzi, a nie tokenizera. Ocena 0–3 mierzyłaby limit, a nie wiedzę, czyli wynik byłby błędny — to poprawka konieczna w rozumieniu sekcji 7 planu.

**Decyzja** (przed jakąkolwiek oceną K5):
- K5: jeden limit **3072 tokenów dla wszystkich konfiguracji** (`NUM_PREDICT_KATEGORII` w `e2_jakosc.py`; u Q4T bez zmian, mieści myślenie i odpowiedź). Prompty K5 mają poniżej 150 tokenów, więc limit mieści się w `num_ctx 4096`. Limit jest zapisywany przy każdej odpowiedzi (`num_predict`) i w meta.
- K5 uruchamiany ponownie w osobnym pliku wyników (`--kategorie K5`). Odpowiedzi K5 z limitem 1024 zostają w `e2_20261124_190051_odpowiedzi.jsonl` jako dowód problemu i nie są oceniane.
- K6 bez ponownego przebiegu. Ucięte tury bez myślenia: Q4 6/32, Q8 7/32, B4 2/32, B8 1/32 (Q4T 17/32 to znany koszt myślenia). Kontrola odporności: po wykluczeniu rozmów, w których ucięta jest tura Qwena lub Bielika bez myślenia (6 z 16 w obu parach), wniosek się nie zmienia — Q4 vs B4 4/4/2 (p = 0,69), Q8 vs B8 4/3/3 (p = 1,0). Ucięcia lekko przesuwają wynik na niekorzyść Qwena, ale żadna para nie staje się istotna (`wyniki-e2.md`, K6).

**Ponowny przebieg K5 (2026-11-28, 22:40–23:37, commit `25c11ee`, `results/e2_20261128_223952_*`):** 75/75 odpowiedzi, 0 błędów, 100% na GPU, 58 min. Konfiguracje bez myślenia: **0 uciętych** (mediana / maks. tokenów: Q4 1425 / 1779, Q8 1461 / 1696, B4 729 / 1025, B8 691 / 956), więc limit 3072 ma ok. 40% zapasu. Q4T: 6/15 uciętych (myślenie 1300–2800 tokenów + odpowiedź nie mieszczą się w 3072), w tym 1 pusta (K5-15) — znany koszt myślenia przy `num_ctx 4096`, raportowany obok wyniku. Odpowiedzi Bielika są o połowę krótsze niż Qwena (mediana ok. 2600 vs 4700 znaków); rubryka liczy elementy odpowiedzi, więc przy analizie sprawdzimy związek długości z oceną.

**Wniosek metodyczny:** limit tokenów trzeba dobrać do rodzaju zadania i po przebiegu, przed oceną, sprawdzić odsetek ucięć w każdej konfiguracji.

## W26. K5: sędzia LLM z rubryką i walidacja ekspercka na podzbiorze (2026-11-29)

**Problem.** Ręczna ocena 75 odpowiedzi to ok. 1,5 h. Odpowiedzi różnią się drobiazgami (ta sama obserwacja co w K6, W24), a 75 subtelnych ocen 0–3 jednego męczącego się oceniającego to dużo szumu.

**Decyzja** (przed policzeniem jakichkolwiek ocen K5, niezależna od wyników; wzór: W24):
- Wszystkie 75 odpowiedzi ocenia sędzia LLM: `benchmark/e2_sedzia_k5.py`, model `gemini-4-hydrogen`, myślenie `high`, instrukcja `k5-v1`. To wynik główny K5.
- Bracie ocenia na stronie **pierwsze 5 pytań w kolejności strony: odpowiedzi O01–O25** (5 pytań × 5 konfiguracji). Kolejność pytań na stronie jest losowa (seed 42), więc to losowa próbka pytań z kompletem konfiguracji. Ocenia, zanim zobaczy oceny sędziego (skrypt ich nie wyświetla). `e2_k5_ocena.py wyniki` z oboma plikami podaje zgodność dokładną, zgodność ±1 poziom i kappę Cohena ważoną kwadratowo.

**Metodyka sędziego** (wzór: ocena pojedynczych odpowiedzi z odpowiedzią wzorcową w MT-Bench):

| Element | Ustalenie |
|---|---|
| Wejście | dane wbudowane w stronę oceny: pytanie, wzorzec, rubryka, zasady wspólne, odpowiedź z zamaskowanymi nazwami modeli. Skrypt **nie czyta klucza** |
| Wywołanie | jedna odpowiedź na wywołanie, ocena bezwzględna względem wzorca, więc nie ma skrzywienia pozycją (w K6 potrzebna była zamiana stron) |
| Kryteria | te same zasady i rubryka co dla człowieka; ocena już po odjęciu poziomu za błąd merytoryczny |
| Format | structured output: spełnione elementy rubryki, błędy merytoryczne, uzasadnienie, ocena 0–3 (liczba całkowita) |
| Odtwarzalność | jak w W24: surowe odpowiedzi w `results/e2_<data>_k5_sedzia_<model>_surowe.jsonl` (wersja modelu, poziom myślenia, SHA-1 instrukcji i promptu, tokeny); brak mieszania wersji instrukcji w jednym pliku |
| Koszt | płatny plan Gemini API, szacunkowo 1,5–2 $ za 75 wywołań (pomiar z K6: ok. 3,3 tys. tokenów wejścia i 2,6 tys. wyjścia z myśleniem na wywołanie) |

**Ograniczenia.** Rubryka liczy elementy odpowiedzi, a Qwen pisze ok. dwa razy dłużej niż Bielik, więc długość może się wiązać z oceną u obu oceniających; po ocenie sprawdzamy związek długości z oceną. Walidacja na 25 odpowiedziach ma szeroki przedział niepewności. Sędzia nie ma doświadczenia praktycznego oceniającego — dlatego wzorce i rubryki napisał ekspert, a jego ocena podzbioru jest kontrolą.

**Przebieg (2026-11-29).** Sędzia: 75/75 wywołań bez błędów, 1,61 $. Bracie ocenił 46 odpowiedzi (więcej niż 25), w 26 min. Zgodność: dokładna 43%, ±1 poziom 87%, kappa ważona 0,41; człowiek łagodniejszy o 0,46 poziomu, głównie przez rzadsze wykrywanie błędów merytorycznych. Wyniki: `wyniki-e2.md`, K5.

Test na atrapie Gemini API (2026-11-29): 75 wywołań; limit na minutę (czekanie), ocena spoza zakresu (błąd i powtórzenie przy wznowieniu), ocena jako liczba 3.0 (akceptowana), limit dzienny (przerwanie i wznowienie), plik ocen w formacie strony; `e2_k5_ocena.py wyniki` z plikiem sędziego i częściowym plikiem człowieka liczy zgodność i kappę ważoną na wspólnych odpowiedziach. Sędzia K6 po zmianie `wywolaj` (parametry instrukcji i schematu) działa bez zmian.

## W27. Błędy językowe: LanguageTool (2026-11-29)

**Cel.** Metryka z planu: liczba błędów językowych na 100 słów w odpowiedziach otwartych (K4, K5, K6). Mierzy poprawność polszczyzny niezależnie od treści, którą oceniają K5 i K6.

**Decyzje** (przed policzeniem wyników konfiguracji). Klasyfikację zgłoszeń sprawdziliśmy na tekście testowym z celowymi błędami i terminami CCTV, bez odpowiedzi modeli.

| Element | Ustalenie |
|---|---|
| Narzędzie | LanguageTool **6.8** (wydanie z ustaloną wersją; SHA-256 archiwum sprawdzana z manifestem pakietu), `pl-PL`, reguły domyślne, lokalny serwer przez `language_tool_python` 3.4.0; wymaga Javy 17+ |
| Teksty | ostateczne odpowiedzi, bez tekstu myślenia Q4T; K6: obie tury razem; K5 z przebiegu z limitem 3072 (W25). Pominięte: 8 pustych odpowiedzi Q4T (5 w K4, 3 w K6) |
| K4 | pominięte zadania, których reguły wymuszają tekst niezgodny z ortografią albo niebędący prozą: wielkie litery (K4-06), małe litery (K4-12, K4-20), bez przecinków (K4-09), JSON (K4-03, K4-10, K4-16). Zostaje 13 zadań |
| Przygotowanie tekstu | usunięte bloki kodu, kod w linii, LaTeX, adresy URL, HTML i znaczniki Markdown; linie i komórki tabel jako osobne akapity. Mierzymy język, nie formatowanie |
| Grupy | **pisownia** (SPELLING, TYPOS, PRAWDOPODOBNE_LITEROWKI, CASING, PHONETICS), **gramatyka** (GRAMMAR, GENDER, SYNTAX, WORD_ORDER, MISC), **leksyka** (STYLE – błędy leksykalne, REDUNDANCY – pleonazmy, CONFUSED_WORDS – frazeologia), **interpunkcja** (PUNCTUATION). Wynik główny to suma czterech grup. Poza wynikiem: TYPOGRAPHY, NUMBERS, SEMANTICS (wyrazy modne), zgłoszenia typu `whitespace`, UPPERCASE_SENTENCE_START (punkt listy małą literą to norma), PL_WORD_REPEAT (powtórzenia, styl) |
| Terminy techniczne | słownik LanguageTool nie zna skrótów i nazw. Zgłoszenie pisowni jest pomijane automatycznie, gdy token ma cyfrę, co najmniej 2 wielkie litery (NVR, PoE, VLAN-u), znak adresu lub ścieżki albo występuje w poleceniu zadania (imiona z MT-Bench, celowe błędy w tekście do poprawienia) |
| Słownik dziedzinowy | pozostałe 494 zgłoszone słowa trafiły na ślepą listę (`slowa`: słowo, liczba wystąpień, przykład kontekstu, bez konfiguracji). 324 poprawne (nazwy własne, żargon IT, poprawnie zapisane wyrazy obce) → `data/e2/lt_slownik.txt`. 170 zostaje błędami: literówki, wyrazy nieistniejące i źle odmienione, kalki, mieszane alfabety, angielskie słowa wpięte w polskie zdanie. Listę ocenił Claude przed wyliczeniem wyników konfiguracji; kryteria są w nagłówku pliku, więc Bracie może ją przejrzeć |
| Statystyka | wskaźnik zbiorczy (suma błędów / suma słów × 100) z 95% CI bootstrap (10 000 losowań odpowiedzi w obrębie K4, K5, K6, seed 42), mediana wskaźnika odpowiedzi, odsetek odpowiedzi z błędem; pary na tych samych zadaniach: bilans i dokładny test Wilcoxona różnic wskaźników (jak w K5) |
| Kontrola odporności | ten sam wynik bez słownika i bez żadnych wyjątków pisowni |

**W27b. Poprawka po pierwszym przeliczeniu: kształt cudzysłowów.** W pierwszym wyniku (`e2_lt_20261129_103239_przed_w27b_*`) u Qwena ponad połowę zgłoszeń dała jedna reguła, `PL_UNPAIRED_BRACKETS` (Q4: 197 z 352). Przyczyna: Qwen zapisuje cytaty jako „tekst" (polski cudzysłów otwierający, prosty zamykający). LanguageTool zgłasza wtedy oba znaki jako niesparowane, a do tego poprawnie domknięty nawias, w którym stoi taki cytat. To kształt znaku, czyli typografia, którą wykluczyliśmy z założenia. LanguageTool trzyma jednak tę regułę w kategorii PUNCTUATION, a tekst testowy tego nie pokazał. Bez poprawki „błędy językowe” mierzyłyby głównie styl cudzysłowów, więc wynik byłby błędny w rozumieniu sekcji 7 planu.

- **Poprawka:** przed sprawdzeniem wszystkie cudzysłowy podwójne („ ” “ ‟ « » ") są ujednolicane do ", a styl cudzysłowów liczymy osobno z oryginału.
- Decyzja zapadła po zobaczeniu wyników, dlatego oba przebiegi są w repozytorium, a wynik sprzed poprawki jest raportowany obok. Lista słów do słownika jest w obu przebiegach identyczna.

**Kontrola trafności zgłoszeń.** 40 losowych policzonych błędów (seed 42), ocenionych bez informacji o konfiguracji (`e2_lt_20261129_103826_kontrola_trafnosci.csv`):

- trafne 24/40 (60%): pisownia 17/21, interpunkcja 5/9, gramatyka 2/8, leksyka 0/2;
- typowe fałszywe alarmy: „Part 10” (MPEG-4) wzięte za liczebnik, zdanie zaczynające się od „Ale”, „Dodatkowo” jako rzekomy anglicyzm, „który/która” odniesione do niewłaściwego rzeczownika, reguła przecinka obejmująca dwa zdania;
- po odkryciu konfiguracji: Qwen 20/30, Bielik 4/10 (w pisowni Qwen 17/19, Bielik 0/2).

**Przebieg (2026-11-29).** Środowisko Linux w sesji Claude (Java 21), bo LanguageTool potrzebuje tylko zapisanych odpowiedzi. 212 odpowiedzi, 74 s. Przy tej samej wersji LanguageTool jest deterministyczny, więc przebieg na Windows powinien dać te same dopasowania. Sprawdza to polecenie `porownaj`.

Uruchomienie (folder `oesk`, aktywne `.venv`):

```powershell
winget install EclipseAdoptium.Temurin.21.JRE   # Java 17+, jednorazowo; potem nowy terminal
pip install -r requirements.txt                 # language_tool_python 3.4.0
python benchmark/test_e2_languagetool.py
python benchmark/e2_languagetool.py sprawdz     # pierwsze uruchomienie pobiera LanguageTool 6.8 (~260 MB)
python benchmark/e2_languagetool.py slowa results/e2_lt_<data>_surowe.jsonl
python benchmark/e2_languagetool.py wyniki results/e2_lt_<data>_surowe.jsonl
python benchmark/e2_languagetool.py porownaj results/e2_lt_20261129_103826_surowe.jsonl results/e2_lt_<data>_surowe.jsonl
```

**Ograniczenia.** LanguageTool bez wersji premium i bez modeli n-gramowych wykrywa tylko część błędów, a w gramatyce ma dużo fałszywych alarmów. Wynik mierzy błędy wykrywalne regułami, nie pełną poprawność językową. Nie ocenia naturalności tekstu ani kalk składniowych. Słownik dziedzinowy ocenił jeden oceniający (Claude), ślepo.

**Wniosek metodyczny:** surowa liczba zgłoszeń LanguageTool nie jest miarą jakości języka w tekstach technicznych. Trzeba sprawdzić, co narzędzie faktycznie liczy (tu: skróty, nazwy i kształt cudzysłowów), tak jak przegląd odpowiedzi w W23.

## Przebieg

- Parametry: `OPCJE_BAZOWE` (temperatura 0, seed 42, jawne próbkowanie, `num_ctx 4096`, `num_gpu 99`). `num_predict` 1024, dla Q4T 3072 (myślenie wlicza się do limitu).
- Konfiguracje po kolei (Q4, Q4T, Q8, B4, B8): wyładowanie modeli, zapytanie rozgrzewające, kontrola udziału GPU, potem wszystkie zadania w jednej losowej kolejności (seed 42), takiej samej dla każdej konfiguracji. Przeplatanie jak w E1 niepotrzebne: temperatura GPU nie wpływa na treść odpowiedzi.
- Każda odpowiedź zapisywana od razu (`_odpowiedzi.jsonl`), więc przerwany przebieg można dokończyć (`--wznow`). Odpowiedzi z błędem są przy wznowieniu powtarzane.
- `--ocen` ocenia zapisane odpowiedzi ponownie aktualną wersją `ocena.py` bez uruchamiania modeli. Każda odpowiedź ma SHA-1 definicji zadania; zmiana zadania po przebiegu daje ostrzeżenie.
- Odpowiedź z błędem generowania liczona jako błędna (w K5 i K6: bez oceny, do powtórzenia) i raportowana w kolumnie `bledow`. Odpowiedzi ucięte limitem (`done_reason=length`) oceniane normalnie i zliczane osobno.
- Statystyka: trafność z 95% CI Wilsona (przy n = 20–50 i wynikach bliskich 0 lub 100% przybliżenie normalne zawodzi). Porównania par konfiguracji (test McNemara na tych samych zadaniach) w etapie analizy.

Test na atrapie Ollamy (2026-11-24): zapis, wznowienie po błędzie HTTP 500, myślenie Q4T, ponowna ocena, podsumowanie — działa.

Test K6 na atrapie Ollamy (2026-11-25): rozmowy dwuturowe (historia bez myślenia, `think` tylko u Qwena), wznowienie po błędzie w turze, zmniejszenie limitu tury 2 po długiej odpowiedzi Q4T (3072 → 1340, rozmowa mieści się w 4096), `--ocen`; skróty SHA-1 zadań K2 i K4 identyczne jak przed zmianą. Strona oceny sprawdzona w Chromium: 96 werdyktów kliknięciami i skrótami, zapis po odświeżeniu, pobranie i wczytanie pliku ocen, brak błędów JS; `wyniki` z dwoma oceniającymi i odrzucenie pliku z inną sygnaturą.

## Kolejne kroki

1. ~~Przebieg K1 + K4~~ — zrobione 2026-11-24.
2. ~~K2 i K3~~ — gotowe 2026-11-24, przebieg `--wznow` tego samego wieczoru.
3. ~~K6 (MT-Bench PL + porównanie parami)~~ — zrobione 2026-11-28: sędzia LLM (96 wywołań), ręczna walidacja 16 porównań, wyniki w `wyniki-e2.md`.
4. K5: ~~wybór 15 pytań~~ — zestaw gotowy 2026-11-28 (`k5-pytania.md`); ~~pierwszy przebieg (limit 1024)~~ — odrzucony, W25. ~~Przebieg z limitem 3072~~ — zrobione 2026-11-28 (`e2_20261128_223952`), strona oceny przygotowana 2026-11-29. ~~Ocena (W26)~~ — zrobione 2026-11-29: sędzia LLM 75 odpowiedzi, Bracie 46; wyniki w `wyniki-e2.md`.
5. Przebieg `--wznow results/e2_20261124_190051_odpowiedzi.jsonl` (bez `--kategorie`, żeby meta zachowała skróty wszystkich plików zadań).
6. ~~LanguageTool (błędy na 100 słów w K4, K5, K6)~~ — zrobione 2026-11-29 (W27, poprawka W27b), wyniki w `wyniki-e2.md`.
