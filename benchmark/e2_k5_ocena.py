#!/usr/bin/env python3
"""
E2 / K5 - ślepa ocena ekspercka 0-3 odpowiedzi na pytania dziedzinowe CCTV i sieci.

Metodyka:
  - Oceniający widzi pytanie, wzorzec, rubrykę i zasady wspólne (docs/k5-pytania.md), a pod nimi
    odpowiedzi wszystkich konfiguracji na to pytanie, po jednej na ekranie. Nie wie, która konfiguracja
    napisała odpowiedź: kolejność pytań i kolejność odpowiedzi w pytaniu są losowe (seed), identyfikatory
    O01-O75 nadawane w kolejności wyświetlania, klucz w osobnym pliku. Nazwy modeli w odpowiedziach
    zastąpione „[model]” (jak w K6). Informacja o ucięciu limitem nie jest pokazywana (zdradzałaby
    konfigurację); ocenia się to, co zostało napisane.
  - Ocena: liczba 0-3 według rubryki, już po odjęciu 1 poziomu za błąd merytoryczny. Pole „błąd
    merytoryczny” zaznacza, że taki błąd był (do analizy), komentarz opcjonalny.
  - Odpowiedzi jednego pytania oceniane po kolei: łatwiej trzymać tę samą miarę (rubryka jest
    bezwzględna, nie porównawcza).
  - Statystyka: średnia ocena konfiguracji z 95% CI (bootstrap, 10 000 losowań, seed), rozkład ocen,
    odsetek ocen ≥ 2; porównania par konfiguracji na tych samych pytaniach: bilans wygranych pytań
    i dokładny test Wilcoxona dla par (n = 15). Przy kilku oceniających: zgodność dokładna i kappa
    Cohena ważona kwadratowo (skala porządkowa).

Uruchomienie (aktywne .venv, folder oesk):
  1. python benchmark/e2_k5_ocena.py przygotuj results/e2_<data>_odpowiedzi.jsonl
       -> results/e2_<data>_k5_ocena.html  (otwórz w przeglądarce i oceniaj; postęp zapisuje się sam)
       -> results/e2_<data>_k5_klucz.json  (nie otwieraj przed końcem oceny)
  2. Na stronie „Pobierz oceny” -> k5_oceny_<imię>.json; przenieś plik do results/
  3. python benchmark/e2_k5_ocena.py wyniki results/e2_<data>_k5_klucz.json results/k5_oceny_<imię>.json
       -> results/e2_<data>_k5_wyniki.csv  (konfiguracje, obszary, pary)
       -> results/e2_<data>_k5_oceny.csv   (jeden wiersz = jedna ocena)
"""

import argparse
import csv
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from e2_jakosc import KONFIGURACJE_E2, wczytaj_jsonl, wczytaj_zadania
from e2_k6_porownanie import NAZWY_MODELI

SEED = 42
PARY = ["Q4:B4", "Q8:B8", "Q4:Q4T", "Q4:Q8", "B4:B8"]
LOSOWANIA_BOOTSTRAP = 10_000


# ---------------------------------------------------------------------------
# Statystyka
# ---------------------------------------------------------------------------
def bootstrap_ci(wartosci, seed=SEED, n=LOSOWANIA_BOOTSTRAP):
    if not wartosci:
        return None, None
    los = random.Random(seed)
    srednie = sorted(sum(los.choices(wartosci, k=len(wartosci))) / len(wartosci) for _ in range(n))
    return round(srednie[int(0.025 * n)], 2), round(srednie[int(0.975 * n) - 1], 2)


def wilcoxon_dokladny(roznice):
    """Dokładny dwustronny test Wilcoxona dla par (różnice zerowe pominięte, rangi wiązane uśrednione).
    Rozkład W+ liczony programowaniem dynamicznym po rangach podwojonych do liczb całkowitych."""
    d = [x for x in roznice if x != 0]
    n = len(d)
    if n == 0:
        return None
    po_wartosci = sorted(range(n), key=lambda i: abs(d[i]))
    rangi2 = [0] * n  # podwojone rangi (całkowite także przy wiązaniach)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(d[po_wartosci[j + 1]]) == abs(d[po_wartosci[i]]):
            j += 1
        for k in range(i, j + 1):
            rangi2[po_wartosci[k]] = i + j + 2  # 2 × średnia rang (i+1 .. j+1)
        i = j + 1
    w_plus = sum(r for r, x in zip(rangi2, d) if x > 0)
    suma = sum(rangi2)
    rozklad = Counter({0: 1})
    for r in rangi2:
        nowy = Counter()
        for s, c in rozklad.items():
            nowy[s] += c
            nowy[s + r] += c
        rozklad = nowy
    srodek = suma / 2
    odchylenie = abs(w_plus - srodek)
    ekstremalne = sum(c for s, c in rozklad.items() if abs(s - srodek) >= odchylenie - 1e-9)
    return round(min(1.0, ekstremalne / 2 ** n), 4)


