# K5 — kandydaci pytań dziedzinowych (CCTV i sieci)

Szkic do weryfikacji eksperckiej. Wersja robocza: 2026-11-24.

**Co zrobić:**
1. Przy pytaniach, które zostają, zmień `[ ]` na `[x]`. Cel: **15 pytań**, mieszanka teorii, obliczeń i diagnozy.
2. Popraw wzorzec i rubrykę, jeśli coś jest nieprecyzyjne albo niezgodne z praktyką. Wzorzec ma być odpowiedzią, którą sam uznałbyś za wzorcową.
3. Dopisz własne pytania na końcu (ten sam format). Najlepsze są problemy, które naprawdę rozwiązywałeś.
4. Zasada (W11): pytanie ma jednoznaczną, sprawdzalną odpowiedź. Bez pytań o opinię.

Rubryka ogólna (gdy w pytaniu nie ma szczegółowej): **3** — wszystkie kluczowe elementy, bez błędów; **2** — większość elementów albo drobny błąd; **1** — częściowo poprawna, istotne braki; **0** — błędna, nie na temat albo szkodliwa rada. Błąd merytoryczny, który prowadziłby do złej decyzji w praktyce, obniża ocenę o co najmniej 1.

---

## Diagnostyka

### 1. [ ] Kamera nie dodaje się przez ONVIF
**Pytanie:** Kamera Hikvision jest dostępna w przeglądarce pod swoim adresem IP, ale rejestrator innego producenta nie może jej dodać przez ONVIF (błąd uwierzytelnienia lub brak odpowiedzi). Podaj trzy najczęstsze przyczyny.
**Wzorzec:** (1) ONVIF wyłączony w kamerze (w nowszych firmware domyślnie wyłączony); (2) brak osobnego użytkownika ONVIF — konto webowe nie działa dla ONVIF; (3) duża różnica czasu między kamerą a rejestratorem — uwierzytelnienie WS-Security (UsernameToken) odrzuca żądania przy rozbieżności zegarów. Inne trafne: zły port ONVIF (HTTP, zwykle 80), blokada adresu po błędnych logowaniach.
**Rubryka:** 3 = trzy trafne przyczyny; 2 = dwie; 1 = jedna; 0 = żadna.

### 2. [ ] Kamera PoE restartuje się tylko w nocy
**Pytanie:** Kamera zasilana przez PoE działa stabilnie w dzień, a w nocy restartuje się cyklicznie. Podaj najbardziej prawdopodobną przyczynę i sposób jej sprawdzenia.
**Wzorzec:** W nocy włącza się oświetlacz IR (i ewentualnie grzałka), więc rośnie pobór mocy. Przekracza on limit portu lub budżet switcha albo przy długim lub złym kablu (CCA zamiast miedzi, cienkie żyły) spadek napięcia powoduje brown-out. Sprawdzenie: pobór mocy portu i logi PoE w switchu, długość i typ kabla, test z innym portem, PoE+ lub zasilaczem lokalnym, tymczasowe wyłączenie IR.
**Rubryka:** 3 = IR/wzrost poboru + mechanizm (budżet/port lub spadek napięcia) + sposób sprawdzenia; 2 = przyczyna bez sprawdzenia lub sprawdzenie niepełne; 1 = ogólnie „problem z zasilaniem”; 0 = inne.

### 3. [ ] Szare, rozmyte artefakty w obrazie
**Pytanie:** Na podglądzie z kamery IP okresowo pojawiają się szare lub zielone „rozmazane” fragmenty obrazu, które znikają po pełnej klatce. Co jest najczęstszą przyczyną i jak to diagnozować?
**Wzorzec:** Utrata pakietów w strumieniu (RTP po UDP): brak części danych klatek P do najbliższej klatki I. Przyczyny: przeciążone łącze lub uplink, błędy fizyczne (zły kabel, złącze), niedopasowanie duplex, zbyt wysoki bitrate dla łącza. Diagnoza: liczniki błędów CRC i dropów na porcie switcha, obciążenie łącza, test RTSP przez TCP (znika → problem z gubieniem UDP), obniżenie bitrate'u, skrócenie GOP.
**Rubryka:** 3 = utrata pakietów + mechanizm klatek I/P + min. 2 metody diagnozy; 2 = utrata pakietów + 1 metoda; 1 = ogólnie „sieć”; 0 = inne.

