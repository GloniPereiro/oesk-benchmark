#!/usr/bin/env python3
"""
E2 / K2 - rozumowanie: 20 zadań tekstowych z odpowiedzią liczbową (projekt OESK).

Zadania są napisane ręcznie, ale poprawna odpowiedź każdego jest LICZONA w kodzie poniżej
(wyrażenie obok treści), żeby wykluczyć błąd rachunkowy autora. Model może rozumować
w odpowiedzi; ocenia się tylko liczbę z ostatniej linii „Odpowiedź: <liczba>”.

Zakres: procenty, proporcje, prędkość, wiek, geometria, procent składany, mieszaniny, czas,
kombinatoryka, prawdopodobieństwo, zbiory oraz trzy zadania z realiów CCTV (miejsce na nagrania).

Uruchomienie: python benchmark/e2_zadania_k2.py   -> data/e2/k2.jsonl
"""

import json
from pathlib import Path

WYJSCIE = Path(__file__).resolve().parent.parent / "data" / "e2" / "k2.jsonl"

POLECENIE = ("\n\nRozwiąż zadanie. W ostatniej linii podaj sam wynik liczbowy (bez jednostek) "
             "w formacie: Odpowiedź: <liczba>")

# (treść, wynik liczony w Pythonie, tolerancja bezwzględna)
ZADANIA = [
    ("Koszulka kosztowała 120 zł. Najpierw jej cenę obniżono o 25%, a potem nową cenę podniesiono o 20%. "
     "Ile złotych kosztuje koszulka po obu zmianach?",
     120 * 0.75 * 1.20, 0.01),
    ("Ania ma trzy razy więcej jabłek niż Bartek. Razem mają 48 jabłek. Ile jabłek ma Ania?",
     48 / 4 * 3, 0.01),
    ("Pierwszy kran napełnia wannę w 12 minut, a drugi w 6 minut. W ile minut napełnią wannę, "
     "jeśli zostaną odkręcone jednocześnie?",
     1 / (1 / 12 + 1 / 6), 0.01),
    ("Samochód przejechał 240 km w 3 godziny, a następnie 160 km w 2 godziny. Jaka była jego średnia "
     "prędkość na całej trasie w km/h?",
     (240 + 160) / (3 + 2), 0.01),
    ("Sześć kamer nagrywa całą dobę, każda ze stałą przepływnością 2 Mb/s. Ile gigabajtów nagrań powstanie "
     "w ciągu jednej doby? Przyjmij 1 bajt = 8 bitów i 1 GB = 1000 MB.",
     6 * 2 / 8 * 86400 / 1000, 0.01),
    ("Ojciec ma 40 lat, a syn 10 lat. Za ile lat ojciec będzie dokładnie dwa razy starszy od syna?",
     40 - 2 * 10, 0.01),
    ("Obwód prostokąta wynosi 36 cm, a jego długość jest dwa razy większa od szerokości. "
     "Ile wynosi pole tego prostokąta w cm²?",
     (36 / 6) * (2 * 36 / 6), 0.01),
    ("Wpłacono 10 000 zł na lokatę oprocentowaną 5% w skali roku z roczną kapitalizacją odsetek. "
     "Ile złotych będzie na lokacie po 2 latach (bez podatku)?",
     10000 * 1.05 ** 2, 0.01),
    ("Trzy osoby malują płot w 8 godzin. Ile godzin zajmie pomalowanie takiego samego płotu czterem osobom "
     "pracującym w tym samym tempie?",
     3 * 8 / 4, 0.01),
    ("Suma trzech kolejnych liczb parzystych wynosi 78. Jaka jest największa z tych liczb?",
     (78 - 6) / 3 + 4, 0.01),
    ("Zmieszano 2 litry soku o stężeniu 30% z 3 litrami soku o stężeniu 50%. Jakie jest stężenie "
     "otrzymanej mieszaniny w procentach?",
     100 * (2 * 0.30 + 3 * 0.50) / 5, 0.01),
    ("Rejestrator ma dysk o pojemności 4 TB, a nagrania zajmują 160 GB na dobę. Przez ile pełnych dób "
     "zmieszczą się nagrania? Przyjmij 1 TB = 1000 GB.",
     4000 // 160, 0.01),
    ("Cena brutto towaru z 23% podatkiem VAT wynosi 615 zł. Ile wynosi cena netto w złotych?",
     615 / 1.23, 0.01),
    ("Na spotkaniu jest 8 osób i każda wita się uściskiem dłoni z każdą inną dokładnie raz. "
     "Ile było uścisków dłoni?",
     8 * 7 / 2, 0.01),
    ("Rzucamy dwiema uczciwymi kostkami sześciennymi. Jakie jest prawdopodobieństwo, że suma oczek wyniesie 7? "
     "Podaj wynik w procentach, zaokrąglony do jednego miejsca po przecinku.",
     round(100 * 6 / 36, 1), 0.051),
    ("Film zaczyna się o 19:40 i trwa 135 minut. Ile minut po godzinie 21:00 się kończy?",
     (19 * 60 + 40 + 135) - 21 * 60, 0.01),
    ("Z pensji wydano 1/4 na czynsz, a potem 1/3 pozostałej kwoty na jedzenie. Zostało 1800 zł. "
     "Ile złotych wynosiła pensja?",
     1800 / ((1 - 1 / 4) * (1 - 1 / 3)), 0.01),
    ("Dwa pociągi wyjeżdżają jednocześnie z miast odległych o 300 km i jadą naprzeciw siebie z prędkościami "
     "70 km/h i 80 km/h. Po ilu minutach się spotkają?",
     300 / (70 + 80) * 60, 0.01),
    ("Ciąg zaczyna się od liczb 2, 6, 18, 54, a każdy kolejny wyraz jest trzy razy większy od poprzedniego. "
     "Ile wynosi siódmy wyraz tego ciągu?",
     2 * 3 ** 6, 0.01),
    ("W klasie jest 30 uczniów. 18 z nich gra w piłkę nożną, 12 w koszykówkę, a 5 w obie te gry. "
     "Ilu uczniów nie gra w żadną z nich?",
     30 - (18 + 12 - 5), 0.01),
]


def main():
    WYJSCIE.parent.mkdir(parents=True, exist_ok=True)
    with open(WYJSCIE, "w", encoding="utf-8") as f:
        for nr, (tresc, wynik, tol) in enumerate(ZADANIA, 1):
            wynik = round(float(wynik), 4)
            f.write(json.dumps({"id": f"K2-{nr:02d}", "kategoria": "K2", "prompt": tresc + POLECENIE,
                                "ocena": {"typ": "liczba", "poprawna": wynik, "tolerancja": tol}},
                               ensure_ascii=False) + "\n")
            print(f"K2-{nr:02d}: {wynik:g}")
    print(f"Zapisano {len(ZADANIA)} zadań: {WYJSCIE}")


if __name__ == "__main__":
    main()
