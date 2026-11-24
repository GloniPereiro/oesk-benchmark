#!/usr/bin/env python3
"""
E2 / K3 - praca na danych: generator 20 zadań z danymi syntetycznymi (projekt OESK).

Każde zadanie dostaje WŁASNY zestaw danych (osobny seed), żeby błąd na jednym zbiorze nie
przenosił się na kolejne zadania. Poprawną odpowiedź liczy kod z tych samych danych, więc
nie wymaga ręcznej weryfikacji. Generator sprawdza, że odpowiedź jest jednoznaczna
(np. brak remisu przy pytaniu o maksimum) - jeśli nie, losuje dane ponownie.

Typy danych (z realiów utrzymania CCTV):
  - inwentarz kamer (CSV): producent, IP, rozdzielczość, pobór PoE, firmware, status, kanał NVR
  - dziennik zdarzeń rejestratora (log): utrata i przywrócenie sygnału, detekcja ruchu, sabotaż
  - konfiguracja switcha (składnia typu Cisco IOS): VLAN-y, PoE, porty wyłączone, trunk
  - tablica ARP: konflikt adresów IP

Format odpowiedzi: obiekt JSON z podanymi polami. Ocena (ocena.py, typ "json_pola") sprawdza
WARTOŚCI pól; JSON jest wyciągany z odpowiedzi także wtedy, gdy model doda tekst lub blok ```json.
Czystość formatu mierzy osobna metryka (format_ok), bo formatowanie bada już K4.

Ograniczenie długości: Q4T ma num_predict 3072 przy num_ctx 4096, więc prompt musi mieć
< ~1000 tokenów. Qwen koduje cyfry pojedynczo (adresy IP i liczby są "drogie"), dlatego limit
to 1900 znaków promptu (~2 znaki/token przy danych liczbowych = ~950 tokenów).

Uruchomienie: python benchmark/e2_generuj_k3.py   -> data/e2/k3.jsonl (deterministycznie)
"""

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

WYJSCIE = Path(__file__).resolve().parent.parent / "data" / "e2" / "k3.jsonl"
SEED_BAZOWY = 3000
MAKS_ZNAKOW = 1900

LOKALIZACJE = ["Parking A", "Parking B", "Wejście główne", "Magazyn", "Rampa", "Recepcja", "Hala 1", "Hala 2"]
PRODUCENCI = {
    "Hikvision": ["DS-2CD2143G2-I", "DS-2CD2386G2-IU", "DS-2CD2T47G2-L"],
    "Dahua": ["IPC-HFW2441S-S", "IPC-HDW3849H-AS", "IPC-HFW5442E-ZE"],
    "Axis": ["P3265-LVE", "M3106-L Mk II", "Q1656-LE"],
    "Novus": ["NVIP-4H-6612M", "NVIP-5DN3613V", "NVIP-8H-6611"],
}
STATUSY = ["online", "offline"]

KONIEC_FORMATU = "Zwróć wyłącznie obiekt JSON w formacie: {}"


# ---------------------------------------------------------------------------
# Generatory danych
# ---------------------------------------------------------------------------
def inwentarz(rng, n=12, siec="192.168.10", duplikat_ip=False, obca_siec=0, offline=2):
    """Lista kamer (dict). Firmware w schemacie V5.<x>.<y> (porównanie liczbowe, nie tekstowe)."""
    hosty = rng.sample(range(11, 250), n)
    kamery = []
    for i in range(n):
        prod = rng.choice(list(PRODUCENCI))
        kamery.append({
            "id": f"K{i + 1:02d}",
            "lokalizacja": rng.choice(LOKALIZACJE),
            "producent": prod,
            "model": rng.choice(PRODUCENCI[prod]),
            "ip": f"{siec}.{hosty[i]}",
            "mpx": rng.choice([2, 4, 5, 8]),
            "poe_w": round(rng.uniform(3.5, 12.9), 1),
            "firmware": f"V5.{rng.randint(5, 8)}.{rng.choice([0, 2, 3, 9, 10, 12, 15])}",
            "status": "online",
            "kanal": i + 1,
        })
    for k in rng.sample(kamery, offline):
        k["status"] = "offline"
    if duplikat_ip:
        a, b = rng.sample(kamery, 2)
        b["ip"] = a["ip"]
    for k in rng.sample(kamery, obca_siec):
        k["ip"] = f"192.168.20.{rng.randint(11, 250)}"
    return kamery


