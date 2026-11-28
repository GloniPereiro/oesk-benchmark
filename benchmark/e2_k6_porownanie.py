#!/usr/bin/env python3
"""
E2 / K6 - ślepe porównanie parami odpowiedzi w rozmowach dwuturowych (MT-Bench PL).

Metodyka (na wzór oceny ludzkiej w MT-Bench, Zheng i in. 2023, arXiv:2306.05685):
  - Pary konfiguracji odpowiadają na pytania badawcze projektu:
      Q4 vs B4   - model (Qwen vs Bielik) w Q4_K_M,
      Q8 vs B8   - model w Q8_0 (to samo porównanie w drugiej kwantyzacji),
      Q4 vs Q4T  - tryb myślenia Qwena.
    Par różniących się tylko kwantyzacją (Q4 vs Q8, B4 vs B8) nie ma: w K1-K4 kwantyzacja nie dała
    żadnej istotnej różnicy (wyniki-e2.md), a każda para to 16 porównań oceniane przez człowieka.
  - Oceniający nie wie, która konfiguracja jest A, a która B. W każdej parze połowa porównań ma
    pierwszą konfigurację jako A (losowo które), więc pozycja nie faworyzuje żadnej strony.
    Kolejność porównań przemieszana (seed), klucz w osobnym pliku.
  - Nazwy modeli w odpowiedziach (model może się przedstawić: „Jestem Bielik…”) są na stronie
    zastąpione „[model]”, żeby nie zdradzały konfiguracji. Liczba zamian trafia do klucza.
  - Werdykt osobno dla każdej tury: A lepsza / remis / B lepsza. W turze 2 oceniana jest druga
    odpowiedź, w kontekście pierwszej odpowiedzi TEGO SAMEGO modelu (każdy model widzi swoją).
  - Statystyka: odsetek wygranych (remis = 0,5) i test znaków (dokładny, dwumianowy, bez remisów)
    osobno dla tury 1 i 2 oraz dla całej rozmowy (wygrywa konfiguracja z większą liczbą wygranych
    tur, przy równej liczbie remis). Rozmowy są od siebie niezależne, tury jednej rozmowy nie,
    dlatego wynikiem głównym jest „rozmowa” (n = 16 na parę).

Uruchomienie (aktywne .venv, folder oesk):
  1. python benchmark/e2_k6_porownanie.py przygotuj results/e2_<data>_odpowiedzi.jsonl
       -> results/e2_<data>_k6_porownania.html  (otwórz w przeglądarce i oceniaj)
       -> results/e2_<data>_k6_klucz.json       (nie otwieraj przed końcem oceny)
  2. Na stronie „Pobierz oceny” -> k6_oceny_<imię>.json; przenieś plik do results/
  3. python benchmark/e2_k6_porownanie.py wyniki results/e2_<data>_k6_klucz.json results/k6_oceny_<imię>.json
       -> results/e2_<data>_k6_wyniki.csv     (podsumowanie: pary × zakres × podkategoria)
       -> results/e2_<data>_k6_werdykty.csv   (jeden wiersz = jeden werdykt)
  Kolejni oceniający: ta sama strona, osobne pliki ocen; „wyniki” przyjmuje kilka plików naraz.

Sędzia LLM (W24): benchmark/e2_sedzia.py ocenia wszystkie porównania; człowiek ocenia podzbiór
do walidacji sędziego. Podzbiór (po N porównań z każdej pary, losowanie warstwowe, stały seed):
  python benchmark/e2_k6_porownanie.py podzbior results/e2_<data>_k6_klucz.json
       -> lista identyfikatorów (np. P03 P07 ...) do oceny na stronie; skrypt nie wypisuje, która
          para jest w którym porównaniu, więc zaślepienie zostaje.
  „wyniki” z plikiem sędziego i plikiem człowieka liczy zgodność i kappę Cohena na wspólnych werdyktach.
"""

import argparse
import csv
import hashlib
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from e2_jakosc import wczytaj_jsonl, wczytaj_zadania

PARY_DOMYSLNE = ["Q4:B4", "Q8:B8", "Q4:Q4T"]
SEED = 42
ZAKRESY = ["tura1", "tura2", "rozmowa"]
# Nazwy, po których oceniający rozpoznałby model. „bielik” to też ptak - liczba zamian jest
# wypisywana, więc rzadkie przypadki można sprawdzić ręcznie w kluczu.
NAZWY_MODELI = re.compile(r"\b(qwen[\w.:-]*|bielik[\w.:-]*|alibaba(?: cloud)?|speakleash|tongyi(?: qianwen)?)",
                          re.IGNORECASE)


# ---------------------------------------------------------------------------
# Statystyka
# ---------------------------------------------------------------------------
def test_znakow(wygrane_x, wygrane_y):
    """Dokładny dwustronny test znaków (dwumianowy, p = 0,5); remisy pominięte."""
    n = wygrane_x + wygrane_y
    if n == 0:
        return None
    k = min(wygrane_x, wygrane_y)
    ogon = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return round(min(1.0, 2 * ogon), 4)


def wilson(k, n, z=1.96):
    if n == 0:
        return None, None
    p = k / n
    m = 1 + z * z / n
    s = (p + z * z / (2 * n)) / m
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / m
    return round(100 * (s - h), 1), round(100 * (s + h), 1)


