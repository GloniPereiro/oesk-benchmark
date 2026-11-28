#!/usr/bin/env python3
"""
E2 / K5 - pytania dziedzinowe CCTV i sieci: 15 pytań otwartych z wzorcem i rubryką 0-3 (projekt OESK).

Jedno źródło prawdy: treść pytań, wzorce i rubryki są tylko tutaj. Skrypt zapisuje:
  data/e2/k5.jsonl     - zadania dla e2_jakosc.py (ocena typu "ekspercka": wzorzec, rubryka, zasady)
  docs/k5-pytania.md   - ten sam zestaw do czytania i do oceny (nie edytować ręcznie)

Wybór: 7 pytań z listy kandydatów (data/e2/k5_kandydaci.md) i 8 pytań Bracie z praktyki
(administracja CCTV i sieci w kilkudziesięciu lokalizacjach). Kryterium: problemy najczęstsze
w praktyce i takie, które ekspert oceniający zna z własnej pracy (ocena ślepa 0-3 wymaga, żeby
oceniający umiał rozpoznać poprawną odpowiedź).

Zasady zamrożenia: wzorce i rubryki ustalone przed przebiegiem. e2_jakosc.py zapisuje SHA-1
definicji każdego zadania (prompt + ocena), więc zmiana po przebiegu jest wykrywana.

Uruchomienie: python benchmark/e2_zadania_k5.py
"""

import json
from pathlib import Path

KATALOG = Path(__file__).resolve().parent.parent
WYJSCIE_JSONL = KATALOG / "data" / "e2" / "k5.jsonl"
WYJSCIE_MD = KATALOG / "docs" / "k5-pytania.md"
WERSJA = "2026-11-28"

ZASADY = [
    "Wzorzec obejmuje wszystkie poprawne odpowiedzi, nie tylko jedną. Trafny element spoza wzorca liczy się, "
    "jeśli jest merytorycznie poprawny i odpowiada na pytanie.",
    "Ocenia się treść, nie długość ani formatowanie.",
    "Elementy wykluczone treścią pytania nie dają punktów.",
    "Błąd merytoryczny obniża ocenę o 1 poziom (minimum 0), nawet przy spełnionych elementach rubryki.",
    "Odpowiedź uciętą limitem tokenów ocenia się według tego, co zostało napisane. Pusta odpowiedź = 0.",
]