def kappa_wazona(pary_ocen, k=4):
    """Kappa Cohena ważona kwadratowo dla ocen 0..k-1."""
    n = len(pary_ocen)
    if n == 0:
        return None
    obs = [[0] * k for _ in range(k)]
    for a, b in pary_ocen:
        obs[a][b] += 1
    wiersze = [sum(obs[i]) for i in range(k)]
    kolumny = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    waga = lambda i, j: (i - j) ** 2 / (k - 1) ** 2
    zaobs = sum(waga(i, j) * obs[i][j] for i in range(k) for j in range(k)) / n
    ocz = sum(waga(i, j) * wiersze[i] * kolumny[j] for i in range(k) for j in range(k)) / n ** 2
    return None if ocz == 0 else round(1 - zaobs / ocz, 3)


# ---------------------------------------------------------------------------
# Przygotowanie strony
# ---------------------------------------------------------------------------
def sciezki(plik_odpowiedzi: Path):
    baza = plik_odpowiedzi.name.replace("_odpowiedzi.jsonl", "")
    return plik_odpowiedzi.with_name(f"{baza}_k5_ocena.html"), plik_odpowiedzi.with_name(f"{baza}_k5_klucz.json")


def przygotuj(args):
    plik = Path(args.odpowiedzi)
    zadania, _ = wczytaj_zadania(["K5"])
    if not zadania:
        sys.exit("Brak data/e2/k5.jsonl - uruchom: python benchmark/e2_zadania_k5.py")
    wpisy = {(w["konfiguracja"], w["id"]): w for w in wczytaj_jsonl(plik) if w.get("kategoria") == "K5"}
    konfiguracje = args.konfiguracje or [k for k in KONFIGURACJE_E2 if any(kk == k for kk, _ in wpisy)]

    problemy = []
    for z in zadania:
        for kid in konfiguracje:
            w = wpisy.get((kid, z["id"]))
            if w is None:
                problemy.append(f"{kid} {z['id']}: brak odpowiedzi")
            elif w.get("blad"):
                problemy.append(f"{kid} {z['id']}: błąd generowania ({w['blad'][:60]})")
            elif w.get("sha1_zadania") != z["sha1_zadania"]:
                problemy.append(f"{kid} {z['id']}: zadanie zmieniło się od czasu przebiegu")
    if problemy:
        sys.exit("Nie można przygotować oceny:\n  " + "\n  ".join(problemy)
                 + f"\nDokończ przebieg: python benchmark/e2_jakosc.py --wznow {plik}")

    plik_html, plik_klucza = sciezki(plik)
    if plik_klucza.exists() and not args.nadpisz:
        sys.exit(f"{plik_klucza.name} już istnieje (ocena mogła się zacząć). Nowe losowanie: --nadpisz")

    los = random.Random(args.seed)
    kolejnosc_pytan = list(zadania)
    los.shuffle(kolejnosc_pytan)
    dane, klucz_odp, zamaskowane, nr = [], {}, {}, 0
    for z in kolejnosc_pytan:
        kolejnosc = list(konfiguracje)
        los.shuffle(kolejnosc)
        odpowiedzi = []
        for kid in kolejnosc:
            nr += 1
            oid = f"O{nr:02d}"
            tekst, n = NAZWY_MODELI.subn("[model]", wpisy[(kid, z["id"])]["odpowiedz"] or "")
            if n:
                zamaskowane[oid] = n
            odpowiedzi.append({"id": oid, "tekst": tekst})
            w = wpisy[(kid, z["id"])]
            klucz_odp[oid] = {"konfiguracja": kid, "zadanie": z["id"], "obszar": z.get("podkategoria", ""),
                              "ucieta": bool(w.get("ucieta")), "num_predict": w.get("num_predict"),
                              "tokeny": w.get("tokeny_wygenerowane")}
        o = z["ocena"]
        dane.append({"zadanie": z["id"], "tytul": z.get("tytul", ""), "obszar": z.get("podkategoria", ""),
                     "pytanie": z["prompt"], "wzorzec": o["wzorzec"], "rubryka": o["rubryka"],
                     "odpowiedzi": odpowiedzi})
    zasady = zadania[0]["ocena"].get("zasady", [])

    dane_json = json.dumps({"pytania": dane, "zasady": zasady}, ensure_ascii=False, sort_keys=True)
    sygnatura = hashlib.sha1(dane_json.encode("utf-8")).hexdigest()[:12]
    html = (SZABLON_HTML.replace("__DANE__", dane_json.replace("</", "<\\/"))
            .replace("__SYGNATURA__", sygnatura).replace("__KLUCZ__", plik_klucza.name))
    plik_html.write_text(html, encoding="utf-8")
    plik_klucza.write_text(json.dumps(
        {"sygnatura": sygnatura, "utworzono": datetime.now().isoformat(timespec="seconds"),
         "plik_odpowiedzi": plik.name, "seed": args.seed, "konfiguracje": konfiguracje,
         "liczba_odpowiedzi": nr, "zamaskowane_nazwy": zamaskowane, "odpowiedzi": klucz_odp},
        ensure_ascii=False, indent=2), encoding="utf-8")
    uciete = sum(v["ucieta"] for v in klucz_odp.values())
    print(f"{nr} odpowiedzi ({len(zadania)} pytań × {len(konfiguracje)} konfiguracji). Ucięte limitem: {uciete}.")
    if zamaskowane:
        print(f"Nazwy modeli zastąpione „[model]” w {len(zamaskowane)} odpowiedziach (lista w kluczu).")
    print(f"Strona do oceny: {plik_html}")
    print(f"Klucz (nie otwieraj przed końcem oceny): {plik_klucza}")
    print(f"Szacowany czas: ~{round(nr * 1.2 / 60, 1)} h (ok. 1–1,5 min na odpowiedź; można przerywać).")