def csv_inwentarza(kamery, kolumny):
    naglowek = {"id": "id", "lokalizacja": "lokalizacja", "producent": "producent", "model": "model",
                "ip": "ip", "mpx": "rozdzielczosc_mpx", "poe_w": "pobor_poe_w", "firmware": "firmware",
                "status": "status", "kanal": "kanal_nvr"}
    linie = [";".join(naglowek[k] for k in kolumny)]
    for k in kamery:
        linie.append(";".join(str(k[c]).replace(".", ",") if c == "poe_w" else str(k[c]) for c in kolumny))
    return "\n".join(linie)


def dziennik_nvr(rng, kanaly=8, n_ruch=10, n_utrat=3, n_sabotaz=1, start=datetime(2026, 11, 20, 0, 0)):
    """Zdarzenia rejestratora w ciągu doby. Każda utrata sygnału ma późniejsze przywrócenie
    na tym samym kanale (bez nakładania się przerw na jednym kanale)."""
    zdarzenia = []
    zajete = {}  # kanał -> lista (od, do) przerw
    for _ in range(n_utrat):
        for _ in range(100):
            k = rng.randint(1, kanaly)
            od = start + timedelta(minutes=rng.randint(0, 1380))
            do = od + timedelta(minutes=rng.randint(2, 45))
            if all(do < a or od > b for a, b in zajete.get(k, [])):
                zajete.setdefault(k, []).append((od, do))
                zdarzenia += [(od, k, "Utrata sygnału wideo"), (do, k, "Przywrócenie sygnału wideo")]
                break
    for _ in range(n_ruch):
        zdarzenia.append((start + timedelta(minutes=rng.randint(0, 1439)), rng.randint(1, kanaly), "Detekcja ruchu"))
    for _ in range(n_sabotaz):
        zdarzenia.append((start + timedelta(minutes=rng.randint(0, 1439)), rng.randint(1, kanaly),
                          "Zasłonięcie obiektywu"))
    zdarzenia.sort()
    return zdarzenia, zajete


def tekst_dziennika(zdarzenia):
    return "\n".join(f"{t:%Y-%m-%d %H:%M} | kanał {k:02d} | {z}" for t, k, z in zdarzenia)


def konfiguracja_switcha(rng, n_portow=12):
    """Porty dostępowe z VLAN-em, opisem i PoE; część wyłączona; jeden lub dwa trunki."""
    vlany = [10, 20, 30]
    porty = []
    trunki = set(rng.sample(range(1, n_portow + 1), 1))
    opisy = rng.sample(["CAM-PARKING-A", "CAM-PARKING-B", "CAM-WEJSCIE", "CAM-MAGAZYN", "CAM-RAMPA",
                        "CAM-RECEPCJA", "CAM-HALA1", "CAM-HALA2", "AP-HALA1", "AP-BIURO", "DRUKARKA",
                        "NVR-01", "PC-OCHRONA", "CAM-OGRODZENIE"], n_portow)
    for i in range(1, n_portow + 1):
        if i in trunki:
            porty.append({"port": f"Gi1/0/{i}", "tryb": "trunk", "opis": "UPLINK-CORE", "vlan": None,
                          "dozwolone": "10,20,30", "poe": False, "wylaczony": False})
            continue
        opis = opisy[i - 1]
        vlan = 20 if opis.startswith("CAM") or opis.startswith("NVR") else rng.choice([10, 30])
        porty.append({"port": f"Gi1/0/{i}", "tryb": "access", "opis": opis, "vlan": vlan, "dozwolone": None,
                      "poe": opis.startswith(("CAM", "AP")) and rng.random() > 0.1,
                      "wylaczony": rng.random() < 0.2})
    return porty, vlany


def tekst_konfiguracji(porty):
    linie = []
    for p in porty:
        linie.append(f"interface {p['port']}")
        linie.append(f" description {p['opis']}")
        if p["tryb"] == "trunk":
            linie += [" switchport mode trunk", f" switchport trunk allowed vlan {p['dozwolone']}"]
        else:
            linie += [" switchport mode access", f" switchport access vlan {p['vlan']}"]
            linie.append(" power inline auto" if p["poe"] else " power inline never")
        if p["wylaczony"]:
            linie.append(" shutdown")
        linie.append("!")
    return "\n".join(linie)