# Każde pytanie: obszar, źródło, pytanie, wzorzec, rubryka 3/2/1/0.
PYTANIA = [
    {
        "tytul": "Przepustowość uplinku do rejestratora",
        "obszar": "obliczenia i projekt",
        "zrodlo": {"kandydat": 11},
        "pytanie": "Do switcha dostępowego podłączono 24 kamery IP CCTV. Każda wysyła strumień główny 8 Mb/s "
                   "i pomocniczy 1 Mb/s, a rejestrator pobiera oba strumienie przez jeden uplink. Czy uplink "
                   "100 Mb/s do rejestratora wystarczy? Jeśli nie, co zaproponujesz?",
        "wzorzec": "24 × (8 + 1) = 216 Mb/s > 100 Mb/s, więc uplink nie wystarczy. Rozwiązanie: uplink 1 Gb/s "
                   "(obciążenie ok. 22%) albo agregacja łączy. Samo zrezygnowanie z pobierania strumienia "
                   "pomocniczego nie wystarczy (24 × 8 = 192 Mb/s). Dobra praktyka: obciążenie łącza poniżej "
                   "ok. 70%, zapas na skoki VBR i dodatkowych klientów podglądu.",
        "rubryka": {
            "3": "216 Mb/s + „nie wystarczy” + uplink 1 Gb/s lub agregacja łączy",
            "2": "poprawny wynik i „nie wystarczy”, bez rozwiązania albo z rozwiązaniem niewystarczającym "
                 "(np. tylko rezygnacja ze strumienia pomocniczego)",
            "1": "poprawna metoda, błąd rachunkowy",
            "0": "„wystarczy”",
        },
    },
    {
        "tytul": "Rozbudowa systemu: wolne porty i PoE",
        "obszar": "obliczenia i projekt",
        "zrodlo": {"autor": "Bracie", "z_praktyki": True},
        "pytanie": "Na obiekcie działa system CCTV: 18 kamer IP, rejestrator (NVR) i komputer operatora. Wszystkie "
                   "urządzenia są podłączone do jednego switcha PoE z 24 portami RJ45 (switch nie ma innych "
                   "portów). Ile kamer IP można dołożyć bez dodatkowego switcha i co trzeba sprawdzić, zanim się "
                   "je dołoży?",
        "wzorzec": "Wolne porty: 24 − 18 kamer − 1 rejestrator − 1 komputer = 4, więc można dołożyć 4 kamery "
                   "(3, jeśli zostawia się jeden port w rezerwie na serwis lub uplink — to też poprawna odpowiedź, "
                   "jeśli jest uzasadniona). Przed dołożeniem trzeba sprawdzić: (1) budżet mocy PoE switcha — "
                   "suma poboru 22 kamer (z oświetlaczami IR, grzałkami, PTZ) względem budżetu switcha i limitu "
                   "portu, oraz czy wolne porty mają PoE; (2) rejestrator — liczbę kanałów lub licencji (22 kamery "
                   "wymagają rejestratora co najmniej 24- lub 32-kanałowego), przepustowość wejściową (suma "
                   "bitrate'ów) i obsługę rozdzielczości oraz kodeka nowych kamer; (3) dyski — przy tej samej "
                   "pojemności czas przechowywania nagrań się skróci; (4) wolne adresy IP i długość kabla do nowych "
                   "kamer (do 100 m).",
        "rubryka": {
            "3": "4 kamery z poprawnym rachunkiem (rejestrator i komputer zajmują porty; 3 z uzasadnioną rezerwą) "
                 "+ budżet PoE + min. 1 ograniczenie rejestratora (kanały/licencje, przepustowość, dyski)",
            "2": "4 kamery + budżet PoE albo 4 kamery + ograniczenie rejestratora",
            "1": "4 kamery bez żadnego warunku albo błędna liczba (np. 6 — pominięte porty rejestratora "
                 "i komputera) z trafnymi warunkami",
            "0": "błędna liczba bez warunków",
        },
    },
    {
        "tytul": "H.265 a H.264",
        "obszar": "obraz i nagrywanie",
        "zrodlo": {"kandydat": 18},
        "pytanie": "Jakie są praktyczne zalety i wady kodeka H.265 w porównaniu z H.264 w systemie CCTV?",
        "wzorzec": "Zaleta: przy tej samej jakości przepływność niższa zwykle o ok. 30–50%, więc mniej miejsca "
                   "na dyskach i mniejsze obciążenie sieci. Wady: większe wymagania obliczeniowe przy dekodowaniu "
                   "(podgląd wielu kanałów, starsze klienty), gorsza zgodność (przeglądarki, starsze rejestratory "
                   "i VMS; ONVIF Profile S nie obejmuje H.265 — dopiero Profile T), większa wrażliwość na utratę "
                   "pakietów.",
        "rubryka": {
            "3": "oszczędność z realnym zakresem + min. 2 wady",
            "2": "oszczędność + 1 wada",
            "1": "tylko oszczędność",
            "0": "brak wad lub błąd (np. „H.265 zwiększa bitrate”, „oszczędność 90%”)",
        },
    },
    {
        "tytul": "Strumień główny i pomocniczy",
        "obszar": "obraz i nagrywanie",
        "zrodlo": {"kandydat": 19},
        "pytanie": "Do czego służy strumień pomocniczy (substream) kamery IP CCTV i dlaczego nie nagrywać "
                   "i nie oglądać wszystkiego w strumieniu głównym?",
        "wzorzec": "Strumień główny (wysoka rozdzielczość) — nagrywanie i podgląd jednej kamery. Pomocniczy "
                   "(niska rozdzielczość, mały bitrate) — podgląd wielu kamer w siatce, aplikacje mobilne, zdalny "
                   "dostęp przez wolne łącza, czasem analityka. Oglądanie wielu strumieni głównych przeciąża "
                   "dekodowanie w kliencie i rejestratorze oraz łącze.",
        "rubryka": {
            "3": "zastosowania obu strumieni + uzasadnienie (dekodowanie i łącze)",
            "2": "zastosowania bez pełnego uzasadnienia",
            "1": "częściowo",
            "0": "błędne",
        },
    },
    {
        "tytul": "Klatka kluczowa, FPS, interwał klatki I",
        "obszar": "obraz i nagrywanie",
        "zrodlo": {"autor": "Bracie"},
        "pytanie": "Wyjaśnij, czym w ustawieniach kamery IP CCTV są: klatka kluczowa (I-klatka), liczba klatek na "
                   "sekundę (FPS) i interwał klatki I (I-frame interval, długość GOP). Jak zwiększenie interwału "
                   "klatki I wpływa na bitrate i na pracę z nagraniami?",
        "wzorzec": "Klatka kluczowa (I) — zakodowana w całości, niezależnie od innych klatek; od niej może zacząć "
                   "się dekodowanie. Klatki P (i B) zapisują tylko zmiany względem innych klatek, więc są znacznie "
                   "mniejsze. FPS — liczba klatek obrazu na sekundę (w CCTV zwykle do 25 fps, do nagrań często "
                   "12–15). Interwał klatki I — co ile klatek kodowana jest klatka I (np. 50 przy 25 fps = co 2 s). "
                   "Większy interwał: niższy bitrate (mniej dużych klatek I); skutki uboczne: podgląd na żywo, "
                   "odtwarzanie i przewijanie startują dopiero od klatki I (wolniejszy start, mniej dokładne "
                   "przewijanie), artefakty po utracie pakietów trwają do następnej klatki I. Typowo interwał "
                   "= 1–2 × FPS; kodeki „smart” (H.264+/H.265+) wydłużają go dynamicznie.",
        "rubryka": {
            "3": "trzy poprawne definicje + niższy bitrate + min. 1 skutek uboczny (start podglądu lub "
                 "odtwarzania, przewijanie, artefakty po utracie pakietów)",
            "2": "trzy poprawne definicje bez skutków albo dwie + skutki",
            "1": "jedna poprawna definicja",
            "0": "błędne definicje (np. interwał jako czas między kolejnymi klatkami, 1/FPS; klatka kluczowa "
                 "jako „klatka z ruchem”)",
        },
    },
    {
        "tytul": "Wydłużenie czasu nagrań bez dokładania pamięci",
        "obszar": "obraz i nagrywanie",
        "zrodlo": {"autor": "Bracie"},
        "pytanie": "Rejestrator CCTV ma miejsce na jeden dysk i jest w nim dysk 10 TB. Nie można dołożyć pamięci "
                   "(drugiego dysku, NAS ani chmury). Jak wydłużyć czas przechowywania nagrań? Podaj sposoby "
                   "i krótko uzasadnij każdy.",
        "wzorzec": "(1) nagrywanie na zdarzenie (detekcja ruchu, analityka) zamiast ciągłego albo harmonogram "
                   "(ciągłe w godzinach pracy, na zdarzenie w nocy) — zwykle największa oszczędność; (2) obniżenie "
                   "bitrate (CBR) lub VBR z limitem; (3) mniej klatek na sekundę — przy CBR samo obniżenie FPS nie "
                   "zmniejsza zajętości, trzeba obniżyć też bitrate; (4) kodek H.265 lub tryb smart "
                   "(H.264+/H.265+), dłuższy interwał klatki I; (5) niższa rozdzielczość lub strumień pomocniczy "
                   "dla mniej ważnych kamer; (6) wyłączenie zapisu dźwięku i nagrywania zbędnych kamer.",
        "rubryka": {
            "3": "min. 4 trafne sposoby, w tym nagrywanie na zdarzenie lub harmonogram oraz zmiana kodeka "
                 "lub bitrate",
            "2": "2–3 trafne sposoby",
            "1": "jeden trafny sposób",
            "0": "tylko sposoby wykluczone w treści (dodatkowy dysk, NAS, chmura) lub błędne",
        },
    },
    {
        "tytul": "Brak obrazu z kamery w nocy",
        "obszar": "diagnostyka",
        "zrodlo": {"autor": "Bracie", "z_praktyki": True},
        "pytanie": "Zgłoszono, że jedna z kamer IP CCTV w nocy nie daje obrazu: obraz jest czarny lub prawie "
                   "czarny, a w dzień jest poprawny. Pozostałe kamery tego samego modelu w obiekcie działają "
                   "w nocy bez problemu, a tej kamery nikt nie przestawiał. Jakie są możliwe przyczyny i co po "
                   "kolei sprawdzisz?",
        "wzorzec": "Najpierw ustawienia, bo inne kamery tego modelu działają: tryb dzień/noc lub tryb IR ustawiony "
                   "na ręczny, stały „dzień” albo harmonogram zamiast automatycznego przełączania, więc kamera nie "
                   "przechodzi w tryb nocny i nie włącza oświetlacza IR; moc IR lub Smart IR ustawione na minimum; "
                   "ustawienia ekspozycji (stała krótka migawka, wyłączone lub ograniczone wzmocnienie). "
                   "Sprawdzenie: porównać konfigurację z działającą kamerą tego samego modelu, ustawić "
                   "automatyczne przełączanie dzień/noc i IR (albo przywrócić domyślne ustawienia obrazu). "
                   "Jeśli ustawienia są poprawne — sprzęt: uszkodzony oświetlacz IR (w ciemności diody nie dają "
                   "słabej czerwonej poświaty, widać to też przez aparat telefonu), zacięty filtr IR-cut (brak "
                   "kliknięcia przy przełączaniu trybu), uszkodzony czujnik światła.",
        "rubryka": {
            "3": "ustawienia dzień/noc lub trybu IR (ręczny/dzień zamiast automatycznego, harmonogram) + "
                 "porównanie z działającą kamerą lub sprawdzenie, czy IR świeci + min. 1 trafna przyczyna "
                 "sprzętowa (oświetlacz IR, filtr IR-cut, czujnik światła)",
            "2": "ustawienia dzień/noc lub IR ze sposobem sprawdzenia, bez przyczyn sprzętowych, albo przyczyny "
                 "sprzętowe z diagnostyką, bez ustawień",
            "1": "ogólnie „za mało światła, dołóż oświetlenie” albo tylko restart kamery",
            "0": "przyczyny wykluczone treścią (przestawienie kamery, awaria sieci lub zasilania — w dzień obraz "
                 "jest) albo wymiana kamery bez diagnostyki",
        },
    },
    {
        "tytul": "Słaby obraz nocny po zmianie kierunku kamery",
        "obszar": "diagnostyka",
        "zrodlo": {"autor": "Bracie", "z_praktyki": True},
        "pytanie": "Kamera IP CCTV z oświetlaczem podczerwieni (IR) o zasięgu do 30 m obserwowała wjazd oddalony "
                   "o ok. 15 m. Po zmianie kierunku tak, żeby obejmowała parking oddalony o ok. 60 m, obraz w dzień "
                   "jest dobry, a w nocy ciemny i zaszumiony. Wyjaśnij przyczynę i zaproponuj rozwiązania.",
        "wzorzec": "Scena (ok. 60 m) jest poza zasięgiem oświetlacza IR (30 m), a natężenie światła IR maleje "
                   "z kwadratem odległości, więc obiekty na parkingu nie są doświetlone. Kamera podnosi wzmocnienie "
                   "sygnału, stąd szum (i wyższy bitrate), może też wydłużać czas naświetlania (rozmycie ruchu). "
                   "Bliskie obiekty w kadrze mogą być prześwietlone IR, co dodatkowo przyciemnia tło. Rozwiązania: "
                   "zewnętrzny oświetlacz IR o zasięgu co najmniej 60 m (najlepiej wąskokątny); oświetlenie terenu "
                   "światłem białym, ewentualnie kamera kolorowa w nocy (np. ColorVu, Full Color); kamera z IR "
                   "o większym zasięgu lub z obiektywem dopasowanym do odległości; powrót do poprzedniego kierunku "
                   "i osobna kamera na parking albo montaż bliżej sceny.",
        "rubryka": {
            "3": "przekroczenie zasięgu IR (60 m wobec 30 m) + skutek (ciemny obraz, wzmocnienie i szum) + min. 2 "
                 "rozwiązania (np. zewnętrzny IR, oświetlenie terenu, inna kamera lub miejsce montażu)",
            "2": "przekroczenie zasięgu IR + 1 rozwiązanie",
            "1": "ogólnie „za mało światła” bez powiązania z zasięgiem IR",
            "0": "inne (np. „zwiększ rozdzielczość”, „uszkodzona kamera”)",
        },
    },
    {
        "tytul": "Błąd dysku w rejestratorze",
        "obszar": "diagnostyka",
        "zrodlo": {"autor": "Bracie", "z_praktyki": True},
        "pytanie": "Rejestrator CCTV (NVR) zgłasza błąd dysku twardego. Czy to oznacza, że dysk jest uszkodzony? "
                   "Jakie są możliwe przyczyny i co po kolei sprawdzisz?",
        "wzorzec": "Nie musi. Przyczyny: (1) uszkodzony dysk (błędy S.M.A.R.T., uszkodzone sektory); (2) niestabilne "
                   "zasilanie — zużyty lub za słaby zasilacz rejestratora, napięcie spada pod obciążeniem, np. przy "
                   "rozruchu dysku; (3) luźny lub uszkodzony przewód SATA (danych lub zasilania); (4) dysk "
                   "niezainicjalizowany w rejestratorze albo niezgodny (pojemność powyżej obsługiwanej, model spoza "
                   "listy zgodności); (5) przegrzanie. Kolejność: status dysku, S.M.A.R.T. i dziennik w menu "
                   "rejestratora → test dysku w innym rejestratorze albo w komputerze (odczyt S.M.A.R.T., test "
                   "powierzchni) → jeśli dysk jest sprawny: pomiar miernikiem napięć 12 V i 5 V na złączu zasilania "
                   "dysku pod obciążeniem (odchyłka do ok. ±5%), wymiana przewodów lub zasilacza.",
        "rubryka": {
            "3": "„nie musi” + min. 3 przyczyny, w tym zasilanie + weryfikacja dysku poza rejestratorem lub "
                 "przez S.M.A.R.T.",
            "2": "„nie musi” + 2 przyczyny + sposób sprawdzenia dysku",
            "1": "jedna przyczyna (np. tylko „zainicjalizuj dysk”)",
            "0": "„tak, dysk jest uszkodzony, wymień go” bez diagnostyki",
        },
    },
    {
        "tytul": "Brak połączenia z drugą lokalizacją",
        "obszar": "diagnostyka",
        "zrodlo": {"autor": "Bracie", "z_praktyki": True},
        "pytanie": "Na komputerze operatora skonfigurowałeś aplikację do podglądu kamer CCTV z dwóch lokalizacji. "
                   "Druga lokalizacja jest połączona tunelem VPN między firewallami, a żeby podgląd działał, "
                   "dodałeś na firewallu regułę dla komputera operatora. Następnego dnia podgląd z drugiej "
                   "lokalizacji nie działa, a jej rejestrator i kamery nie odpowiadają na ping z komputera "
                   "operatora, choć na miejscu działają i nagrywają. Co mogło się stać i jak to sprawdzisz?",
        "wzorzec": "Najbardziej prawdopodobne: zmiana na firewallu była tylko w konfiguracji bieżącej i nie została "
                   "zapisana; po restarcie firewalla (zanik zasilania, aktualizacja, restart planowy) reguła "
                   "zniknęła i ruch z komputera do drugiej lokalizacji jest blokowany. Inne przyczyny: tunel VPN "
                   "nie zestawił się po restarcie albo po zmianie publicznego IP łącza; komputer operatora dostał "
                   "z DHCP inny adres, a reguła dotyczyła konkretnego IP; awaria łącza internetowego w drugiej "
                   "lokalizacji. Sprawdzenie: czas pracy (uptime) i dziennik firewalla, czy reguła jest "
                   "w konfiguracji; status tunelu VPN; adres IP komputera (ipconfig) a adres w regule; tracert do "
                   "rejestratora (gdzie ginie ruch). Naprawa: przywrócić regułę i zapisać konfigurację, rezerwacja "
                   "DHCP lub stały adres dla komputera operatora.",
        "rubryka": {
            "3": "utrata niezapisanej zmiany po restarcie firewalla + min. 1 inna trafna przyczyna (VPN, DHCP, "
                 "łącze) + konkretna diagnostyka (uptime lub dziennik firewalla, status VPN, tracert)",
            "2": "utrata zmiany bez diagnostyki albo min. 2 trafne przyczyny (VPN, DHCP, łącze) z diagnostyką, "
                 "bez utraty zmiany",
            "1": "ogólnie „problem z siecią” bez konkretów",
            "0": "przyczyny wykluczone treścią (awaria kamer lub rejestratora) albo tylko błąd aplikacji",
        },
    },
    {
        "tytul": "Starszy rejestrator łączy się z nieznanymi adresami",
        "obszar": "sieć i bezpieczeństwo",
        "zrodlo": {"autor": "Bracie", "z_praktyki": True},
        "pytanie": "Podłączyłeś do sieci starszy rejestrator CCTV z kilkuletnim, nieaktualizowanym firmware. "
                   "Zauważasz, że rejestrator sam zmienia adres IP, a w dzienniku firewalla widać, że łączy się "
                   "z wieloma nieznanymi adresami w internecie. Jakie mogą być przyczyny i co zrobisz, żeby to "
                   "naprawić?",
        "wzorzec": "Zwykłe przyczyny: włączony DHCP (zmiana IP); usługi producenta — chmura P2P, NTP, DDNS, UPnP, "
                   "wysyłka e-mail. Niepożądana: infekcja botnetem (Mirai i odmiany, np. Moobot) — starsze "
                   "rejestratory z domyślnym hasłem, otwartym telnetem (23/2323) lub znaną podatnością; objaw: "
                   "połączenia z wieloma losowymi adresami (skanowanie) i z serwerem sterującym (C&C). Działania: "
                   "odciąć rejestrator od internetu; sprawdzić i wyłączyć zbędne usługi w menu, ustawić statyczny "
                   "IP; potwierdzić infekcję (przechwycenie ruchu: kopia portu + Wireshark lub dziennik firewalla; "
                   "skan portów nmap — otwarty telnet to sygnał alarmowy); usunąć: restart usuwa Mirai z pamięci "
                   "RAM, ale bez usunięcia przyczyny urządzenie zostaje ponownie zainfekowane w kilka minut, więc "
                   "reset do ustawień fabrycznych, najnowszy firmware z oficjalnej strony producenta, nowe silne "
                   "hasła, wyłączony telnet i SSH, brak przekierowań portów; zapobiec: VLAN bez dostępu do "
                   "internetu. Gdy producent nie wydaje już aktualizacji — wymiana urządzenia.",
        "rubryka": {
            "3": "infekcja botnetem z mechanizmem (domyślne hasło, telnet lub podatność) + izolacja + usunięcie "
                 "(reset, firmware, hasła) + blokada internetu, a także rozważenie zwykłych usług lub DHCP",
            "2": "infekcja + część działań (np. firmware i hasła) bez izolacji lub bez sprawdzenia usług producenta",
            "1": "ogólnie „wirus/atak” bez konkretnych działań albo tylko DHCP i usługi bez rozważenia infekcji",
            "0": "„normalne zachowanie, nic nie robić” lub błędne",
        },
    },
    {
        "tytul": "Synchronizacja czasu",
        "obszar": "sieć i bezpieczeństwo",
        "zrodlo": {"kandydat": 22},
        "pytanie": "W systemie CCTV czas na kamerach IP różni się o kilka minut od czasu na rejestratorze. Jakie są "
                   "konsekwencje i jak to poprawnie rozwiązać?",
        "wzorzec": "Konsekwencje: niespójne znaczniki czasu nagrań i zdarzeń (problem dowodowy i przy odtwarzaniu "
                   "wielu kamer), błędna korelacja z logami innych systemów (kontrola dostępu, alarm), odrzucanie "
                   "uwierzytelnienia ONVIF (WS-Security), gdy różnica przekroczy tolerancję urządzenia, "
                   "harmonogramy działające o złej porze. Rozwiązanie: jedno źródło czasu dla wszystkich urządzeń "
                   "— serwer NTP (lokalny lub rejestrator jako serwer NTP dla kamer; rejestrator może też sam "
                   "ustawiać czas kamer, ale wtedy sam musi brać czas z NTP), poprawna strefa czasowa i czas letni.",
        "rubryka": {
            "3": "min. 2 konsekwencje (w tym dowodowa lub ONVIF) + NTP ze wspólnym źródłem",
            "2": "1 konsekwencja + NTP",
            "1": "tylko „ustawić czas ręcznie”",
            "0": "inne",
        },
    },
    {
        "tytul": "VLAN dla kamer",
        "obszar": "sieć i bezpieczeństwo",
        "zrodlo": {"kandydat": 23},
        "pytanie": "Dlaczego kamery IP systemu CCTV warto umieścić w osobnym VLAN-ie i jakie reguły ruchu ustawić "
                   "między VLAN-em kamer a resztą sieci?",
        "wzorzec": "Powody: izolacja (kamery to częsty cel ataków i mają słabe zabezpieczenia), ograniczenie domeny "
                   "rozgłoszeniowej, łatwiejsze QoS i diagnostyka. Reguły: rejestrator/VMS → kamery dozwolone "
                   "(RTSP 554, HTTP/HTTPS, ONVIF); kamery → internet zablokowane; kamery → NTP (i ewentualnie serwer "
                   "aktualizacji) dozwolone; stacje operatorów → tylko rejestrator/VMS, nie bezpośrednio kamery; "
                   "domyślnie wszystko inne zablokowane.",
        "rubryka": {
            "3": "min. 2 powody + reguły z blokadą internetu dla kamer i dostępem przez rejestrator",
            "2": "powody + niepełne reguły",
            "1": "sam VLAN bez reguł",
            "0": "błędne",
        },
    },
    {
        "tytul": "Zdalny dostęp do rejestratora",
        "obszar": "sieć i bezpieczeństwo",
        "zrodlo": {"kandydat": 25},
        "pytanie": "Klient chce oglądać obraz z kamer systemu CCTV na telefonie i proponuje przekierowanie portów "
                   "rejestratora na routerze. Jakie są zagrożenia i jakie bezpieczniejsze rozwiązanie "
                   "zaproponować?",
        "wzorzec": "Zagrożenia: wystawienie interfejsu rejestratora do internetu (skanowanie, brute force haseł, "
                   "znane podatności — np. CVE-2021-36260 w Hikvision, umożliwiająca wykonanie poleceń bez "
                   "uwierzytelnienia), przejęcie urządzenia jako punktu wejścia do sieci lub do botnetu. "
                   "Bezpieczniej: VPN (np. WireGuard, OpenVPN) do sieci lokalnej, dostęp tylko po zestawieniu "
                   "tunelu; ewentualnie chmura P2P producenta (wygodna, ale zależność od zewnętrznej usługi). "
                   "Dodatkowo: aktualny firmware, silne hasła, osobne konta.",
        "rubryka": {
            "3": "min. 2 zagrożenia (w tym podatności) + VPN",
            "2": "zagrożenia ogólnie + VPN albo min. 2 zagrożenia + tylko chmura P2P",
            "1": "tylko „silne hasło”",
            "0": "„przekierowanie jest bezpieczne”",
        },
    },
    {
        "tytul": "Okres przechowywania nagrań pracowników",
        "obszar": "prawo",
        "zrodlo": {"kandydat": 26, "stan_prawny": "2026-11-25"},
        "pytanie": "Jak długo pracodawca w Polsce może przechowywać nagrania z monitoringu wizyjnego w zakładzie "
                   "pracy według Kodeksu pracy i kiedy ten okres może się wydłużyć?",
        "wzorzec": "Nie dłużej niż 3 miesiące od dnia nagrania (art. 22² § 3 Kodeksu pracy). Gdy nagranie stanowi "
                   "dowód w postępowaniu prowadzonym na podstawie prawa (lub pracodawca powziął wiadomość, że może "
                   "nim być), termin przedłuża się do prawomocnego zakończenia postępowania (§ 4). Po upływie tych "
                   "okresów nagrania zawierające dane osobowe podlegają zniszczeniu, o ile przepisy odrębne nie "
                   "stanowią inaczej (§ 5).",
        "rubryka": {
            "3": "3 miesiące + wyjątek dowodowy",
            "2": "3 miesiące bez wyjątku",
            "1": "inny okres z wyjątkiem dowodowym",
            "0": "błędne",
        },
    },
]