# ---------------------------------------------------------------------------
# Wyniki
# ---------------------------------------------------------------------------
def wyniki(args):
    plik_klucza = Path(args.klucz)
    klucz = json.loads(plik_klucza.read_text(encoding="utf-8"))
    odp = klucz["odpowiedzi"]
    konfiguracje = klucz["konfiguracje"]
    baza = plik_klucza.name.replace("_k5_klucz.json", "")

    oceny = []  # jeden wiersz = jedna ocena jednego oceniającego
    for plik_ocen in args.oceny:
        d = json.loads(Path(plik_ocen).read_text(encoding="utf-8"))
        if d.get("sygnatura") != klucz["sygnatura"]:
            sys.exit(f"{plik_ocen}: sygnatura {d.get('sygnatura')} nie pasuje do klucza {klucz['sygnatura']}.")
        kto = d.get("oceniajacy") or Path(plik_ocen).stem
        brak = 0
        for oid, k in odp.items():
            o = d.get("oceny", {}).get(oid, {})
            if o.get("ocena") is None:
                brak += 1
                continue
            oceny.append({"oceniajacy": kto, "odpowiedz": oid, **k, "ocena": int(o["ocena"]),
                          "blad_merytoryczny": bool(o.get("blad")), "sekundy": round(o.get("sekundy", 0), 1),
                          "komentarz": o.get("komentarz", "")})
        if brak:
            print(f"UWAGA: {kto}: brak {brak} z {len(odp)} ocen - wyniki tylko z ocenionych.")

    wiersze = []
    for kto in sorted({o["oceniajacy"] for o in oceny}):
        moje = [o for o in oceny if o["oceniajacy"] == kto]
        print(f"\nOceniający: {kto}")
        print(f"{'Konf.':6}{'n':>4}{'Średnia':>9}{'95% CI':>13}{'0':>4}{'1':>4}{'2':>4}{'3':>4}{'≥2':>7}"
              f"{'Błędy':>7}{'Ucięte':>8}")
        for kid in konfiguracje:
            v = [o["ocena"] for o in moje if o["konfiguracja"] == kid]
            if not v:
                continue
            dol, gora = bootstrap_ci(v)
            roz = Counter(v)
            bledy = sum(o["blad_merytoryczny"] for o in moje if o["konfiguracja"] == kid)
            uciete = sum(o["ucieta"] for o in moje if o["konfiguracja"] == kid)
            sr = sum(v) / len(v)
            wiersze.append({"oceniajacy": kto, "rodzaj": "konfiguracja", "nazwa": kid, "obszar": "wszystkie",
                            "n": len(v), "srednia": round(sr, 2), "ci95_dol": dol, "ci95_gora": gora,
                            "oceny_0": roz[0], "oceny_1": roz[1], "oceny_2": roz[2], "oceny_3": roz[3],
                            "odsetek_min_2": round(100 * sum(x >= 2 for x in v) / len(v), 1),
                            "bledy_merytoryczne": bledy, "uciete": uciete})
            print(f"{kid:6}{len(v):>4}{sr:>9.2f}{f'{dol}–{gora}':>13}{roz[0]:>4}{roz[1]:>4}{roz[2]:>4}{roz[3]:>4}"
                  f"{100 * sum(x >= 2 for x in v) / len(v):>6.0f}%{bledy:>7}{uciete:>8}")
        # Obszary (opisowo)
        for obszar in sorted({o["obszar"] for o in moje}):
            for kid in konfiguracje:
                v = [o["ocena"] for o in moje if o["konfiguracja"] == kid and o["obszar"] == obszar]
                if v:
                    wiersze.append({"oceniajacy": kto, "rodzaj": "konfiguracja", "nazwa": kid, "obszar": obszar,
                                    "n": len(v), "srednia": round(sum(v) / len(v), 2)})
        # Pary konfiguracji na tych samych pytaniach
        po_zad = defaultdict(dict)
        for o in moje:
            po_zad[o["zadanie"]][o["konfiguracja"]] = o["ocena"]
        print(f"\n{'Para':10}{'n':>4}{'X lepsza':>10}{'Remis':>7}{'Y lepsza':>10}{'Śr. różnica':>13}{'p (Wilcoxon)':>14}")
        for para in PARY:
            x, y = para.split(":")
            if x not in konfiguracje or y not in konfiguracje:
                continue
            roznice = [v[x] - v[y] for v in po_zad.values() if x in v and y in v]
            if not roznice:
                continue
            p = wilcoxon_dokladny(roznice)
            lx, ly = sum(r > 0 for r in roznice), sum(r < 0 for r in roznice)
            wiersze.append({"oceniajacy": kto, "rodzaj": "para", "nazwa": para, "obszar": "wszystkie",
                            "n": len(roznice), "x_lepsza": lx, "remisy": len(roznice) - lx - ly, "y_lepsza": ly,
                            "srednia_roznica": round(sum(roznice) / len(roznice), 2), "p_wilcoxon": p})
            print(f"{x + ' vs ' + y:10}{len(roznice):>4}{lx:>10}{len(roznice) - lx - ly:>7}{ly:>10}"
                  f"{sum(roznice) / len(roznice):>+13.2f}{(f'{p:.3f}' if p is not None else '-'):>14}")
        sek = sum(o["sekundy"] for o in moje)
        print(f"Czas oceny: {sek / 60:.0f} min ({sek / max(1, len(moje)):.0f} s na odpowiedź).")

    oceniajacy = sorted({o["oceniajacy"] for o in oceny})
    if len(oceniajacy) > 1:
        po_odp = defaultdict(dict)
        for o in oceny:
            po_odp[o["odpowiedz"]][o["oceniajacy"]] = o["ocena"]
        print()
        for i, a in enumerate(oceniajacy):
            for b in oceniajacy[i + 1:]:
                wspolne = [(v[a], v[b]) for v in po_odp.values() if a in v and b in v]
                if wspolne:
                    zgodne = sum(x == y for x, y in wspolne)
                    o1 = sum(abs(x - y) <= 1 for x, y in wspolne)
                    print(f"Zgodność {a} – {b}: dokładna {zgodne}/{len(wspolne)} ({100 * zgodne / len(wspolne):.0f}%), "
                          f"±1 poziom {o1}/{len(wspolne)}, kappa ważona {kappa_wazona(wspolne)}")

    katalog = plik_klucza.parent
    plik_wynikow, plik_ocen = katalog / f"{baza}_k5_wyniki.csv", katalog / f"{baza}_k5_oceny.csv"
    pola = ["oceniajacy", "rodzaj", "nazwa", "obszar", "n", "srednia", "ci95_dol", "ci95_gora", "oceny_0",
            "oceny_1", "oceny_2", "oceny_3", "odsetek_min_2", "bledy_merytoryczne", "uciete", "x_lepsza", "remisy",
            "y_lepsza", "srednia_roznica", "p_wilcoxon"]
    with open(plik_wynikow, "w", newline="", encoding="utf-8") as f:
        pis = csv.DictWriter(f, fieldnames=pola)
        pis.writeheader()
        pis.writerows(wiersze)
    with open(plik_ocen, "w", newline="", encoding="utf-8") as f:
        pola_o = ["oceniajacy", "odpowiedz", "konfiguracja", "zadanie", "obszar", "ocena", "blad_merytoryczny",
                  "ucieta", "num_predict", "tokeny", "sekundy", "komentarz"]
        pis = csv.DictWriter(f, fieldnames=pola_o, extrasaction="ignore")
        pis.writeheader()
        pis.writerows(sorted(oceny, key=lambda o: (o["oceniajacy"], o["zadanie"], o["konfiguracja"])))
    print("\nŚrednia: ocena 0–3; 95% CI: bootstrap; p: dokładny test Wilcoxona dla par (n = 15 pytań).")
    print(f"Pliki: {plik_wynikow.name}, {plik_ocen.name}")