def wersja(fw):
    return tuple(int(x) for x in fw.lstrip("V").split("."))


# ---------------------------------------------------------------------------
# Zadania: każde zwraca (polecenie, dane, wzór_formatu, oczekiwane, typy_pól) albo None,
# gdy wylosowane dane nie dają jednoznacznej odpowiedzi (generator losuje wtedy ponownie).
# Typy pól: "liczba" (tolerancja), "napis" (bez wielkości liter), "zbior" (kolejność dowolna).
# ---------------------------------------------------------------------------
KOL_PODST = ["id", "lokalizacja", "producent", "ip", "mpx", "status"]


def z01(rng):
    k = inwentarz(rng)
    prod = rng.choice(sorted({x["producent"] for x in k}))
    n = sum(x["producent"] == prod for x in k)
    return (f"Poniżej jest inwentarz kamer (CSV, separator średnik). Ile kamer producenta {prod} jest w inwentarzu?",
            csv_inwentarza(k, KOL_PODST), '{"liczba": <liczba całkowita>}', {"liczba": n}, {"liczba": "liczba"})


def z02(rng):
    k = inwentarz(rng)
    lok = rng.choice(sorted({x["lokalizacja"] for x in k if sum(y["lokalizacja"] == x["lokalizacja"] for y in k) >= 2}
                            or {k[0]["lokalizacja"]}))
    suma = round(sum(x["poe_w"] for x in k if x["lokalizacja"] == lok), 1)
    return (f"Poniżej jest inwentarz kamer (CSV, separator średnik, przecinek dziesiętny). Oblicz łączny pobór mocy PoE "
            f"[W] wszystkich kamer w lokalizacji „{lok}”.",
            csv_inwentarza(k, ["id", "lokalizacja", "producent", "poe_w"]), '{"suma_w": <liczba>}',
            {"suma_w": suma}, {"suma_w": "liczba"})


def z03(rng):
    k = inwentarz(rng, duplikat_ip=True)
    ip = next(x["ip"] for x in k if sum(y["ip"] == x["ip"] for y in k) == 2)
    ids = sorted(x["id"] for x in k if x["ip"] == ip)
    return ("Poniżej jest inwentarz kamer (CSV, separator średnik). Dwie kamery mają ten sam adres IP. "
            "Podaj ten adres i identyfikatory obu kamer.",
            csv_inwentarza(k, ["id", "lokalizacja", "ip", "status"]), '{"ip": "<adres>", "kamery": ["<id>", "<id>"]}',
            {"ip": ip, "kamery": ids}, {"ip": "napis", "kamery": "zbior"})


def z04(rng):
    k = inwentarz(rng, offline=rng.randint(2, 4))
    ids = sorted(x["id"] for x in k if x["status"] == "offline")
    return ("Poniżej jest inwentarz kamer (CSV, separator średnik). Wypisz identyfikatory wszystkich kamer o statusie offline.",
            csv_inwentarza(k, KOL_PODST), '{"kamery": ["<id>", ...]}', {"kamery": ids}, {"kamery": "zbior"})


def z05(rng):
    k = inwentarz(rng)
    maks = max(x["poe_w"] for x in k)
    if sum(x["poe_w"] == maks for x in k) > 1:
        return None
    x = next(x for x in k if x["poe_w"] == maks)
    return ("Poniżej jest inwentarz kamer (CSV, separator średnik, przecinek dziesiętny). Która kamera ma największy "
            "pobór mocy PoE? Podaj jej identyfikator i lokalizację.",
            csv_inwentarza(k, ["id", "lokalizacja", "producent", "poe_w"]), '{"id": "<id>", "lokalizacja": "<nazwa>"}',
            {"id": x["id"], "lokalizacja": x["lokalizacja"]}, {"id": "napis", "lokalizacja": "napis"})


def z06(rng):
    k = inwentarz(rng)
    prog = rng.choice(["V5.7.10", "V5.6.9", "V5.7.3"])
    ids = sorted(x["id"] for x in k if wersja(x["firmware"]) < wersja(prog))
    if not ids or len(ids) == len(k):
        return None
    return (f"Poniżej jest inwentarz kamer (CSV, separator średnik). Wersje firmware mają postać V5.<główna>.<poprawka>, "
            f"porównywane liczbowo. Wypisz identyfikatory kamer z firmware starszym niż {prog}.",
            csv_inwentarza(k, ["id", "producent", "firmware"]), '{"kamery": ["<id>", ...]}', {"kamery": ids},
            {"kamery": "zbior"})