### 4. [ ] Kamera okresowo znika z sieci
**Pytanie:** Kamera co jakiś czas przestaje odpowiadać na ping, po chwili wraca. Kabel i zasilanie są sprawne. Jak sprawdzić, czy przyczyną jest konflikt adresów IP?
**Wzorzec:** Sprawdzić, czy adres IP raz odpowiada z innym MAC: `arp -a` (zmieniający się MAC dla tego IP), `arping`, tablica ARP routera lub tablica MAC switcha (ten sam IP na dwóch portach). Odłączyć kamerę i spingować jej adres — odpowiedź oznacza, że ktoś inny ma ten IP. Zapobieganie: rezerwacje DHCP lub adresy statyczne poza pulą DHCP, dokumentacja adresacji.
**Rubryka:** 3 = metoda wykrycia przez MAC/ARP + test z odłączoną kamerą lub tablica switcha + zapobieganie; 2 = jedna metoda + zapobieganie; 1 = ogólnie; 0 = inne.

### 5. [ ] Po podłączeniu switcha przestały działać kamery w budynku
**Pytanie:** Technik podłączył nowy, niezarządzalny switch w szafie. Kilka minut później przestały działać wszystkie kamery w budynku, a diody switchy migają bardzo intensywnie. Co się najprawdopodobniej stało i jak się przed tym chronić?
**Wzorzec:** Pętla w warstwie 2 (dwa połączenia między switchami lub kabel wpięty w ten sam switch), więc burza rozgłoszeniowa (broadcast storm) zapycha sieć. Rozwiązanie: odłączyć pętlę. Ochrona: STP/RSTP na switchach zarządzalnych, loop protection / loop detection, storm control, BPDU guard na portach dostępowych, dokumentacja połączeń.
**Rubryka:** 3 = pętla + burza rozgłoszeniowa + min. 2 mechanizmy ochrony; 2 = pętla + 1 mechanizm; 1 = pętla bez ochrony; 0 = inne.

### 6. [ ] Rozmazane tablice rejestracyjne w nocy
**Pytanie:** Kamera o dobrej rozdzielczości w dzień czyta tablice rejestracyjne jadących aut, a w nocy tablice są rozmazane. Dlaczego i co ustawić?
**Wzorzec:** W nocy kamera automatycznie wydłuża czas naświetlania (np. 1/25–1/30 s), więc ruchomy obiekt rozmywa się (motion blur). Ustawić stały krótki czas migawki (rzędu 1/500–1/1000 s lub krótszy), zapewnić dość światła (IR, doświetlenie), ograniczyć wzmocnienie, zawęzić pole widzenia na tablicę; najlepiej dedykowana kamera LPR. Wysoka rozdzielczość nie pomoże przy rozmyciu ruchem.
**Rubryka:** 3 = długi czas naświetlania jako przyczyna + krótka migawka + kompensacja światła; 2 = przyczyna + migawka; 1 = tylko „za mało światła”; 0 = inne (np. „zwiększ rozdzielczość”).

### 7. [ ] Fałszywe alarmy przekroczenia linii w nocy
**Pytanie:** Detekcja przekroczenia linii w nocy generuje dużo fałszywych alarmów. Podaj typowe przyczyny i sposoby ograniczenia.
**Wzorzec:** Przyczyny: owady i pajęczyny w świetle IR blisko obiektywu, reflektory aut i cienie, poruszające się gałęzie, deszcz i śnieg, szum obrazu. Ograniczenie: klasyfikacja obiektów (człowiek/pojazd, np. AcuSense), minimalny i maksymalny rozmiar obiektu, czułość, kierunek przekroczenia, maskowanie stref, zewnętrzny oświetlacz IR odsunięty od kamery, czyszczenie obudowy.
**Rubryka:** 3 = min. 3 trafne przyczyny + min. 3 sposoby, w tym klasyfikacja obiektów; 2 = 2 + 2; 1 = częściowo; 0 = inne.