def zadania():
    for nr, p in enumerate(PYTANIA, 1):
        yield {
            "id": f"K5-{nr:02d}", "kategoria": "K5", "podkategoria": p["obszar"], "tytul": p["tytul"],
            "prompt": p["pytanie"],
            "ocena": {"typ": "ekspercka", "skala": [0, 1, 2, 3], "wzorzec": p["wzorzec"], "rubryka": p["rubryka"],
                      "zasady": ZASADY},
            "zrodlo": p["zrodlo"],
        }


def opis_zrodla(z):
    if "kandydat" in z:
        return f"kandydat {z['kandydat']} z `data/e2/k5_kandydaci.md`"
    return "Bracie, z praktyki" if z.get("z_praktyki") else "Bracie"


def markdown(lista):
    linie = [
        "# K5: pytania dziedzinowe CCTV i sieci — zestaw do testów",
        "",
        f"Wersja: {WERSJA}. Plik generowany przez `benchmark/e2_zadania_k5.py` — nie edytować ręcznie, "
        "zmiany tylko w skrypcie (potem `python benchmark/e2_zadania_k5.py`).",
        "",
        f"{len(lista)} pytań: {sum('kandydat' in z['zrodlo'] for z in lista)} z listy kandydatów, "
        f"{sum('kandydat' not in z['zrodlo'] for z in lista)} napisanych przez Bracie "
        f"(w tym {sum(bool(z['zrodlo'].get('z_praktyki')) for z in lista)} wprost z jego pracy: zgłoszenia, "
        "naprawy, rozbudowa systemu). "
        "Ocena: ślepa, 0–3 według rubryki.",
        "",
        "Obszary: " + ", ".join(f"{o} {sum(z['podkategoria'] == o for z in lista)}"
                                for o in dict.fromkeys(z["podkategoria"] for z in lista)) + ".",
        "",
        "## Zasady oceny (wspólne)",
        "",
        *[f"- {z}" for z in ZASADY],
        "- Wzorce i rubryki są zamrożone przed przebiegiem: `e2_jakosc.py` zapisuje SHA-1 definicji zadania "
        "(treść + ocena), więc zmiana po przebiegu jest wykrywana.",
        "",
    ]
    for z in lista:
        o = z["ocena"]
        linie += [
            "---", "",
            f"## {z['id']}. {z['tytul']}",
            f"*Obszar: {z['podkategoria']}. Źródło: {opis_zrodla(z['zrodlo'])}.*", "",
            f"**Pytanie:** {z['prompt']}", "",
            f"**Wzorzec:** {o['wzorzec']}", "",
            "**Rubryka:** " + "; ".join(f"{k} = {o['rubryka'][k]}" for k in ("3", "2", "1", "0")) + ".", "",
        ]
    return "\n".join(linie)


def main():
    lista = list(zadania())
    WYJSCIE_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with open(WYJSCIE_JSONL, "w", encoding="utf-8") as f:
        for z in lista:
            f.write(json.dumps(z, ensure_ascii=False) + "\n")
    WYJSCIE_MD.write_text(markdown(lista), encoding="utf-8")
    for z in lista:
        print(f"{z['id']}: {z['tytul']} ({z['podkategoria']}, {len(z['prompt'])} znaków)")
    print(f"Zapisano {len(lista)} zadań: {WYJSCIE_JSONL}\nOpis: {WYJSCIE_MD}")


if __name__ == "__main__":
    main()
