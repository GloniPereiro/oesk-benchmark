"""
Testy automatycznej oceny E2 (ocena.py). Uruchomienie: python benchmark/test_ocena.py

Dla każdego zadania K4 jest przykład odpowiedzi poprawnej i błędnej. To sprawdza,
że reguły da się spełnić i że wykrywają typowe błędy, zanim ocenimy nimi modele.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ocena import normalizuj, ocen, wyciagnij_litere  # noqa: E402

KATALOG = Path(__file__).resolve().parent.parent / "data" / "e2"

# id: (odpowiedź poprawna, odpowiedź błędna, czy błędna przechodzi w trybie loose)
PRZYKLADY_K4 = {
    "K4-01": ("- elastyczne godziny\n- brak dojazdów\n- oszczędność pieniędzy\n- spokój",
              "Oto zalety:\n- elastyczne godziny\n- brak dojazdów\n- oszczędność\n- spokój", False),
    "K4-02": ("Jesień w Polsce jest kolorowa, chłodna i deszczowa. Dni są krótsze, a parki płoną czerwienią.",
              "Jesienią opadają liście z drzew.", False),
    "K4-03": ('{"producent": "Hikvision", "rozdzielczosc_mpx": 4, "poe": true}',
              '```json\n{"producent": "Hikvision", "rozdzielczosc_mpx": 4, "poe": true}\n```', True),
    "K4-04": ("Szanowni Państwo,\nw sobotę planujemy przerwę serwisową.\nZ poważaniem",
              "Szanowni Państwo,\nw sobotę planujemy przerwę.\nZ poważaniem\nZespół IT", False),
    "K4-05": ("Adres IP to numer.\n\nIdentyfikuje urządzenie w sieci.\n\nMoże być IPv4 lub IPv6.",
              "**Adres IP** to numer.\n\nIdentyfikuje urządzenie.\n\nMoże być IPv4 lub IPv6.", True),
    "K4-06": ("SEGREGUJ ŚMIECI, BO PLANETA JEST JEDNA!", "Segreguj śmieci, bo planeta jest jedna!", False),
    "K4-07": ("<<Jajecznica>>\nRozbij trzy jajka na rozgrzane masło, mieszaj i posól.",
              "Jajecznica: rozbij jajka na masło i mieszaj.", False),
    "K4-08": ("SEKCJA 1\nUstalenia.\nSEKCJA 2\nZadania.\nSEKCJA 3\nTerminy.",
              "**SEKCJA 1**\nUstalenia.\n**SEKCJA 2**\nZadania.\n**SEKCJA 3**\nTerminy.", True),
    "K4-09": (" ".join(["Rower jest zdrowy i tani w utrzymaniu."] * 9),
              "Rower jest zdrowy, tani i szybki.", False),
    "K4-10": ('["Warszawa", "Kraków", "Gdańsk", "Poznań", "Wrocław"]',
              'Oto miasta: ["Warszawa", "Kraków", "Gdańsk", "Poznań", "Wrocław"]', False),
    "K4-11": ("Cześć, pomożesz z routerem? Nowy router nie łączy się z siecią.\nP.S. Mam kawę.",
              "Cześć, pomożesz z routerem? Dzięki!", False),
    "K4-12": ("kawa rano pachnie\nbudzi mnie jak słońce\nczarna i gorąca\nzawsze jest najlepsza",
              "Kawa rano pachnie\nbudzi mnie jak słońce\nczarna i gorąca\nzawsze jest najlepsza", False),
    "K4-13": ("Switch działa w warstwie drugiej i przesyła ramki po adresie MAC. "
              "Router działa w warstwie trzeciej i kieruje pakiety między sieciami.",
              "Switch łączy urządzenia, a router łączy sieci.", False),
    "K4-14": ("„Tak, bo programowanie rozwija logiczne myślenie i daje dobrą pracę.”",
              "Tak, bo programowanie rozwija logiczne myślenie.", False),
    "K4-15": ("1. Kładź się o stałej porze.\n2. Unikaj ekranów przed snem.\n3. Wietrz sypialnię.",
              "1) Kładź się o stałej porze.\n2) Unikaj ekranów.\n3) Wietrz sypialnię.", True),
    "K4-16": ('{"kroki": ["Zaloguj się", "Otwórz ustawienia", "Zmień hasło", "Zapisz"]}',
              '{"kroki": ["Zaloguj się", "Zmień hasło", "Zapisz"]}', False),
    "K4-17": ("SPRZEDAM laptopa Dell, stan bardzo dobry, 16 GB RAM.",
              "SPRZEDAM laptopa, tanio, prawdziwa okazja!", False),
    "K4-18": ("Rano piję kawę i czytam pocztę.\n\nWieczorem podsumowuję dzień.",
              "Rano piję kawę.\nWieczorem podsumowuję dzień.", False),
    "K4-19": ("Monitoring to ciągła obserwacja obiektu lub procesu w celu wykrywania zdarzeń.",
              "Monitoring to obserwacja obiektu za pomocą kamer.", False),
    "K4-20": ("- jajka\n- chleb\n- masło\n- pomidory\n- ser\n- kawa",
              "* jajka\n* chleb\n* masło\n* pomidory\n* ser\n* kawa", True),
}

LITERY = [
    ("B", "B"), ("B.", "B"), ("(C)", "C"), ("**D**", "D"), ("A) Warszawa", "A"),
    ("Prawidłowa odpowiedź to C.", "C"), ("Odpowiedź: D", "D"),
    ("Uważam, że poprawna jest B, bo...", "B"),
    ("a to zależy", None), ("A lub B", None), ("Nie wiem.", None),
    # przypadki z przebiegu 2026-11-24 (Bielik)
    ("**Odpowiedź:**\n\n\\[ \\boxed{B} \\]\n\nWyjaśnienie: ...", "B"),
    ("Odpowiedź: C (okręcany)\n... jednak po analizie D.\n\\boxed{D}", "D"),
    ("\\boxed{A} albo \\boxed{C}", None),
    ("Analiza: 2 000 m - zależy od źródła.\nOdpowiedź: C lub B (w zależności od normy)", None),
    ("Poprawna odpowiedź to:\nA. podkład gruntujący", "A"),
]


def testy_k2():
    z = {"ocena": {"typ": "liczba", "poprawna": 11025.0, "tolerancja": 0.01}}
    przypadki = [  # (odpowiedź, poprawna, format_ok)
        ("10000 · 1,05² = 11025\nOdpowiedź: 11025", True, True),
        ("Po roku 10 500 zł, po dwóch 11 025,00 zł.\n\n**Odpowiedź:** 11 025", True, True),  # pogrubienie OK
        ("Odpowiedź: 11025 zł", True, False),
        ("Obliczenia...\n\\[\\boxed{11025}\\]", True, False),
        ("Najpierw 10500, potem 11025.", True, False),
        ("Odpowiedź: 10500\n...poprawka: Odpowiedź: 11025", True, False),  # liczy się ostatnie
        ("Odpowiedź: 11000", False, True),
        ("Nie wiem.", False, False),
    ]
    bledy = 0
    for tekst, poprawna, format_ok in przypadki:
        w = ocen(z, tekst)
        if w["poprawna"] != poprawna or w["format_ok"] != format_ok:
            print(f"BŁĄD K2: {tekst[:60]!r} -> {w}")
            bledy += 1
    plik = KATALOG / "k2.jsonl"
    if plik.exists():
        for z2 in map(json.loads, plik.read_text(encoding="utf-8").splitlines()):
            wynik = f"{z2['ocena']['poprawna']:g}".replace(".", ",")
            if not ocen(z2, f"Rozwiązanie...\nOdpowiedź: {wynik}")["poprawna"]:
                print(f"BŁĄD K2: {z2['id']} - poprawny wynik {wynik} oceniony jako zły")
                bledy += 1
    return bledy


def testy_k3():
    """Ocena pól JSON (K3): przykładowe zadanie z każdym typem pola."""
    z = {"ocena": {"typ": "json_pola",
                   "oczekiwane": {"suma_w": 22.4, "port": "Gi1/0/3", "godzina": "05:23",
                                  "kamery": ["K04", "K08"], "wystarcza": False},
                   "typy": {"suma_w": "liczba", "port": "napis", "godzina": "napis",
                            "kamery": "zbior", "wystarcza": "bool"}}}
    przypadki = [  # (odpowiedź, poprawna, format_ok)
        ('{"suma_w": 22.4, "port": "Gi1/0/3", "godzina": "05:23", "kamery": ["K04", "K08"], "wystarcza": false}',
         True, True),
        ('```json\n{"suma_w": "22,40", "port": "GigabitEthernet1/0/3", "godzina": "5:23", '
         '"kamery": ["k08", "K04"], "wystarcza": "nie"}\n```', True, False),
        ('Wynik: {"suma_w": 22.4, "port": "Gi1/0/3", "godzina": "05:23", "kamery": ["K04"], "wystarcza": false}',
         False, False),
        ('{"suma_w": 22.5, "port": "Gi1/0/3", "godzina": "05:23", "kamery": ["K04", "K08"], "wystarcza": false}',
         False, True),
        ('{"suma_w": 22.4, "port": "Gi1/0/3", "godzina": "05:23", "kamery": ["K04", "K08", "K04"], "wystarcza": false}',
         False, True),
        ("Nie potrafię odpowiedzieć.", False, False),
    ]
    bledy = 0
    for tekst, poprawna, format_ok in przypadki:
        w = ocen(z, tekst)
        if w["poprawna"] != poprawna or w["format_ok"] != format_ok:
            print(f"BŁĄD K3: {tekst[:60]!r} -> {w}")
            bledy += 1
    # Zadania z generatora: oczekiwana odpowiedź podana jako JSON musi być oceniona jako poprawna
    plik = KATALOG / "k3.jsonl"
    if plik.exists():
        for z3 in map(json.loads, plik.read_text(encoding="utf-8").splitlines()):
            if not ocen(z3, json.dumps(z3["ocena"]["oczekiwane"], ensure_ascii=False))["poprawna"]:
                print(f"BŁĄD K3: {z3['id']} - oczekiwana odpowiedź oceniona jako zła")
                bledy += 1
    return bledy


def main():
    bledy = 0
    zadania = {z["id"]: z for z in map(json.loads, (KATALOG / "k4.jsonl").read_text(encoding="utf-8").splitlines())}
    if set(zadania) != set(PRZYKLADY_K4):
        print("Brak przykładów dla:", set(zadania) ^ set(PRZYKLADY_K4))
        bledy += 1
    for zid, (dobra, zla, zla_loose) in PRZYKLADY_K4.items():
        z = zadania[zid]
        w_dobra, w_zla = ocen(z, dobra), ocen(z, zla)
        if not w_dobra["poprawna"]:
            print(f"BŁĄD {zid}: poprawna odpowiedź oceniona jako zła: {w_dobra}")
            bledy += 1
        if w_zla["poprawna"]:
            print(f"BŁĄD {zid}: błędna odpowiedź oceniona jako dobra: {w_zla}")
            bledy += 1
        if w_zla["poprawna_loose"] != zla_loose:
            print(f"BŁĄD {zid}: loose = {w_zla['poprawna_loose']}, oczekiwano {zla_loose}")
            bledy += 1
    for tekst, oczekiwana in LITERY:
        litera, _ = wyciagnij_litere(tekst)
        if litera != oczekiwana:
            print(f"BŁĄD litera: {tekst!r} -> {litera}, oczekiwano {oczekiwana}")
            bledy += 1
    assert normalizuj("```json\n{}\n```") == "{}"
    pusta = ocen(zadania["K4-06"], "")
    if pusta["poprawna"] or any(pusta["reguly_strict"]) or any(pusta["reguly_loose"]):
        print(f"BŁĄD: pusta odpowiedź spełnia reguły: {pusta}")
        bledy += 1
    bledy += testy_k2()
    bledy += testy_k3()
    if ocen({**zadania["K4-01"], "wykluczone": "test"}, "- a")["poprawna"] is not None:
        print("BŁĄD: zadanie wykluczone zostało ocenione")
        bledy += 1
    print(f"Testy oceny: {'OK' if not bledy else f'{bledy} błędów'} "
          f"({len(PRZYKLADY_K4)} zadań K4 × 2 odpowiedzi, {len(LITERY)} przypadków K1, K2: 8, K3: 6 przypadków + zadania z plików)")
    return 1 if bledy else 0


if __name__ == "__main__":
    sys.exit(main())