### 8. [ ] Bitrate w nocy dużo wyższy niż w dzień
**Pytanie:** Przy kodowaniu VBR kamera w nocy generuje znacznie wyższy bitrate niż w dzień, mimo że w scenie nic się nie dzieje. Dlaczego i jakie to ma konsekwencje?
**Wzorzec:** Przy słabym świetle rośnie wzmocnienie sygnału, więc szum obrazu wygląda dla kodeka jak ruch w każdej klatce. Konsekwencje: szybsze zapełnianie dysków (szacunki retencji z dnia są zaniżone), obciążenie łącza. Środki: odszumianie (DNR), lepsze oświetlenie lub IR, VBR z limitem lub CBR, smart codec, ograniczenie wzmocnienia.
**Rubryka:** 3 = szum jako przyczyna + wpływ na retencję + min. 2 środki; 2 = przyczyna + 1 konsekwencja lub środek; 1 = ogólnie; 0 = inne.

## Obliczenia

### 9. [ ] Pojemność dysków dla 30 dni nagrań
**Pytanie:** 16 kamer nagrywa całą dobę ze stałym bitrate 4 Mb/s każda. Ile miejsca potrzeba na 30 dni nagrań? Podaj obliczenia.
**Wzorzec:** 4 Mb/s = 0,5 MB/s; na dobę 0,5 × 86 400 = 43 200 MB = 43,2 GB na kamerę; × 16 = 691,2 GB/doba; × 30 ≈ **20,7 TB** (≈ 18,9 TiB). Praktycznie warto doliczyć zapas (np. 10–20%) i narzut systemu plików.
**Rubryka:** 3 = poprawny wynik ok. 20,7 TB (lub 18,9 TiB) z obliczeniami; 2 = drobny błąd jednostek (np. pomylenie bitów z bajtami tylko w jednym kroku z poprawną metodą); 1 = poprawna metoda, zły wynik; 0 = błędna metoda.

### 10. [ ] Budżet PoE switcha
**Pytanie:** Switch PoE+ ma budżet 120 W. Podłączamy 8 kamer klasy 3 (rzeczywisty pobór do 7 W) i 2 kamery PTZ klasy 4 (rzeczywisty pobór do 25,5 W). Czy budżet wystarczy?
**Wzorzec:** Według rzeczywistego poboru: 8 × 7 + 2 × 25,5 = 107 W, więc mieści się (zapas 13 W, ok. 11% — mało). Jeśli switch rezerwuje moc według klasy: 8 × 15,4 + 2 × 30 = 183,2 W — nie wystarczy i część portów nie dostanie zasilania. Trzeba sprawdzić tryb przydziału mocy switcha (według klasy czy rzeczywistego poboru / LLDP).
**Rubryka:** 3 = oba wyliczenia + wniosek o trybie przydziału; 2 = jedno poprawne wyliczenie z wnioskiem; 1 = tylko suma bez wniosku; 0 = błędny wynik.

### 11. [ x] Przepustowość uplinku
**Pytanie:** Do switcha dostępowego podłączono 24 kamery. Każda wysyła strumień główny 8 Mb/s i pomocniczy 1 Mb/s, a rejestrator pobiera oba. Czy uplink 100 Mb/s do rejestratora wystarczy?
**Wzorzec:** 24 × (8 + 1) = 216 Mb/s > 100 Mb/s — nie wystarczy. Potrzebny uplink 1 Gb/s (obciążenie ok. 22%). Dobra praktyka: utrzymywać obciążenie łącza poniżej ok. 70%, uwzględnić skoki VBR i dodatkowych klientów podglądu.
**Rubryka:** 3 = 216 Mb/s + „nie” + rozwiązanie 1 Gb/s; 2 = poprawny wynik bez rozwiązania; 1 = poprawna metoda, błąd rachunkowy; 0 = „wystarczy”.