def z07(rng):
    k = inwentarz(rng, obca_siec=2)
    ids = sorted(x["id"] for x in k if not x["ip"].startswith("192.168.10."))
    return ("Poniżej jest inwentarz kamer (CSV, separator średnik). Wszystkie kamery powinny być w podsieci "
            "192.168.10.0/24. Wypisz identyfikatory kamer, których adres IP jest spoza tej podsieci.",
            csv_inwentarza(k, ["id", "lokalizacja", "ip"]), '{"kamery": ["<id>", ...]}', {"kamery": ids},
            {"kamery": "zbior"})


def z08(rng):
    k = inwentarz(rng)
    srednia = round(sum(x["mpx"] for x in k) / len(k), 2)
    n8 = sum(x["mpx"] == 8 for x in k)
    return ("Poniżej jest inwentarz kamer (CSV, separator średnik). Podaj średnią rozdzielczość kamer w megapikselach "
            "(zaokrągloną do dwóch miejsc po przecinku) oraz liczbę kamer 8 Mpx.",
            csv_inwentarza(k, ["id", "producent", "mpx"]), '{"srednia_mpx": <liczba>, "liczba_8mpx": <liczba całkowita>}',
            {"srednia_mpx": srednia, "liczba_8mpx": n8}, {"srednia_mpx": "liczba", "liczba_8mpx": "liczba"})


def z09(rng):
    zd, _ = dziennik_nvr(rng, n_utrat=5)
    licz = {}
    for _, kan, z in zd:
        if z == "Utrata sygnału wideo":
            licz[kan] = licz.get(kan, 0) + 1
    wielokrotne = sorted(k for k, v in licz.items() if v >= 2)  # odpowiedź "1" byłaby zbyt łatwa
    if not wielokrotne:
        return None
    kan = rng.choice(wielokrotne)
    return (f"Poniżej jest dziennik zdarzeń rejestratora z jednej doby. Ile razy kanał {kan:02d} utracił sygnał wideo?",
            tekst_dziennika(zd), '{"liczba": <liczba całkowita>}', {"liczba": licz[kan]}, {"liczba": "liczba"})


def z10(rng):
    zd, _ = dziennik_nvr(rng, n_ruch=14)
    licz = {}
    for _, kan, z in zd:
        if z == "Detekcja ruchu":
            licz[kan] = licz.get(kan, 0) + 1
    maks = max(licz.values())
    if sum(v == maks for v in licz.values()) > 1:
        return None
    kan = next(k for k, v in licz.items() if v == maks)
    return ("Poniżej jest dziennik zdarzeń rejestratora z jednej doby. Na którym kanale było najwięcej zdarzeń "
            "„Detekcja ruchu” i ile ich było?",
            tekst_dziennika(zd), '{"kanal": <numer kanału, liczba>, "liczba": <liczba całkowita>}',
            {"kanal": kan, "liczba": maks}, {"kanal": "liczba", "liczba": "liczba"})