def kappa_cohena(pary_etykiet):
    """Kappa Cohena dla dwóch oceniających; pary_etykiet: [(etykieta_1, etykieta_2), ...]."""
    n = len(pary_etykiet)
    if n == 0:
        return None
    zgodne = sum(a == b for a, b in pary_etykiet) / n
    licz_1, licz_2 = Counter(a for a, _ in pary_etykiet), Counter(b for _, b in pary_etykiet)
    losowe = sum(licz_1[e] * licz_2[e] for e in set(licz_1) | set(licz_2)) / n ** 2
    return None if losowe == 1 else round((zgodne - losowe) / (1 - losowe), 3)


# ---------------------------------------------------------------------------
# Przygotowanie porównań
# ---------------------------------------------------------------------------
def sciezki(plik_odpowiedzi: Path):
    baza = plik_odpowiedzi.name.replace("_odpowiedzi.jsonl", "")
    return (plik_odpowiedzi.with_name(f"{baza}_k6_porownania.html"),
            plik_odpowiedzi.with_name(f"{baza}_k6_klucz.json"))


def przygotuj(args):
    plik = Path(args.odpowiedzi)
    pary = [tuple(p.split(":")) for p in args.pary]
    if any(len(p) != 2 or p[0] == p[1] for p in pary):
        sys.exit(f"Niepoprawne pary: {args.pary} (format X:Y, np. Q4:B4)")
    zadania, _ = wczytaj_zadania(["K6"])
    if not zadania:
        sys.exit("Brak data/e2/k6.jsonl - uruchom: python benchmark/e2_przygotuj_k6.py")
    wpisy = {(w["konfiguracja"], w["id"]): w for w in wczytaj_jsonl(plik) if w.get("kategoria") == "K6"}

    problemy = []
    for x, y in pary:
        for z in zadania:
            for kid in (x, y):
                w = wpisy.get((kid, z["id"]))
                if w is None:
                    problemy.append(f"{kid} {z['id']}: brak odpowiedzi")
                elif w.get("blad"):
                    problemy.append(f"{kid} {z['id']}: błąd generowania ({w['blad'][:60]})")
                elif w.get("sha1_zadania") != z["sha1_zadania"]:
                    problemy.append(f"{kid} {z['id']}: zadanie zmieniło się od czasu przebiegu")
                elif len(w.get("tury", [])) != len(z["tury"]):
                    problemy.append(f"{kid} {z['id']}: {len(w.get('tury', []))} z {len(z['tury'])} tur")
    if problemy:
        sys.exit("Nie można przygotować porównań:\n  " + "\n  ".join(sorted(set(problemy)))
                 + f"\nDokończ przebieg: python benchmark/e2_jakosc.py --wznow {plik}")

    plik_html, plik_klucza = sciezki(plik)
    if plik_klucza.exists() and not args.nadpisz:
        sys.exit(f"{plik_klucza.name} już istnieje (oceny mogły się zacząć). Nowe losowanie: --nadpisz")

    los = random.Random(args.seed)
    porownania = []
    for x, y in pary:
        # Zrównoważone pozycje: połowa porównań z X jako A, połowa z X jako B.
        x_jako_a = [i < len(zadania) // 2 for i in range(len(zadania))]
        if len(zadania) % 2:
            x_jako_a[-1] = los.random() < 0.5
        los.shuffle(x_jako_a)
        for z, xa in zip(zadania, x_jako_a):
            porownania.append({"para": f"{x}:{y}", "zadanie": z, "A": x if xa else y, "B": y if xa else x})
    los.shuffle(porownania)

    dane, klucz_porownan, zamaskowane = [], {}, {}
    for i, p in enumerate(porownania, 1):
        pid = f"P{i:02d}"
        z = p["zadanie"]
        wzorcowe = z["ocena"].get("wzorcowe", [])
        tury = []
        for t, polecenie in enumerate(z["tury"]):
            tura = {"polecenie": polecenie, "wzorcowa": wzorcowe[t] if t < len(wzorcowe) else ""}
            for strona in ("A", "B"):
                tura[strona], n = NAZWY_MODELI.subn("[model]", wpisy[(p[strona], z["id"])]["tury"][t]["odpowiedz"])
                if n:
                    zamaskowane[f"{pid} tura {t + 1} {strona}"] = n
            tury.append(tura)
        dane.append({"id": pid, "podkategoria": z.get("podkategoria", ""), "tury": tury})
        klucz_porownan[pid] = {"para": p["para"], "zadanie": z["id"], "podkategoria": z.get("podkategoria", ""),
                               "A": p["A"], "B": p["B"]}

    dane_json = json.dumps(dane, ensure_ascii=False, sort_keys=True)
    sygnatura = hashlib.sha1(dane_json.encode("utf-8")).hexdigest()[:12]
    html = (SZABLON_HTML.replace("__DANE__", dane_json.replace("</", "<\\/"))
            .replace("__SYGNATURA__", sygnatura).replace("__KLUCZ__", plik_klucza.name))
    plik_html.write_text(html, encoding="utf-8")
    plik_klucza.write_text(json.dumps(
        {"sygnatura": sygnatura, "utworzono": datetime.now().isoformat(timespec="seconds"),
         "plik_odpowiedzi": plik.name, "seed": args.seed, "pary": [f"{x}:{y}" for x, y in pary],
         "liczba_porownan": len(dane), "zamaskowane_nazwy": zamaskowane, "porownania": klucz_porownan},
        ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"{len(dane)} porównań ({len(pary)} pary × {len(zadania)} rozmów), {2 * len(dane)} werdyktów.")
    if zamaskowane:
        print(f"Nazwy modeli zastąpione „[model]” w {len(zamaskowane)} odpowiedziach (lista w kluczu).")
    print(f"Strona do oceny: {plik_html}")
    print(f"Klucz (nie otwieraj przed końcem oceny): {plik_klucza}")
    print(f"Szacowany czas oceny: ~{round(len(dane) * 2 / 60, 1)} h (ok. 2 min na porównanie).")


# ---------------------------------------------------------------------------
# Wyniki
# ---------------------------------------------------------------------------
def zwyciezca(werdykt, porownanie):
    if werdykt in ("A", "B"):
        return porownanie[werdykt]
    return "remis" if werdykt == "remis" else None


def wyniki(args):
    plik_klucza = Path(args.klucz)
    klucz = json.loads(plik_klucza.read_text(encoding="utf-8"))
    porownania = klucz["porownania"]
    baza = plik_klucza.name.replace("_k6_klucz.json", "")

    werdykty = []  # jeden wiersz = jeden werdykt jednego oceniającego
    for plik_ocen in args.oceny:
        oceny = json.loads(Path(plik_ocen).read_text(encoding="utf-8"))
        if oceny.get("sygnatura") != klucz["sygnatura"]:
            sys.exit(f"{plik_ocen}: sygnatura {oceny.get('sygnatura')} nie pasuje do klucza "
                     f"{klucz['sygnatura']} (oceny z innej strony porównań).")
        kto = oceny.get("oceniajacy") or Path(plik_ocen).stem
        brak = 0
        for pid, p in porownania.items():
            o = oceny.get("oceny", {}).get(pid, {})
            for nr in (1, 2):
                w = o.get(f"tura{nr}")
                if w is None:
                    brak += 1
                    continue
                werdykty.append({"oceniajacy": kto, "porownanie": pid, "para": p["para"], "zadanie": p["zadanie"],
                                 "podkategoria": p["podkategoria"], "tura": nr, "A": p["A"], "B": p["B"],
                                 "werdykt": w, "zwyciezca": zwyciezca(w, p),
                                 "sekundy": round(o.get("sekundy", 0), 1), "komentarz": o.get("komentarz", "")})
        if brak:
            print(f"UWAGA: {kto}: brak {brak} z {2 * len(porownania)} werdyktów - wyniki tylko z ocenionych.")

    # Werdykt całej rozmowy z dwóch tur.
    po_porownaniu = defaultdict(list)
    for w in werdykty:
        po_porownaniu[(w["oceniajacy"], w["porownanie"])].append(w)
    rozmowy = []
    for (kto, pid), ws in po_porownaniu.items():
        if len(ws) != 2:
            continue
        x, y = porownania[pid]["para"].split(":")
        bilans = sum(w["zwyciezca"] == x for w in ws) - sum(w["zwyciezca"] == y for w in ws)
        rozmowy.append({**ws[0], "tura": "rozmowa", "zwyciezca": x if bilans > 0 else (y if bilans < 0 else "remis")})

    wiersze = []
    grupy = defaultdict(list)
    for w in werdykty + rozmowy:
        zakres = w["tura"] if w["tura"] == "rozmowa" else f"tura{w['tura']}"
        for pod in ("wszystkie", w["podkategoria"]):
            grupy[(w["oceniajacy"], w["para"], zakres, pod)].append(w["zwyciezca"])
    kolejnosc_par = {p: i for i, p in enumerate(klucz["pary"])}
    for (kto, para, zakres, pod), zw in sorted(grupy.items(), key=lambda g: (
            g[0][0], kolejnosc_par.get(g[0][1], 99), ZAKRESY.index(g[0][2]), g[0][3] != "wszystkie", g[0][3])):
        x, y = para.split(":")
        wx, wy, r = zw.count(x), zw.count(y), zw.count("remis")
        n = wx + wy + r
        dol, gora = wilson(wx, wx + wy)
        wiersze.append({"oceniajacy": kto, "para": para, "x": x, "y": y, "zakres": zakres, "podkategoria": pod,
                        "n": n, "wygrane_x": wx, "remisy": r, "wygrane_y": wy,
                        "odsetek_x_proc": round(100 * (wx + 0.5 * r) / n, 1) if n else None,
                        "rozstrzygniete_x_proc": round(100 * wx / (wx + wy), 1) if wx + wy else None,
                        "ci95_dol": dol, "ci95_gora": gora, "p_test_znakow": test_znakow(wx, wy)})

    katalog = plik_klucza.parent
    plik_wynikow, plik_werdyktow = katalog / f"{baza}_k6_wyniki.csv", katalog / f"{baza}_k6_werdykty.csv"
    with open(plik_wynikow, "w", newline="", encoding="utf-8") as f:
        pis = csv.DictWriter(f, fieldnames=list(wiersze[0]) if wiersze else ["oceniajacy"])
        pis.writeheader()
        pis.writerows(wiersze)
    with open(plik_werdyktow, "w", newline="", encoding="utf-8") as f:
        pola = ["oceniajacy", "porownanie", "para", "zadanie", "podkategoria", "tura", "A", "B", "werdykt",
                "zwyciezca", "sekundy", "komentarz"]
        pis = csv.DictWriter(f, fieldnames=pola)
        pis.writeheader()
        pis.writerows(sorted(werdykty, key=lambda w: (w["oceniajacy"], w["porownanie"], w["tura"])))

    for kto in sorted({w["oceniajacy"] for w in wiersze}):
        print(f"\nOceniający: {kto}")
        print(f"{'Para':10}{'Zakres':10}{'n':>4}{'X wygr.':>9}{'Remis':>7}{'Y wygr.':>9}{'Odsetek X':>11}"
              f"{'95% CI*':>12}{'p':>8}")
        for w in wiersze:
            if w["oceniajacy"] != kto or w["podkategoria"] != "wszystkie":
                continue
            ci = f"{w['ci95_dol']}–{w['ci95_gora']}" if w["ci95_dol"] is not None else "-"
            p = f"{w['p_test_znakow']:.3f}" if w["p_test_znakow"] is not None else "-"
            odsetek = f"{w['odsetek_x_proc']}%" if w["odsetek_x_proc"] is not None else "-"
            print(f"{w['x'] + ' vs ' + w['y']:10}{w['zakres']:10}{w['n']:>4}{w['wygrane_x']:>9}{w['remisy']:>7}"
                  f"{w['wygrane_y']:>9}{odsetek:>11}{ci:>12}{p:>8}")
        sekundy = sum({w["porownanie"]: w["sekundy"] for w in werdykty if w["oceniajacy"] == kto}.values())
        print(f"Czas oceny: {sekundy / 60:.0f} min.")
    print("\nOdsetek X: wygrane X + 0,5 × remisy. 95% CI*: Wilson dla odsetka wygranych X wśród porównań")
    print("rozstrzygniętych (bez remisów). p: dokładny test znaków. Wynik główny: zakres „rozmowa”.")

    if len({w["oceniajacy"] for w in werdykty}) > 1:
        # Etykieta względem pary (x = pierwsza konfiguracja pary, y = druga), żeby kappa liczyła
        # rozkład werdyktów wspólny dla wszystkich par.
        po_werdykcie = defaultdict(dict)
        for w in werdykty:
            x = w["para"].split(":")[0]
            wzgl = "remis" if w["zwyciezca"] == "remis" else ("x" if w["zwyciezca"] == x else "y")
            po_werdykcie[(w["porownanie"], w["tura"])][w["oceniajacy"]] = wzgl
        oceniajacy = sorted({w["oceniajacy"] for w in werdykty})
        print()
        for i, a in enumerate(oceniajacy):
            for b in oceniajacy[i + 1:]:
                wspolne = [v for v in po_werdykcie.values() if a in v and b in v]
                zgodne = sum(v[a] == v[b] for v in wspolne)
                if wspolne:
                    k = kappa_cohena([(v[a], v[b]) for v in wspolne])
                    print(f"Zgodność {a} – {b}: {zgodne}/{len(wspolne)} werdyktów "
                          f"({100 * zgodne / len(wspolne):.0f}%), kappa Cohena {k if k is not None else '-'}")
                    przeciwne = sum({v[a], v[b]} == {"x", "y"} for v in wspolne)
                    print(f"  w tym werdykty przeciwne (jeden wskazał X, drugi Y): {przeciwne}; "
                          f"reszta rozbieżności to remis vs wygrana")

    werdykty_licznik = Counter(w["werdykt"] for w in werdykty)
    print(f"\nWerdykty: A {werdykty_licznik['A']}, remis {werdykty_licznik['remis']}, B {werdykty_licznik['B']} "
          "(duża przewaga A lub B może oznaczać skrzywienie pozycją).")
    print(f"Pliki: {plik_wynikow.name}, {plik_werdyktow.name}")


def podzbior(args):
    """Losowanie warstwowe: po N porównań z każdej pary. Wypisuje tylko identyfikatory (bez par)."""
    klucz = json.loads(Path(args.klucz).read_text(encoding="utf-8"))
    los = random.Random(args.seed)
    wybrane = []
    for para in klucz["pary"]:
        ids = sorted(pid for pid, p in klucz["porownania"].items() if p["para"] == para)
        wybrane += los.sample(ids, min(args.n, len(ids)))
    print(f"Podzbiór do oceny ręcznej ({len(wybrane)} porównań, po {args.n} z każdej z {len(klucz['pary'])} par, "
          f"seed {args.seed}):")
    print("  " + " ".join(sorted(wybrane)))
    print("Oceń je na stronie porównań PRZED obejrzeniem wyników sędziego (pozostałe porównania pomiń).")


def main():
    parser = argparse.ArgumentParser(description="K6 - ślepe porównanie parami (OESK)")
    sub = parser.add_subparsers(dest="komenda", required=True)
    p1 = sub.add_parser("przygotuj", help="strona HTML do oceny + klucz")
    p1.add_argument("odpowiedzi", help="results/e2_<data>_odpowiedzi.jsonl")
    p1.add_argument("--pary", nargs="+", default=PARY_DOMYSLNE, help="pary X:Y (domyślnie: %(default)s)")
    p1.add_argument("--seed", type=int, default=SEED)
    p1.add_argument("--nadpisz", action="store_true", help="nadpisz istniejący klucz (nowe losowanie)")
    p2 = sub.add_parser("wyniki", help="zliczenie ocen")
    p2.add_argument("klucz", help="results/e2_<data>_k6_klucz.json")
    p2.add_argument("oceny", nargs="+", help="pliki ocen pobrane ze strony (k6_oceny_<imię>.json)")
    p3 = sub.add_parser("podzbior", help="porównania do oceny ręcznej (walidacja sędziego LLM)")
    p3.add_argument("klucz", help="results/e2_<data>_k6_klucz.json")
    p3.add_argument("--n", type=int, default=4, help="porównań z każdej pary (domyślnie: %(default)s)")
    p3.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    {"przygotuj": przygotuj, "wyniki": wyniki, "podzbior": podzbior}[args.komenda](args)


# ---------------------------------------------------------------------------
# Strona do oceny: jeden plik HTML bez zależności (działa z dysku, file://).
# Postęp zapisuje się w przeglądarce (localStorage) i w pobieranym pliku JSON.
# ---------------------------------------------------------------------------
SZABLON_HTML = r"""<!DOCTYPE html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>K6 – ślepe porównanie parami</title>
<style>
  :root { --tlo: #f6f6f4; --karta: #fff; --tekst: #1d1d1b; --szary: #6b6b66; --linia: #ddddd8;
          --akcent: #2f5d8a; --a: #2f6f4f; --b: #8a4b2f; --zaznacz: #e8f0f8; }
  * { box-sizing: border-box; }
  body { margin: 0; font: 16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; background: var(--tlo);
         color: var(--tekst); }
  header { position: sticky; top: 0; z-index: 5; background: var(--karta); border-bottom: 1px solid var(--linia);
           padding: 10px 20px; display: flex; flex-wrap: wrap; gap: 10px 16px; align-items: center; }
  header h1 { font-size: 17px; margin: 0; }
  .postep { flex: 1 1 220px; min-width: 200px; }
  .pasek { height: 6px; background: var(--linia); border-radius: 3px; overflow: hidden; margin-top: 4px; }
  .pasek div { height: 100%; background: var(--akcent); width: 0; transition: width .2s; }
  header input[type=text] { font: inherit; padding: 4px 8px; border: 1px solid var(--linia); border-radius: 6px;
                            width: 170px; }
  button { font: inherit; font-size: 14px; padding: 6px 12px; border: 1px solid var(--linia); border-radius: 6px;
           background: var(--karta); cursor: pointer; color: var(--tekst); }
  button:hover { border-color: var(--akcent); }
  button.glowny { background: var(--akcent); color: #fff; border-color: var(--akcent); }
  #komunikat { font-size: 14px; color: var(--akcent); width: 100%; }
  #komunikat:empty { display: none; }
  nav { padding: 10px 20px; display: flex; flex-wrap: wrap; gap: 5px; }
  nav button { padding: 2px 7px; font-size: 12px; font-variant-numeric: tabular-nums; }
  nav button.pol { background: #f3ecd9; }
  nav button.gotowe { background: #dcebdc; }
  nav button.biezacy { outline: 2px solid var(--akcent); }
  main { max-width: 1400px; margin: 0 auto; padding: 0 20px 40px; }
  .instrukcja { background: var(--karta); border: 1px solid var(--linia); border-radius: 10px; padding: 4px 18px;
                margin-bottom: 16px; font-size: 15px; }
  .instrukcja summary { cursor: pointer; padding: 8px 0; font-weight: 600; }
  .tura { background: var(--karta); border: 1px solid var(--linia); border-radius: 10px; padding: 16px 18px;
          margin-bottom: 16px; }
  .tura h2 { font-size: 16px; margin: 0 0 10px; display: flex; gap: 10px; align-items: baseline; }
  .tura h2 .pod { font-weight: 400; color: var(--szary); font-size: 14px; }
  .polecenie { background: var(--zaznacz); border-radius: 8px; padding: 10px 14px; white-space: pre-wrap; }
  .uwaga { color: var(--szary); font-size: 14px; margin: 8px 0 0; }
  details.wzorcowa { margin-top: 10px; font-size: 15px; }
  details.wzorcowa summary { cursor: pointer; color: var(--akcent); }
  details.wzorcowa div { white-space: pre-wrap; padding: 8px 12px; border-left: 3px solid var(--akcent);
                         margin-top: 6px; }
  .kolumny { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 14px; }
  @media (max-width: 900px) { .kolumny { grid-template-columns: 1fr; } }
  .odp { border: 1px solid var(--linia); border-radius: 8px; padding: 10px 14px; overflow-wrap: anywhere;
         min-width: 0; }
  .odp h3 { margin: 0 0 6px; font-size: 15px; }
  .odp.A h3 { color: var(--a); } .odp.B h3 { color: var(--b); }
  .odp p { margin: 0 0 .7em; }
  .odp h5 { font-size: 15px; margin: .8em 0 .3em; }
  .odp ul, .odp ol { margin: 0 0 .7em; padding-left: 1.4em; }
  .odp pre { background: #f2f2ef; padding: 8px 10px; border-radius: 6px; overflow-x: auto; font-size: 13.5px;
             white-space: pre-wrap; }
  .odp code { font-size: 13.5px; background: #f2f2ef; padding: 0 3px; border-radius: 3px; }
  .odp pre code { background: none; padding: 0; }
  .pusta { color: var(--szary); font-style: italic; }
  .werdykt { display: flex; gap: 8px; margin-top: 14px; flex-wrap: wrap; align-items: center; }
  .werdykt span { color: var(--szary); font-size: 14px; margin-right: 4px; }
  .werdykt button { min-width: 110px; }
  .werdykt button.wybrany { background: var(--akcent); color: #fff; border-color: var(--akcent); }
  textarea { width: 100%; font: inherit; font-size: 14px; border: 1px solid var(--linia); border-radius: 8px;
             padding: 8px; min-height: 52px; }
  .nawigacja { display: flex; gap: 8px; justify-content: space-between; flex-wrap: wrap; }
  .koniec { background: #dcebdc; border-radius: 10px; padding: 12px 16px; margin-bottom: 16px; }
  .koniec code { background: #fff; padding: 1px 4px; border-radius: 3px; font-size: 13.5px; }
  kbd { border: 1px solid var(--linia); border-bottom-width: 2px; border-radius: 4px; padding: 0 4px;
        font-size: 13px; background: #fafaf8; }
</style>
</head>
<body>
<header>
  <h1>K6 – ślepe porównanie parami</h1>
  <div class="postep"><span id="licznik"></span><div class="pasek"><div id="pasek"></div></div></div>
  <label>Oceniający: <input type="text" id="oceniajacy" placeholder="imię" autocomplete="off"></label>
  <button id="przelacz-md" title="Pokaż odpowiedzi jako Markdown albo surowy tekst">Surowy tekst</button>
  <button id="pobierz" class="glowny">Pobierz oceny</button>
  <button id="wczytaj">Wczytaj oceny…</button>
  <input type="file" id="plik" accept=".json,application/json" hidden>
  <div id="komunikat"></div>
</header>
<nav id="lista"></nav>
<main>
  <details class="instrukcja" id="instrukcja">
    <summary>Jak oceniać</summary>
    <p>Każde porównanie to ta sama rozmowa dwuturowa przeprowadzona z dwoma modelami (A i B). Nie wiesz, który
       model jest który, i tak ma zostać: nie zgaduj na podstawie stylu. Strony A i B są losowane.</p>
    <p><b>Wybierz odpowiedź, która lepiej wykonuje polecenie i lepiej odpowiada na pytanie użytkownika.</b>
       Bierz pod uwagę przydatność, trafność, poprawność merytoryczną, głębię, kreatywność, poziom szczegółów
       oraz poprawność i naturalność polszczyzny. Długość, kolejność (A/B) i samo formatowanie nie są zaletą.
       Jeśli jest odpowiedź wzorcowa (rozumowanie), zgodność z nią jest najważniejsza.</p>
    <p><b>Tura 2:</b> oceniasz tylko drugą odpowiedź – jak model wykonał nowe polecenie w kontekście swojej
       pierwszej odpowiedzi (każdy model widzi w rozmowie swoją, nie cudzą). <b>Remis</b>: obie równie dobre albo
       równie złe. Pusta odpowiedź przegrywa z każdą niepustą.</p>
    <p>Skróty: <kbd>A</kbd> / <kbd>R</kbd> / <kbd>B</kbd> – werdykt dla pierwszej nieocenionej tury,
       <kbd>←</kbd> <kbd>→</kbd> – poprzednie / następne porównanie, <kbd>N</kbd> – następne nieocenione.
       Postęp zapisuje się w tej przeglądarce automatycznie. Na koniec (i co jakiś czas) kliknij
       <b>Pobierz oceny</b> – ten plik jest wynikiem.</p>
  </details>
  <div id="koniec"></div>
  <div id="porownanie"></div>
  <div class="nawigacja">
    <button id="poprzednie">← Poprzednie</button>
    <button id="nastepne-nieocenione">Następne nieocenione (N)</button>
    <button id="nastepne">Następne →</button>
  </div>
</main>
<script>
const DANE = __DANE__;
const SYGNATURA = "__SYGNATURA__";
const PLIK_KLUCZA = "__KLUCZ__";
const KLUCZ_LS = "oesk_k6_" + SYGNATURA;
let stan = { oceniajacy: "", oceny: {} };
let biezacy = 0, markdown = true, tStart = performance.now();

function zapiszLS() { try { localStorage.setItem(KLUCZ_LS, JSON.stringify(stan)); } catch (e) {} }
function wczytajLS() {
  try { const s = localStorage.getItem(KLUCZ_LS); if (s) { const d = JSON.parse(s); if (d && d.oceny) stan = d; } }
  catch (e) {}
}
function ocena(id) { return stan.oceny[id] || (stan.oceny[id] = {}); }
function gotowe(id) { const o = stan.oceny[id]; return !!(o && o.tura1 && o.tura2); }
function czesciowe(id) { const o = stan.oceny[id]; return !!(o && (o.tura1 || o.tura2)) && !gotowe(id); }
function komunikat(t) { document.getElementById("komunikat").textContent = t; }

function zaliczCzas() {
  const teraz = performance.now();
  if (!document.hidden && DANE.length) {
    const o = ocena(DANE[biezacy].id);
    o.sekundy = (o.sekundy || 0) + Math.min((teraz - tStart) / 1000, 600);
  }
  tStart = teraz;
}

// --- Markdown (podzbiór): nagłówki, listy, pogrubienie, kursywa, kod, tabele jako tekst stały ---
function esc(t) { return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
function inline(t) {
  return t.replace(/`([^`]+)`/g, "<code>$1</code>")
          .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
          .replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\w)/g, "$1<em>$2</em>");
}
function md(tekst) {
  const linie = tekst.split("\n"), html = [];
  let i = 0, lista = null, akapit = [];
  const zamknijAkapit = () => { if (akapit.length) { html.push("<p>" + akapit.map(inline).join("<br>") + "</p>"); akapit = []; } };
  const zamknijListe = () => { if (lista) { html.push("</" + lista + ">"); lista = null; } };
  while (i < linie.length) {
    const l = linie[i], e = esc(l);
    let m;
    if (/^\s*```/.test(l)) {
      zamknijAkapit(); zamknijListe();
      const kod = []; i++;
      while (i < linie.length && !/^\s*```/.test(linie[i])) { kod.push(linie[i]); i++; }
      html.push("<pre><code>" + esc(kod.join("\n")) + "</code></pre>"); i++; continue;
    }
    if (/^\s*\|/.test(l)) {
      zamknijAkapit(); zamknijListe();
      const tab = [];
      while (i < linie.length && /^\s*\|/.test(linie[i])) { tab.push(linie[i]); i++; }
      html.push("<pre>" + esc(tab.join("\n")) + "</pre>"); continue;
    }
    if (/^\s*$/.test(l)) { zamknijAkapit(); zamknijListe(); }
    else if ((m = e.match(/^\s*(#{1,6})\s+(.*)$/))) { zamknijAkapit(); zamknijListe(); html.push("<h5>" + inline(m[2]) + "</h5>"); }
    else if ((m = e.match(/^\s*[-*•]\s+(.*)$/))) {
      zamknijAkapit(); if (lista !== "ul") { zamknijListe(); html.push("<ul>"); lista = "ul"; }
      html.push("<li>" + inline(m[1]) + "</li>");
    }
    else if ((m = e.match(/^\s*(\d+)[.)]\s+(.*)$/))) {
      zamknijAkapit(); if (lista !== "ol") { zamknijListe(); html.push('<ol start="' + m[1] + '">'); lista = "ol"; }
      html.push("<li>" + inline(m[2]) + "</li>");
    }
    else { zamknijListe(); akapit.push(e); }
    i++;
  }
  zamknijAkapit(); zamknijListe();
  return html.join("\n");
}
function odpowiedz(t) {
  if (!t || !t.trim()) return '<p class="pusta">[pusta odpowiedź]</p>';
  return markdown ? md(t) : "<pre>" + esc(t) + "</pre>";
}

// --- Widok ---
function rysujListe() {
  const nav = document.getElementById("lista");
  nav.innerHTML = DANE.map((p, i) =>
    `<button data-i="${i}" class="${gotowe(p.id) ? "gotowe" : czesciowe(p.id) ? "pol" : ""}${i === biezacy ? " biezacy" : ""}">${p.id}</button>`).join("");
  const n = DANE.filter(p => gotowe(p.id)).length;
  const w = DANE.reduce((s, p) => s + (ocena(p.id).tura1 ? 1 : 0) + (ocena(p.id).tura2 ? 1 : 0), 0);
  document.getElementById("licznik").textContent =
    `Ocenione porównania: ${n} / ${DANE.length} (werdykty: ${w} / ${2 * DANE.length})`;
  document.getElementById("pasek").style.width = (100 * w / (2 * DANE.length)) + "%";
  document.getElementById("koniec").innerHTML = n === DANE.length ?
    `<div class="koniec"><b>Wszystko ocenione.</b> Kliknij „Pobierz oceny”, przenieś plik do <code>results/</code> i uruchom:<br>
     <code>python benchmark/e2_k6_porownanie.py wyniki results/${esc(PLIK_KLUCZA)} results/${esc(nazwaPliku())}</code></div>` : "";
}

function rysuj() {
  const p = DANE[biezacy], o = ocena(p.id);
  const tury = p.tury.map((t, k) => {
    const nr = k + 1, w = o["tura" + nr];
    const przycisk = (wart, etyk) => `<button data-tura="${nr}" data-w="${wart}" class="${w === wart ? "wybrany" : ""}">${etyk}</button>`;
    return `<section class="tura">
      <h2>${p.id} · Tura ${nr} <span class="pod">${esc(p.podkategoria)}</span></h2>
      <div class="polecenie">${esc(t.polecenie)}</div>
      ${nr > 1 ? '<p class="uwaga">Każdy model kontynuuje rozmowę po swojej odpowiedzi z tury 1 (powyżej, w turze 1).</p>' : ""}
      ${t.wzorcowa ? `<details class="wzorcowa"><summary>Odpowiedź wzorcowa</summary><div>${esc(t.wzorcowa)}</div></details>` : ""}
      <div class="kolumny">
        <div class="odp A"><h3>Odpowiedź A</h3>${odpowiedz(t.A)}</div>
        <div class="odp B"><h3>Odpowiedź B</h3>${odpowiedz(t.B)}</div>
      </div>
      <div class="werdykt"><span>Tura ${nr}:</span>${przycisk("A", "A lepsza")}${przycisk("remis", "Remis")}${przycisk("B", "B lepsza")}</div>
    </section>`;
  }).join("");
  document.getElementById("porownanie").innerHTML = tury +
    `<section class="tura"><label>Komentarz (opcjonalnie, np. błąd merytoryczny, zignorowane polecenie):
       <textarea id="komentarz">${esc(o.komentarz || "")}</textarea></label></section>`;
  document.getElementById("komentarz").addEventListener("input", ev => { ocena(p.id).komentarz = ev.target.value; zapiszLS(); });
  rysujListe();
}

function idz(i) {
  if (i < 0 || i >= DANE.length) return;
  zaliczCzas(); zapiszLS();
  biezacy = i; rysuj(); window.scrollTo(0, 0);
}
function nastepneNieocenione() {
  for (let k = 1; k <= DANE.length; k++) {
    const i = (biezacy + k) % DANE.length;
    if (!gotowe(DANE[i].id)) { idz(i); return; }
  }
  komunikat("Wszystkie porównania są ocenione.");
}
function ustaw(nr, w) {
  zaliczCzas();
  const o = ocena(DANE[biezacy].id);
  o["tura" + nr] = w; o.czas = new Date().toISOString();
  zapiszLS(); rysuj();
}

function nazwaPliku() {
  const imie = (stan.oceniajacy || "oceniajacy").normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/ł/g, "l").replace(/Ł/g, "L").replace(/[^A-Za-z0-9_-]+/g, "_");
  return "k6_oceny_" + imie + ".json";
}
function pobierz() {
  zaliczCzas(); zapiszLS();
  const dane = { sygnatura: SYGNATURA, plik_klucza: PLIK_KLUCZA, oceniajacy: stan.oceniajacy,
                 zapisano: new Date().toISOString(), liczba_porownan: DANE.length, oceny: stan.oceny };
  const url = URL.createObjectURL(new Blob([JSON.stringify(dane, null, 1)], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url; a.download = nazwaPliku(); document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  komunikat("Pobrano " + nazwaPliku() + " (folder Pobrane).");
}
function wczytajPlik(plik) {
  const r = new FileReader();
  r.onload = () => {
    try {
      const d = JSON.parse(r.result);
      if (d.sygnatura !== SYGNATURA) { komunikat("Ten plik ocen pochodzi z innej strony porównań (inna sygnatura) – nie wczytano."); return; }
      stan = { oceniajacy: d.oceniajacy || "", oceny: d.oceny || {} };
      document.getElementById("oceniajacy").value = stan.oceniajacy;
      zapiszLS(); rysuj(); komunikat("Wczytano oceny z pliku " + plik.name + ".");
    } catch (e) { komunikat("Nie udało się odczytać pliku: " + e.message); }
  };
  r.readAsText(plik);
}

// --- Zdarzenia ---
document.getElementById("lista").addEventListener("click", ev => { const b = ev.target.closest("button"); if (b) idz(+b.dataset.i); });
document.getElementById("porownanie").addEventListener("click", ev => {
  const b = ev.target.closest(".werdykt button"); if (b) ustaw(+b.dataset.tura, b.dataset.w);
});
document.getElementById("poprzednie").onclick = () => idz(biezacy - 1);
document.getElementById("nastepne").onclick = () => idz(biezacy + 1);
document.getElementById("nastepne-nieocenione").onclick = nastepneNieocenione;
document.getElementById("pobierz").onclick = pobierz;
document.getElementById("wczytaj").onclick = () => document.getElementById("plik").click();
document.getElementById("plik").onchange = ev => { if (ev.target.files[0]) wczytajPlik(ev.target.files[0]); ev.target.value = ""; };
document.getElementById("przelacz-md").onclick = ev => {
  markdown = !markdown; ev.target.textContent = markdown ? "Surowy tekst" : "Markdown"; rysuj();
};
document.getElementById("oceniajacy").addEventListener("input", ev => { stan.oceniajacy = ev.target.value.trim(); zapiszLS(); rysujListe(); });
document.addEventListener("visibilitychange", () => { if (document.hidden) { zaliczCzas(); zapiszLS(); } else tStart = performance.now(); });
window.addEventListener("beforeunload", () => { zaliczCzas(); zapiszLS(); });
document.addEventListener("keydown", ev => {
  if (ev.target.matches("input, textarea") || ev.ctrlKey || ev.metaKey || ev.altKey) return;
  const k = ev.key.toLowerCase();
  if (k === "arrowleft") idz(biezacy - 1);
  else if (k === "arrowright") idz(biezacy + 1);
  else if (k === "n") nastepneNieocenione();
  else if (k === "a" || k === "b" || k === "r") {
    const o = ocena(DANE[biezacy].id);
    const nr = !o.tura1 ? 1 : (!o.tura2 ? 2 : null);
    if (nr) ustaw(nr, k === "r" ? "remis" : k.toUpperCase());
  }
});

wczytajLS();
document.getElementById("oceniajacy").value = stan.oceniajacy || "";
if (!Object.keys(stan.oceny).length) document.getElementById("instrukcja").open = true;
const pierwszy = DANE.findIndex(p => !gotowe(p.id));
biezacy = pierwszy >= 0 ? pierwszy : 0;
rysuj();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