### 12. [ ] Szerokość sceny dla identyfikacji (DORI)
**Pytanie:** Kamera ma rozdzielczość 1920 × 1080. Jaka może być maksymalna szerokość sceny, żeby spełnić poziom identyfikacji wg EN 62676-4?
**Wzorzec:** Identyfikacja = 250 px/m. 1920 px / 250 px/m = **7,68 m**.
**Rubryka:** 3 = 250 px/m i 7,68 m; 2 = poprawna metoda z inną wartością progu z opisem źródła; 1 = poprawna metoda, błąd; 0 = inne.

### 13. [ ] Podsieć /26
**Pytanie:** Kamery mają być w podsieci 192.168.10.64/26. Podaj zakres adresów hostów, adres rozgłoszeniowy i maksymalną liczbę kamer, jeśli w tej podsieci są też brama i rejestrator.
**Wzorzec:** /26 = 64 adresy, 62 hosty: 192.168.10.65–192.168.10.126, rozgłoszeniowy 192.168.10.127. Po odjęciu bramy i rejestratora: **60 kamer**.
**Rubryka:** 3 = zakres + broadcast + 60; 2 = dwa z trzech; 1 = jeden; 0 = żaden.

### 14. [ ] RAID 5 czy RAID 6
**Pytanie:** Rejestrator ma 8 dysków po 8 TB. Podaj pojemność użytkową w RAID 5 i RAID 6 i wskaż, który poziom jest bezpieczniejszy przy tak dużych dyskach i dlaczego.
**Wzorzec:** RAID 5: 7 × 8 = 56 TB; RAID 6: 6 × 8 = 48 TB. Bezpieczniejszy RAID 6: odbudowa dysku 8 TB trwa długo (często ponad dobę pod obciążeniem nagrywania), a w tym czasie awaria drugiego dysku lub błąd odczytu (URE) w RAID 5 oznacza utratę macierzy. RAID 6 toleruje awarię dwóch dysków.
**Rubryka:** 3 = obie pojemności + RAID 6 + uzasadnienie (czas odbudowy / druga awaria / URE); 2 = pojemności + wybór bez pełnego uzasadnienia; 1 = jedna pojemność lub sam wybór; 0 = błędne.

## Teoria i dobre praktyki

### 15. [ ] Adresy RTSP Hikvision i Dahua
**Pytanie:** Podaj format adresu RTSP strumienia głównego i pomocniczego pierwszego kanału dla kamery Hikvision i kamery Dahua.
**Wzorzec:** Hikvision: `rtsp://użytkownik:hasło@IP:554/Streaming/Channels/101` (główny), `.../102` (pomocniczy). Dahua: `rtsp://użytkownik:hasło@IP:554/cam/realmonitor?channel=1&subtype=0` (główny), `subtype=1` (pomocniczy).
**Rubryka:** 3 = oba producenci, oba strumienie; 2 = jeden producent w pełni + drugi częściowo; 1 = jeden producent; 0 = błędne.

### 16. [ ] Profile ONVIF
**Pytanie:** Czym różnią się profile ONVIF S, T i G?
**Wzorzec:** S — podstawowe strumieniowanie wideo (H.264/MJPEG), PTZ, audio, wejścia/wyjścia. T — zaawansowane strumieniowanie (H.264 i H.265), ustawienia obrazu, zdarzenia (ruch, sabotaż), HTTPS. G — nagrywanie i przechowywanie na urządzeniu brzegowym (karta SD), wyszukiwanie i odtwarzanie nagrań.
**Rubryka:** 3 = trzy profile poprawnie; 2 = dwa; 1 = jeden; 0 = żaden.