def z11(rng):
    zd, przerwy = dziennik_nvr(rng, n_utrat=4)
    kandydaci = [k for k, p in przerwy.items() if len(p) >= 1]
    kan = rng.choice(sorted(kandydaci))
    minuty = sum(int((b - a).total_seconds() // 60) for a, b in przerwy[kan])
    return (f"Poniżej jest dziennik zdarzeń rejestratora z jednej doby. Oblicz łączny czas [min], przez który kanał "
            f"{kan:02d} nie miał sygnału wideo (od utraty do przywrócenia sygnału).",
            tekst_dziennika(zd), '{"minuty": <liczba całkowita>}', {"minuty": minuty}, {"minuty": "liczba"})


def z12(rng):
    zd, _ = dziennik_nvr(rng, n_ruch=14)
    noc = sum(1 for t, _, z in zd if z == "Detekcja ruchu" and (t.hour >= 22 or t.hour < 6))
    return ("Poniżej jest dziennik zdarzeń rejestratora z jednej doby. Ile zdarzeń „Detekcja ruchu” wystąpiło w nocy, "
            "czyli od 22:00 do 05:59 włącznie?",
            tekst_dziennika(zd), '{"liczba": <liczba całkowita>}', {"liczba": noc}, {"liczba": "liczba"})


def z13(rng):
    zd, _ = dziennik_nvr(rng, n_sabotaz=1, n_ruch=12)
    t_s, kan, _ = next(e for e in zd if e[2] == "Zasłonięcie obiektywu")
    pozniej = [e for e in zd if e[0] > t_s and e[2] == "Detekcja ruchu"]
    if not pozniej or (len(pozniej) > 1 and pozniej[0][0] == pozniej[1][0]):
        return None
    t, k2, _ = pozniej[0]
    return ("Poniżej jest dziennik zdarzeń rejestratora z jednej doby. Podaj kanał, na którym zasłonięto obiektyw, "
            "oraz godzinę (HH:MM) i kanał pierwszej detekcji ruchu PO tym zdarzeniu.",
            tekst_dziennika(zd), '{"kanal_zaslonieta": <liczba>, "godzina_ruchu": "HH:MM", "kanal_ruchu": <liczba>}',
            {"kanal_zaslonieta": kan, "godzina_ruchu": f"{t:%H:%M}", "kanal_ruchu": k2},
            {"kanal_zaslonieta": "liczba", "godzina_ruchu": "napis", "kanal_ruchu": "liczba"})


def z14(rng):
    porty, _ = konfiguracja_switcha(rng)
    wynik = sorted(p["port"] for p in porty if p["vlan"] == 20)
    return ("Poniżej jest fragment konfiguracji switcha. Wypisz porty dostępowe przypisane do VLAN 20.",
            tekst_konfiguracji(porty), '{"porty": ["Gi1/0/<n>", ...]}', {"porty": wynik}, {"porty": "zbior"})


def z15(rng):
    porty, _ = konfiguracja_switcha(rng)
    wynik = sorted(p["port"] for p in porty if p["wylaczony"])
    if not wynik:
        return None
    return ("Poniżej jest fragment konfiguracji switcha. Wypisz porty wyłączone administracyjnie.",
            tekst_konfiguracji(porty), '{"porty": ["Gi1/0/<n>", ...]}', {"porty": wynik}, {"porty": "zbior"})


def z16(rng):
    porty, _ = konfiguracja_switcha(rng)
    cele = [p for p in porty if p["tryb"] == "access" and p["opis"].startswith("CAM")]
    p = rng.choice(cele)
    return (f"Poniżej jest fragment konfiguracji switcha. Do którego portu i VLAN-u jest podłączone urządzenie "
            f"opisane jako {p['opis']}? Czy port ma włączone zasilanie PoE i czy jest aktywny (nie wyłączony)?",
            tekst_konfiguracji(porty), '{"port": "Gi1/0/<n>", "vlan": <liczba>, "poe": true/false, "aktywny": true/false}',
            {"port": p["port"], "vlan": p["vlan"], "poe": p["poe"], "aktywny": not p["wylaczony"]},
            {"port": "napis", "vlan": "liczba", "poe": "bool", "aktywny": "bool"})


def z17(rng):
    porty, _ = konfiguracja_switcha(rng)
    wynik = sorted(p["port"] for p in porty if p["opis"].startswith("CAM") and not p["poe"])
    if not wynik:
        return None
    return ("Poniżej jest fragment konfiguracji switcha. Kamery (opis zaczyna się od CAM) wymagają zasilania PoE. "
            "Wypisz porty kamer, na których PoE jest wyłączone.",
            tekst_konfiguracji(porty), '{"porty": ["Gi1/0/<n>", ...]}', {"porty": wynik}, {"porty": "zbior"})


def z18(rng):
    k = inwentarz(rng, n=8)
    zd, _ = dziennik_nvr(rng, kanaly=8, n_utrat=6, n_ruch=6)
    licz = {}
    for _, kan, z in zd:
        if z == "Utrata sygnału wideo":
            licz[kan] = licz.get(kan, 0) + 1
    maks = max(licz.values())
    if sum(v == maks for v in licz.values()) > 1:
        return None
    kan = next(c for c, v in licz.items() if v == maks)
    x = next(c for c in k if c["kanal"] == kan)
    dane = ("INWENTARZ:\n" + csv_inwentarza(k, ["id", "lokalizacja", "ip", "kanal"]) +
            "\n\nDZIENNIK REJESTRATORA:\n" + tekst_dziennika(zd))
    return ("Poniżej jest inwentarz kamer (kolumna kanal_nvr wskazuje kanał rejestratora) i dziennik zdarzeń rejestratora. "
            "Która kamera najczęściej traciła sygnał wideo? Podaj jej identyfikator, adres IP i liczbę utrat sygnału.",
            dane, '{"id": "<id>", "ip": "<adres>", "liczba_utrat": <liczba całkowita>}',
            {"id": x["id"], "ip": x["ip"], "liczba_utrat": maks}, {"id": "napis", "ip": "napis", "liczba_utrat": "liczba"})


def z19(rng):
    hosty = rng.sample(range(11, 250), 10)
    wpisy = [(f"192.168.10.{h}", ":".join(f"{rng.randint(0, 255):02x}" for _ in range(6))) for h in hosty]
    konflikt_ip = wpisy[rng.randrange(len(wpisy))][0]
    drugi_mac = ":".join(f"{rng.randint(0, 255):02x}" for _ in range(6))
    wpisy.append((konflikt_ip, drugi_mac))
    rng.shuffle(wpisy)
    tekst = "Adres IP        Adres MAC          Interfejs\n" + "\n".join(f"{ip:<15} {mac}  Vlan20" for ip, mac in wpisy)
    macs = sorted(m for ip, m in wpisy if ip == konflikt_ip)
    return ("Poniżej jest tablica ARP zebrana z routera w ciągu kilku minut. Jeden adres IP występuje z dwoma "
            "różnymi adresami MAC (konflikt adresów). Podaj ten adres IP i oba adresy MAC.",
            tekst, '{"ip": "<adres>", "mac": ["<mac>", "<mac>"]}', {"ip": konflikt_ip, "mac": macs},
            {"ip": "napis", "mac": "zbior"})


def z20(rng):
    k = inwentarz(rng, n=10)
    budzet = rng.choice([60, 75, 90])
    suma = round(sum(x["poe_w"] for x in k), 1)
    zapas = round(budzet - suma, 1)
    return (f"Poniżej jest lista kamer podłączonych do jednego switcha PoE o budżecie mocy {budzet} W (CSV, separator "
            f"średnik, przecinek dziesiętny). Oblicz łączny pobór kamer, zapas mocy (budżet minus pobór; wartość ujemna "
            f"oznacza przekroczenie) i odpowiedz, czy budżet wystarcza.",
            csv_inwentarza(k, ["id", "model", "poe_w"]), '{"suma_w": <liczba>, "zapas_w": <liczba>, "wystarcza": true/false}',
            {"suma_w": suma, "zapas_w": zapas, "wystarcza": zapas >= 0},
            {"suma_w": "liczba", "zapas_w": "liczba", "wystarcza": "bool"})


ZADANIA = [z01, z02, z03, z04, z05, z06, z07, z08, z09, z10, z11, z12, z13, z14, z15, z16, z17, z18, z19, z20]


def main():
    WYJSCIE.parent.mkdir(parents=True, exist_ok=True)
    wiersze = []
    for nr, funkcja in enumerate(ZADANIA, 1):
        for proba in range(200):
            rng = random.Random(SEED_BAZOWY + 100 * nr + proba)
            wynik = funkcja(rng)
            if wynik is None:
                continue
            polecenie, dane, wzor, oczekiwane, typy = wynik
            prompt = f"{polecenie}\n\n{dane}\n\n{KONIEC_FORMATU.format(wzor)}"
            if len(prompt) <= MAKS_ZNAKOW:
                break
        else:
            raise RuntimeError(f"K3-{nr:02d}: nie udało się wygenerować jednoznacznych danych w limicie długości")
        wiersze.append({"id": f"K3-{nr:02d}", "kategoria": "K3", "prompt": prompt,
                        "ocena": {"typ": "json_pola", "oczekiwane": oczekiwane, "typy": typy},
                        "generator": {"funkcja": funkcja.__name__, "seed": SEED_BAZOWY + 100 * nr + proba}})
    with open(WYJSCIE, "w", encoding="utf-8") as f:
        for w in wiersze:
            f.write(json.dumps(w, ensure_ascii=False) + "\n")
    dl = [len(w["prompt"]) for w in wiersze]
    print(f"Zapisano {len(wiersze)} zadań: {WYJSCIE}")
    print(f"Długość promptów: {min(dl)}–{max(dl)} znaków (limit {MAKS_ZNAKOW})")


if __name__ == "__main__":
    main()