def main():
    parser = argparse.ArgumentParser(description="K5 - ślepa ocena ekspercka 0-3 (OESK)")
    sub = parser.add_subparsers(dest="komenda", required=True)
    p1 = sub.add_parser("przygotuj", help="strona HTML do oceny + klucz")
    p1.add_argument("odpowiedzi", help="results/e2_<data>_odpowiedzi.jsonl")
    p1.add_argument("--konfiguracje", nargs="+", choices=KONFIGURACJE_E2)
    p1.add_argument("--seed", type=int, default=SEED)
    p1.add_argument("--nadpisz", action="store_true", help="nadpisz istniejący klucz (nowe losowanie)")
    p2 = sub.add_parser("wyniki", help="zliczenie ocen")
    p2.add_argument("klucz", help="results/e2_<data>_k5_klucz.json")
    p2.add_argument("oceny", nargs="+", help="pliki ocen ze strony (k5_oceny_<imię>.json)")
    args = parser.parse_args()
    przygotuj(args) if args.komenda == "przygotuj" else wyniki(args)


# ---------------------------------------------------------------------------
# Strona do oceny: jeden plik HTML bez zależności (działa z dysku, file://).
# ---------------------------------------------------------------------------
SZABLON_HTML = r"""<!DOCTYPE html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>K5 – ślepa ocena ekspercka</title>
<style>
  :root { --tlo: #f6f6f4; --karta: #fff; --tekst: #1d1d1b; --szary: #6b6b66; --linia: #ddddd8;
          --akcent: #2f5d8a; --zaznacz: #e8f0f8; --wzor: #f3f7ee; }
  * { box-sizing: border-box; }
  body { margin: 0; font: 16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; background: var(--tlo); color: var(--tekst); }
  header { position: sticky; top: 0; z-index: 5; background: var(--karta); border-bottom: 1px solid var(--linia);
           padding: 10px 20px; display: flex; flex-wrap: wrap; gap: 10px 16px; align-items: center; }
  header h1 { font-size: 17px; margin: 0; }
  .postep { flex: 1 1 220px; min-width: 200px; }
  .pasek { height: 6px; background: var(--linia); border-radius: 3px; overflow: hidden; margin-top: 4px; }
  .pasek div { height: 100%; background: var(--akcent); width: 0; transition: width .2s; }
  header input[type=text] { font: inherit; padding: 4px 8px; border: 1px solid var(--linia); border-radius: 6px; width: 170px; }
  button { font: inherit; font-size: 14px; padding: 6px 12px; border: 1px solid var(--linia); border-radius: 6px;
           background: var(--karta); cursor: pointer; color: var(--tekst); }
  button:hover { border-color: var(--akcent); }
  button.glowny { background: var(--akcent); color: #fff; border-color: var(--akcent); }
  #komunikat { font-size: 14px; color: var(--akcent); width: 100%; }
  #komunikat:empty { display: none; }
  nav { padding: 10px 20px; display: flex; flex-wrap: wrap; gap: 4px 10px; }
  nav .grupa { display: flex; gap: 3px; align-items: center; }
  nav .grupa span { font-size: 12px; color: var(--szary); margin-right: 2px; }
  nav button { padding: 2px 6px; font-size: 12px; font-variant-numeric: tabular-nums; }
  nav button.gotowe { background: #dcebdc; }
  nav button.biezacy { outline: 2px solid var(--akcent); }
  main { max-width: 1100px; margin: 0 auto; padding: 0 20px 40px; }
  .karta { background: var(--karta); border: 1px solid var(--linia); border-radius: 10px; padding: 14px 18px; margin-bottom: 14px; }
  .karta h2 { font-size: 16px; margin: 0 0 8px; display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap; }
  .karta h2 .pod { font-weight: 400; color: var(--szary); font-size: 14px; }
  .pytanie { background: var(--zaznacz); border-radius: 8px; padding: 10px 14px; white-space: pre-wrap; }
  details { margin-top: 10px; }
  details summary { cursor: pointer; color: var(--akcent); font-weight: 600; }
  .wzorzec { background: var(--wzor); border-radius: 8px; padding: 8px 12px; margin-top: 6px; font-size: 15px; }
  .rubryka { margin: 6px 0 0; padding-left: 0; list-style: none; font-size: 15px; }
  .rubryka li { padding: 4px 8px; border-left: 3px solid var(--linia); margin-bottom: 4px; }
  .rubryka li b { display: inline-block; min-width: 1.4em; }
  .zasady { font-size: 14px; color: var(--szary); margin: 6px 0 0; padding-left: 1.2em; }
  .odp { overflow-wrap: anywhere; }
  .odp p { margin: 0 0 .7em; }
  .odp h5 { font-size: 15px; margin: .8em 0 .3em; }
  .odp ul, .odp ol { margin: 0 0 .7em; padding-left: 1.4em; }
  .odp pre { background: #f2f2ef; padding: 8px 10px; border-radius: 6px; overflow-x: auto; font-size: 13.5px; white-space: pre-wrap; }
  .odp code { font-size: 13.5px; background: #f2f2ef; padding: 0 3px; border-radius: 3px; }
  .odp pre code { background: none; padding: 0; }
  .pusta { color: var(--szary); font-style: italic; }
  .ocena { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 6px; }
  .ocena button { min-width: 56px; font-size: 16px; }
  .ocena button.wybrany { background: var(--akcent); color: #fff; border-color: var(--akcent); }
  .ocena label { font-size: 14px; margin-left: 8px; }
  textarea { width: 100%; font: inherit; font-size: 14px; border: 1px solid var(--linia); border-radius: 8px; padding: 8px; min-height: 48px; margin-top: 8px; }
  .nawigacja { display: flex; gap: 8px; justify-content: space-between; flex-wrap: wrap; }
  .koniec { background: #dcebdc; border-radius: 10px; padding: 12px 16px; margin-bottom: 14px; }
  .koniec code { background: #fff; padding: 1px 4px; border-radius: 3px; font-size: 13.5px; }
  kbd { border: 1px solid var(--linia); border-bottom-width: 2px; border-radius: 4px; padding: 0 4px; font-size: 13px; background: #fafaf8; }
</style>
</head>
<body>
<header>
  <h1>K5 – ślepa ocena ekspercka</h1>
  <div class="postep"><span id="licznik"></span><div class="pasek"><div id="pasek"></div></div></div>
  <label>Oceniający: <input type="text" id="oceniajacy" placeholder="imię" autocomplete="off"></label>
  <button id="przelacz-md" title="Pokaż odpowiedź jako Markdown albo surowy tekst">Surowy tekst</button>
  <button id="pobierz" class="glowny">Pobierz oceny</button>
  <button id="wczytaj">Wczytaj oceny…</button>
  <input type="file" id="plik" accept=".json,application/json" hidden>
  <div id="komunikat"></div>
</header>
<nav id="lista"></nav>
<main>
  <details class="karta" id="instrukcja">
    <summary>Jak oceniać</summary>
    <p>Dla każdego pytania widzisz wzorzec i rubrykę 0–3, a pod nimi kolejne odpowiedzi różnych modeli, po jednej
       na ekranie. Nie wiesz, który model napisał odpowiedź, i tak ma zostać: nie zgaduj po stylu.</p>
    <p><b>Wystaw ocenę 0–3 według rubryki</b>, już po odjęciu 1 poziomu za błąd merytoryczny; zaznacz wtedy
       „błąd merytoryczny” i krótko go opisz w komentarzu. Rubryka jest bezwzględna: oceniaj każdą odpowiedź
       względem wzorca, nie względem innych odpowiedzi. Liczy się treść, nie długość ani formatowanie.</p>
    <p>Skróty: <kbd>0</kbd>–<kbd>3</kbd> ocena, <kbd>E</kbd> błąd merytoryczny, <kbd>←</kbd> <kbd>→</kbd> poprzednia /
       następna odpowiedź, <kbd>N</kbd> następna nieoceniona. Postęp zapisuje się w tej przeglądarce. Na koniec (i co jakiś
       czas) kliknij <b>Pobierz oceny</b> – ten plik jest wynikiem.</p>
  </details>
  <div id="koniec"></div>
  <div id="widok"></div>
  <div class="nawigacja">
    <button id="poprzednia">← Poprzednia</button>
    <button id="nastepna-nieoceniona">Następna nieoceniona (N)</button>
    <button id="nastepna">Następna →</button>
  </div>
</main>
<script>
const DANE = __DANE__;
const SYGNATURA = "__SYGNATURA__";
const PLIK_KLUCZA = "__KLUCZ__";
const KLUCZ_LS = "oesk_k5_" + SYGNATURA;
const LISTA = [];  // płaska lista: {p: indeks pytania, o: indeks odpowiedzi}
DANE.pytania.forEach((p, i) => p.odpowiedzi.forEach((o, j) => LISTA.push({ p: i, o: j, id: o.id })));
let stan = { oceniajacy: "", oceny: {} };
let biezacy = 0, markdown = true, tStart = performance.now();

function zapiszLS() { try { localStorage.setItem(KLUCZ_LS, JSON.stringify(stan)); } catch (e) {} }
function wczytajLS() {
  try { const s = localStorage.getItem(KLUCZ_LS); if (s) { const d = JSON.parse(s); if (d && d.oceny) stan = d; } } catch (e) {}
}
function ocena(id) { return stan.oceny[id] || (stan.oceny[id] = {}); }
function gotowe(id) { const o = stan.oceny[id]; return !!(o && o.ocena !== undefined && o.ocena !== null); }
function komunikat(t) { document.getElementById("komunikat").textContent = t; }
function zaliczCzas() {
  const teraz = performance.now();
  if (!document.hidden && LISTA.length) {
    const o = ocena(LISTA[biezacy].id);
    o.sekundy = (o.sekundy || 0) + Math.min((teraz - tStart) / 1000, 600);
  }
  tStart = teraz;
}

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
function pokazOdp(t) {
  if (!t || !t.trim()) return '<p class="pusta">[pusta odpowiedź]</p>';
  return markdown ? md(t) : "<pre>" + esc(t) + "</pre>";
}

function rysujListe() {
  const nav = document.getElementById("lista");
  nav.innerHTML = DANE.pytania.map((p, i) =>
    `<div class="grupa"><span>${i + 1}.</span>` + p.odpowiedzi.map(o => {
      const k = LISTA.findIndex(x => x.id === o.id);
      return `<button data-i="${k}" class="${gotowe(o.id) ? "gotowe" : ""}${k === biezacy ? " biezacy" : ""}">${o.id}</button>`;
    }).join("") + "</div>").join("");
  const n = LISTA.filter(x => gotowe(x.id)).length;
  document.getElementById("licznik").textContent = `Ocenione odpowiedzi: ${n} / ${LISTA.length}`;
  document.getElementById("pasek").style.width = (100 * n / LISTA.length) + "%";
  document.getElementById("koniec").innerHTML = n === LISTA.length ?
    `<div class="koniec"><b>Wszystko ocenione.</b> Kliknij „Pobierz oceny”, przenieś plik do <code>results/</code> i uruchom:<br>
     <code>python benchmark/e2_k5_ocena.py wyniki results/${esc(PLIK_KLUCZA)} results/${esc(nazwaPliku())}</code></div>` : "";
}

function rysuj() {
  const x = LISTA[biezacy], p = DANE.pytania[x.p], odp = p.odpowiedzi[x.o], o = ocena(odp.id);
  const rub = ["3", "2", "1", "0"].map(k => `<li><b>${k}</b> = ${esc(p.rubryka[k])}</li>`).join("");
  const przyciski = [0, 1, 2, 3].map(v => `<button data-ocena="${v}" class="${o.ocena === v ? "wybrany" : ""}">${v}</button>`).join("");
  const otwarte = document.getElementById("wzorzec-szczegoly");
  const wzorzecOtwarty = otwarte ? otwarte.open : true;
  document.getElementById("widok").innerHTML = `
    <section class="karta">
      <h2>Pytanie ${x.p + 1} z ${DANE.pytania.length} <span class="pod">${esc(p.obszar)} · ${esc(p.tytul)}</span></h2>
      <div class="pytanie">${esc(p.pytanie)}</div>
      <details id="wzorzec-szczegoly" ${wzorzecOtwarty ? "open" : ""}><summary>Wzorzec i rubryka</summary>
        <div class="wzorzec">${esc(p.wzorzec)}</div>
        <ul class="rubryka">${rub}</ul>
        <ul class="zasady">${DANE.zasady.map(z => "<li>" + esc(z) + "</li>").join("")}</ul>
      </details>
    </section>
    <section class="karta">
      <h2>Odpowiedź ${odp.id} <span class="pod">${x.o + 1} z ${p.odpowiedzi.length} dla tego pytania</span></h2>
      <div class="odp">${pokazOdp(odp.tekst)}</div>
    </section>
    <section class="karta">
      <div class="ocena"><span>Ocena:</span>${przyciski}
        <label><input type="checkbox" id="blad" ${o.blad ? "checked" : ""}> błąd merytoryczny (−1 poziom już uwzględniony)</label></div>
      <textarea id="komentarz" placeholder="Komentarz (opcjonalnie: jaki błąd, czego brakuje)">${esc(o.komentarz || "")}</textarea>
    </section>`;
  document.getElementById("komentarz").addEventListener("input", ev => { ocena(odp.id).komentarz = ev.target.value; zapiszLS(); });
  document.getElementById("blad").addEventListener("change", ev => { ocena(odp.id).blad = ev.target.checked; zapiszLS(); });
  rysujListe();
}

function idz(i) {
  if (i < 0 || i >= LISTA.length) return;
  zaliczCzas(); zapiszLS();
  biezacy = i; rysuj(); window.scrollTo(0, 0);
}
function nastepnaNieoceniona() {
  for (let k = 1; k <= LISTA.length; k++) {
    const i = (biezacy + k) % LISTA.length;
    if (!gotowe(LISTA[i].id)) { idz(i); return; }
  }
  komunikat("Wszystkie odpowiedzi są ocenione.");
}
function ustaw(v) {
  zaliczCzas();
  const o = ocena(LISTA[biezacy].id);
  o.ocena = v; o.czas = new Date().toISOString();
  zapiszLS(); rysuj();
}
function nazwaPliku() {
  const imie = (stan.oceniajacy || "oceniajacy").normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/ł/g, "l").replace(/Ł/g, "L").replace(/[^A-Za-z0-9_-]+/g, "_");
  return "k5_oceny_" + imie + ".json";
}
function pobierz() {
  zaliczCzas(); zapiszLS();
  const dane = { sygnatura: SYGNATURA, plik_klucza: PLIK_KLUCZA, oceniajacy: stan.oceniajacy,
                 zapisano: new Date().toISOString(), liczba_odpowiedzi: LISTA.length, oceny: stan.oceny };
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
      if (d.sygnatura !== SYGNATURA) { komunikat("Ten plik ocen pochodzi z innej strony oceny (inna sygnatura) – nie wczytano."); return; }
      stan = { oceniajacy: d.oceniajacy || "", oceny: d.oceny || {} };
      document.getElementById("oceniajacy").value = stan.oceniajacy;
      zapiszLS(); rysuj(); komunikat("Wczytano oceny z pliku " + plik.name + ".");
    } catch (e) { komunikat("Nie udało się odczytać pliku: " + e.message); }
  };
  r.readAsText(plik);
}

document.getElementById("lista").addEventListener("click", ev => { const b = ev.target.closest("button"); if (b) idz(+b.dataset.i); });
document.getElementById("widok").addEventListener("click", ev => { const b = ev.target.closest(".ocena button"); if (b) ustaw(+b.dataset.ocena); });
document.getElementById("poprzednia").onclick = () => idz(biezacy - 1);
document.getElementById("nastepna").onclick = () => idz(biezacy + 1);
document.getElementById("nastepna-nieoceniona").onclick = nastepnaNieoceniona;
document.getElementById("pobierz").onclick = pobierz;
document.getElementById("wczytaj").onclick = () => document.getElementById("plik").click();
document.getElementById("plik").onchange = ev => { if (ev.target.files[0]) wczytajPlik(ev.target.files[0]); ev.target.value = ""; };
document.getElementById("przelacz-md").onclick = ev => { markdown = !markdown; ev.target.textContent = markdown ? "Surowy tekst" : "Markdown"; rysuj(); };
document.getElementById("oceniajacy").addEventListener("input", ev => { stan.oceniajacy = ev.target.value.trim(); zapiszLS(); rysujListe(); });
document.addEventListener("visibilitychange", () => { if (document.hidden) { zaliczCzas(); zapiszLS(); } else tStart = performance.now(); });
window.addEventListener("beforeunload", () => { zaliczCzas(); zapiszLS(); });
document.addEventListener("keydown", ev => {
  if (ev.target.matches("input[type=text], textarea") || ev.ctrlKey || ev.metaKey || ev.altKey) return;
  const k = ev.key.toLowerCase();
  if (k === "arrowleft") idz(biezacy - 1);
  else if (k === "arrowright") idz(biezacy + 1);
  else if (k === "n") nastepnaNieoceniona();
  else if (k === "e") { const o = ocena(LISTA[biezacy].id); o.blad = !o.blad; zapiszLS(); rysuj(); }
  else if (["0", "1", "2", "3"].includes(k)) ustaw(+k);
});

wczytajLS();
document.getElementById("oceniajacy").value = stan.oceniajacy || "";
if (!Object.keys(stan.oceny).length) document.getElementById("instrukcja").open = true;
const pierwsza = LISTA.findIndex(x => !gotowe(x.id));
biezacy = pierwsza >= 0 ? pierwsza : 0;
rysuj();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