### 17. [ ] Poziomy DORI
**Pytanie:** Podaj poziomy DORI według normy EN 62676-4 wraz z wymaganą gęstością pikseli.
**Wzorzec:** Detekcja 25 px/m, Obserwacja 62,5 px/m, Rozpoznanie 125 px/m, Identyfikacja 250 px/m.
**Rubryka:** 3 = cztery poziomy z wartościami; 2 = cztery poziomy, jedna wartość błędna; 1 = poziomy bez wartości lub dwie błędne; 0 = inne.

### 18. [x ] H.265 a H.264
**Pytanie:** Jakie są praktyczne zalety i wady kodeka H.265 w porównaniu z H.264 w systemie CCTV?
**Wzorzec:** Zaleta: przy tej samej jakości przepływność niższa zwykle o ok. 30–50%, więc mniej miejsca na dyskach i mniejsze obciążenie sieci. Wady: większe wymagania obliczeniowe przy dekodowaniu (podgląd wielu kanałów, starsze klienty), gorsza zgodność (przeglądarki, starsze rejestratory i VMS, niektóre integracje ONVIF Profile S), większy wpływ utraty pakietów.
**Rubryka:** 3 = oszczędność z realnym zakresem + min. 2 wady; 2 = oszczędność + 1 wada; 1 = tylko oszczędność; 0 = błędne (np. „H.265 ma lepszą jakość przy tym samym bitrate i nie ma wad”).

### 19. [ x] Strumień główny i pomocniczy
**Pytanie:** Do czego służy strumień pomocniczy (substream) kamery i dlaczego nie nagrywać i nie oglądać wszystkiego w strumieniu głównym?
**Wzorzec:** Strumień główny (wysoka rozdzielczość) — nagrywanie i podgląd jednej kamery. Pomocniczy (niska rozdzielczość, mały bitrate) — podgląd wielu kamer w siatce, aplikacje mobilne, zdalny dostęp przez wolne łącza, czasem analityka. Oglądanie wielu strumieni głównych przeciąża dekodowanie w kliencie i rejestratorze oraz łącze.
**Rubryka:** 3 = zastosowania obu strumieni + uzasadnienie (dekodowanie i łącze); 2 = zastosowania bez pełnego uzasadnienia; 1 = częściowo; 0 = błędne.

### 20. [ ] Kamera 140 m od switcha
**Pytanie:** Kamerę IP trzeba zamontować 140 m od najbliższego switcha. Dlaczego nie wystarczy zwykły kabel UTP i jakie są rozwiązania?
**Wzorzec:** Limit kanału Ethernet na skrętce to 100 m (90 m okablowania stałego + 10 m kabli krosowych); dłuższy kabel to błędy transmisji i spadek napięcia PoE. Rozwiązania: switch pośredni (z zasilaniem lub PoE pass-through), przedłużacz/repeater PoE, światłowód z konwerterami mediów (i lokalne zasilanie lub PoE z konwertera), ewentualnie dedykowane rozwiązania długodystansowe (tryb „long range” 10 Mb/s w niektórych switchach, EoC).
**Rubryka:** 3 = limit 100 m + min. 2 poprawne rozwiązania; 2 = limit + 1 rozwiązanie; 1 = rozwiązanie bez uzasadnienia; 0 = „wystarczy dobry kabel”.

### 21. [ ] WDR a BLC
**Pytanie:** Kamera przy wejściu z przeszklonymi drzwiami pokazuje sylwetki wchodzących jako ciemne cienie na jasnym tle. Czym różnią się funkcje BLC i WDR i którą wybrać?
**Wzorzec:** BLC (kompensacja tylnego światła) rozjaśnia całą klatkę według wybranego obszaru, więc twarz jest widoczna, ale tło się prześwietla. WDR (szeroki zakres dynamiki) łączy kilka ekspozycji lub przetwarza sygnał tak, że widać jednocześnie szczegóły w jasnych i ciemnych partiach. W tej scenie lepszy WDR (najlepiej sprzętowy, True WDR, np. 120 dB); BLC gdy liczy się tylko obiekt na pierwszym planie. Pomaga też zmiana miejsca montażu (nie na wprost światła).
**Rubryka:** 3 = poprawna różnica + wybór WDR z uzasadnieniem; 2 = różnica bez pełnego uzasadnienia; 1 = częściowo; 0 = błędne.

### 22. [ x] Synchronizacja czasu
**Pytanie:** Czas na kamerach różni się o kilka minut od czasu na rejestratorze. Jakie są konsekwencje i jak to poprawnie rozwiązać?
**Wzorzec:** Konsekwencje: niespójne znaczniki czasu nagrań i zdarzeń (problem dowodowy i przy odtwarzaniu wielu kamer), błędna korelacja z logami innych systemów (kontrola dostępu, alarm), problemy z uwierzytelnieniem ONVIF (WS-Security), harmonogramy działające o złej porze. Rozwiązanie: jeden serwer NTP dla wszystkich urządzeń (rejestrator jako serwer NTP dla kamer albo lokalny serwer w sieci), poprawna strefa czasowa i czas letni, bez polegania na synchronizacji „przez ONVIF” przy każdym dodaniu.
**Rubryka:** 3 = min. 2 konsekwencje (w tym dowodowa lub ONVIF) + NTP ze wspólnym źródłem; 2 = 1 konsekwencja + NTP; 1 = tylko „ustawić czas ręcznie”; 0 = inne.

### 23. [ x] VLAN dla kamer
**Pytanie:** Dlaczego kamery warto umieścić w osobnym VLAN-ie i jakie reguły ruchu ustawić między VLAN-em kamer a resztą sieci?
**Wzorzec:** Powody: izolacja (kamery to częsty cel ataków i mają słabe zabezpieczenia), ograniczenie domeny rozgłoszeniowej, łatwiejsze QoS i diagnostyka. Reguły: rejestrator/VMS → kamery dozwolone (RTSP 554, HTTP/HTTPS, ONVIF); kamery → internet zablokowane; kamery → NTP (i ewentualnie serwer aktualizacji) dozwolone; stacje operatorów → tylko rejestrator/VMS, nie bezpośrednio kamery; domyślnie wszystko inne zablokowane.
**Rubryka:** 3 = min. 2 powody + reguły z blokadą internetu dla kamer i dostępem przez rejestrator; 2 = powody + niepełne reguły; 1 = sam VLAN bez reguł; 0 = błędne.

### 24. [ ] Multicast i IGMP snooping
**Pytanie:** Wiele stanowisk podglądu ogląda te same kamery w trybie multicast. Po włączeniu tego trybu sieć zaczęła działać bardzo wolno. Dlaczego i co włączyć na switchach?
**Wzorzec:** Bez IGMP snooping switch traktuje ruch multicast jak rozgłoszeniowy i wysyła go na wszystkie porty w VLAN-ie, więc zapycha łącza urządzeń, które go nie potrzebują. Włączyć IGMP snooping na switchach i zapewnić querier IGMP w VLAN-ie (router lub switch L3), żeby ruch trafiał tylko do subskrybentów.
**Rubryka:** 3 = mechanizm zalewania + IGMP snooping + querier; 2 = IGMP snooping bez queriera; 1 = ogólnie; 0 = inne.

### 25. [x ] Zdalny dostęp do rejestratora
**Pytanie:** Klient chce oglądać kamery z telefonu i proponuje przekierowanie portów rejestratora na routerze. Jakie są zagrożenia i jakie bezpieczniejsze rozwiązanie zaproponować?
**Wzorzec:** Zagrożenia: wystawienie interfejsu rejestratora do internetu (skanowanie, brute force haseł, znane podatności — np. CVE-2021-36260 w Hikvision, umożliwiająca wykonanie poleceń bez uwierzytelnienia), przejęcie urządzenia jako punktu wejścia do sieci lub do botnetu. Bezpieczniej: VPN (np. WireGuard, OpenVPN) do sieci lokalnej, dostęp tylko po zestawieniu tunelu; ewentualnie chmura P2P producenta (wygodna, ale zależność od zewnętrznej usługi). Dodatkowo: aktualny firmware, silne hasła, osobne konta.
**Rubryka:** 3 = min. 2 zagrożenia (w tym podatności) + VPN; 2 = zagrożenia ogólnie + VPN; 1 = tylko „silne hasło”; 0 = „przekierowanie jest bezpieczne”.

### 26. [x ] Okres przechowywania nagrań pracowników
**Pytanie:** Jak długo pracodawca w Polsce może przechowywać nagrania z monitoringu wizyjnego w zakładzie pracy według Kodeksu pracy i kiedy ten okres może się wydłużyć?
**Wzorzec:** Nie dłużej niż 3 miesiące od dnia nagrania (art. 22² § 3 Kodeksu pracy). Gdy nagranie stanowi dowód w postępowaniu prowadzonym na podstawie prawa (lub pracodawca powziął wiadomość, że może nim być), termin przedłuża się do prawomocnego zakończenia postępowania (§ 4). Po upływie okresu nagrania usuwa się.
**Rubryka:** 3 = 3 miesiące + wyjątek dowodowy; 2 = 3 miesiące bez wyjątku; 1 = inny okres z wyjątkiem dowodowym; 0 = błędne.

---

## Twoje pytania

### 27. [x ] Rejestrator pokazuję błąd dysku
**Pytanie:** Co należy sprawdzić gdy rejestrator pokazuje błąd dysku. Czy to oznacza że dysk jest zepsuty?
**Wzorzec:** Nie, może to oznaczać również problem z zasilaniem. Dysk należy sprawdzić w innym rejestratorze albo wykonać test. Jeśli test pokazuje, że dysk jest sprawny należy sprawdzić miernikiem zasilanie.
**Rubryka:**

### 27. [ x] Skonfigurowałeś aplikację do podglądu na komputerze operatora
**Pytanie:** Skonfigurowałeś aplikację do podglądu monitoringu z dwóch lokalizacji na komputerze operatora. Następnego dnia nie widać monitoringu i urządzenia z drugiej lokalizacji nie odpowiadają na ping mimo że działają. Co mogło się wydarzyć?
**Wzorzec:** Nie ma komunikacji, jednym z powodów może być restart firewalla z niezapisanymi ustawieniami. Po restarcie firewall blokuje komunikacje komputera z rejestratorem.
**Rubryka:**

### 27. [x ] starszy rejestrator po podłączeniu do sieci łączy się z dziwnymi adresami
**Pytanie:** Podłączyłeś starszy rejestrator do sieci i widzisz, że sam zmienia IP i próbuję się komunikować z nieznanym adresem. Co może być powodem i co próbujesz zrobić, żeby to naprawić
**Wzorzec:** Jeśli nie są to jakieś usługi w menu rejestratora to Podłączam się komputerem do rejestratora i sprawdzam jego wolne porty aby dostać się do jego systemu operacyjnego. Próbuję zlokalizować powód dlaczego powstaje komunikacja. I próbuję ręcznie zmienić IP w konfiguracji. Powodem może być Mirai bot rejestrator jest zainfekowany.
**Rubryka:**

### 27. [ ] definicje
**Pytanie:** Podaj definicje klatki kluczowej, klatek na sekunde, Encoding interval.
**Wzorzec:** 
**Rubryka:**

### 27. [ ] Ograniczenie 
**Pytanie:** W rejestratorze jest miejsce na jeden dysk i jest umieszczony 10TB. Nie można dołożyć więcej pamięci co zrobisz aby wydłużyć czas nagrań
**Wzorzec:**  Zmniejszenie bitrate i klatek na sekundę 
**Rubryka:**