#!/usr/bin/env python3
"""
E2 - błędy językowe w odpowiedziach otwartych (K4, K5, K6): LanguageTool z regułami dla polskiego,
uruchamiany lokalnie. Metryka: liczba błędów na 100 słów. Decyzje metodyczne: docs/e2-jakosc.md, W27
(ustalone przed policzeniem wyników).

Metodyka:
  - Teksty: ostateczne odpowiedzi modeli, bez tekstu myślenia Q4T. K6: obie tury rozmowy razem.
    K4 i K6 z przebiegu głównego, K5 z przebiegu z limitem 3072 (W25). Pomijane: odpowiedzi puste
    (myślenie zużyło limit) i z błędem generowania.
  - K4: pomijane zadania, których reguły wymuszają tekst niezgodny z ortografią albo niebędący prozą
    (REGULY_WYKLUCZAJACE_K4: wielkie litery, małe litery, bez przecinków, JSON) - 7 z 20 zadań.
  - Przygotowanie tekstu: usunięte bloki kodu, kod w linii, wzory LaTeX, adresy URL, znaczniki HTML
    i Markdown (nagłówki, pogrubienia, punkty list, separatory, tabele: każda komórka osobno); każda
    linia to osobny akapit. Mierzymy język, nie formatowanie (nawyki formatowania modeli są różne, K4).
    Cudzysłowy podwójne („ ” “ ‟ « » ") ujednolicone do " (W27b): zapis „tekst" (otwierający polski,
    zamykający prosty) LanguageTool zgłasza jako dwa niesparowane znaki (PL_UNPAIRED_BRACKETS, kategoria
    PUNCTUATION) i dodatkowo zgłasza domknięte nawiasy, w których stoi taki cytat. To kształt znaku,
    czyli typografia, którą wykluczamy. Styl cudzysłowów jest liczony osobno z oryginału (`cudzyslowy`).
  - Klasyfikacja dopasowań według kategorii LanguageTool (GRUPY_KATEGORII):
      pisownia      SPELLING, TYPOS, PRAWDOPODOBNE_LITEROWKI, CASING, PHONETICS
      gramatyka     GRAMMAR, GENDER, SYNTAX, WORD_ORDER, MISC
      leksyka       STYLE (błędy leksykalne), REDUNDANCY (pleonazmy), CONFUSED_WORDS (frazeologia)
      interpunkcja  PUNCTUATION
      pominięte     TYPOGRAPHY, NUMBERS, SEMANTICS (wyrazy modne), typ „whitespace”,
                    UPPERCASE_SENTENCE_START (punkt listy pisany małą literą to norma, a po rozbiciu list
                    na akapity reguła by go zgłaszała), PL_WORD_REPEAT (powtórzenia: styl)
    Wynik główny: błędy = pisownia + gramatyka + leksyka + interpunkcja, na 100 słów.
  - Pisownia a słownictwo techniczne: słownik LanguageTool nie zna skrótów i nazw (NVR, RTSP, Hikvision).
    Zgłoszenia reguł pisowni (REGULY_PISOWNI) są pomijane, gdy token ma cyfrę, co najmniej 2 wielkie
    litery (skróty: PoE, VLAN-u), znak z . / _ @ : \\ (adresy, ścieżki) albo występuje w poleceniu tego
    zadania (imiona i nazwy z MT-Bench, celowe błędy w tekście do poprawienia), oraz gdy token jest
    w słowniku dziedzinowym data/e2/lt_slownik.txt. Słownik powstaje ze ślepej listy (`slowa`):
    zgłoszone słowa z liczbą wystąpień, bez informacji, która konfiguracja je napisała. Do słownika
    trafiają poprawnie zapisane nazwy własne, terminy i utarty żargon IT; literówki, wyrazy nieistniejące,
    kalki i wtrącenia obcojęzyczne spoza żargonu zostają błędami.
  - Kontrola odporności: ten sam wynik bez słownika i bez żadnych wyjątków pisowni (warianty).
  - Statystyka: wskaźnik zbiorczy (suma błędów / suma słów × 100) z 95% CI bootstrap (10 000 losowań
    odpowiedzi w obrębie kategorii K4/K5/K6, seed 42); mediana wskaźnika odpowiedzi; odsetek odpowiedzi
    z co najmniej jednym błędem. Pary konfiguracji na tych samych zadaniach: bilans zadań z mniejszym
    wskaźnikiem i dokładny test Wilcoxona różnic wskaźników (jak w K5).

Wymagania: Java 17+ (np. winget install EclipseAdoptium.Temurin.21.JRE), pakiet language_tool_python
(requirements.txt). Przy pierwszym uruchomieniu pakiet pobiera LanguageTool 6.8 (~260 MB, suma SHA-256
sprawdzana z manifestem pakietu) do ~/.cache/language_tool_python (zmiana: zmienna LTP_PATH).

Uruchomienie (aktywne .venv, folder oesk):
  1. python benchmark/e2_languagetool.py sprawdz
       -> results/e2_lt_<data>_surowe.jsonl  (tekst po przygotowaniu i wszystkie dopasowania LanguageTool)
       -> results/e2_lt_<data>_meta.json
  2. python benchmark/e2_languagetool.py slowa results/e2_lt_<data>_surowe.jsonl
       -> results/e2_lt_<data>_slowa.csv     (ślepa lista do słownika dziedzinowego)
  3. python benchmark/e2_languagetool.py wyniki results/e2_lt_<data>_surowe.jsonl
       -> results/e2_lt_<data>_wyniki.csv     (konfiguracje, kategorie, pary, warianty)
       -> results/e2_lt_<data>_odpowiedzi.csv (jeden wiersz = jedna odpowiedź)
       -> results/e2_lt_<data>_bledy.csv      (jeden wiersz = jeden policzony błąd)
  Porównanie dwóch przebiegów (np. Windows i inny komputer): python benchmark/e2_languagetool.py
  porownaj A_surowe.jsonl B_surowe.jsonl
"""

import argparse
import csv
import hashlib
import json
import platform
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from e2_jakosc import KATALOG_WYNIKOW, KATALOG_ZADAN, KONFIGURACJE_E2, KORZEN, wczytaj_jsonl
from e2_k5_ocena import PARY, wilcoxon_dokladny

SEED = 42
LOSOWANIA_BOOTSTRAP = 10_000
JEZYK = "pl-PL"
WERSJA_LT = "6.8"
KATEGORIE = ["K4", "K5", "K6"]

# Źródła odpowiedzi: plik -> kategorie z tego pliku (K5 z limitem 3072, W25; K5 z limitem 1024
# w pliku głównym nie jest oceniany).
DOMYSLNE_ZRODLA = [
    ("results/e2_20261124_190051_odpowiedzi.jsonl", ["K4", "K6"]),
    ("results/e2_20261128_223952_odpowiedzi.jsonl", ["K5"]),
]
REGULY_WYKLUCZAJACE_K4 = {"wielkie_litery", "male_litery", "bez_przecinkow", "json_obiekt", "json_lista"}
PLIK_SLOWNIKA = KATALOG_ZADAN / "lt_slownik.txt"

GRUPY = ["pisownia", "gramatyka", "leksyka", "interpunkcja"]
GRUPY_KATEGORII = {
    "SPELLING": "pisownia", "TYPOS": "pisownia", "PRAWDOPODOBNE_LITEROWKI": "pisownia",
    "CASING": "pisownia", "PHONETICS": "pisownia",
    "GRAMMAR": "gramatyka", "GENDER": "gramatyka", "SYNTAX": "gramatyka", "WORD_ORDER": "gramatyka",
    "MISC": "gramatyka",
    "STYLE": "leksyka", "REDUNDANCY": "leksyka", "CONFUSED_WORDS": "leksyka",
    "PUNCTUATION": "interpunkcja",
    "TYPOGRAPHY": "pominiete", "NUMBERS": "pominiete", "SEMANTICS": "pominiete",
}
POMIJANE_REGULY = {"UPPERCASE_SENTENCE_START", "PL_WORD_REPEAT"}
REGULY_PISOWNI = {"MORFOLOGIK_RULE_PL_PL", "NIETYPOWA_KOMBINACJA_DUZYCH_I_MALYCH_LITER"}
WARIANTY = {  # nazwa -> (wyjątki automatyczne, słownik)
    "glowny": (True, True),
    "bez_slownika": (True, False),
    "bez_wyjatkow": (False, False),
}

SLOWO = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*")


# ---------------------------------------------------------------------------
# Przygotowanie tekstu
# ---------------------------------------------------------------------------
BLOK_KODU = re.compile(r"```.*?(?:```|\Z)", re.S)
KOD_W_LINII = re.compile(r"`[^`\n]*`")
LATEX_BLOK = re.compile(r"\$\$.*?\$\$|\\\[.*?\\\]", re.S)
LATEX_W_LINII = re.compile(r"\$[^$\n]+\$|\\\(.*?\\\)")
BOXED = re.compile(r"\\boxed\{([^{}]*)\}")
POLECENIE_LATEX = re.compile(r"\\[a-zA-Z]+\*?")
URL = re.compile(r"https?://\S+|www\.\S+")
HTML = re.compile(r"</?[a-zA-Z][^>]*>")
SEPARATOR = re.compile(r"[-*_=|:+\s]{3,}")
NAGLOWEK = re.compile(r"^#{1,6}\s*")
CYTAT = re.compile(r"^(?:>\s*)+")
PUNKT_LISTY = re.compile(r"^(?:[-*+•–]|\d{1,3}[.)])\s+")
KURSYWA = re.compile(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])")
CUDZYSLOWY = re.compile("[\u201e\u201d\u201c\u201f\u00ab\u00bb]")  # „ ” “ ‟ « »
ZNAKI_CUDZYSLOWU = {"„": "\u201e", "”": "\u201d", "“": "\u201c", '"': '"', "«": "\u00ab", "»": "\u00bb"}


def przygotuj_tekst(tekst: str) -> str:
    """Odpowiedź modelu -> sama proza dla LanguageTool (każda linia i komórka tabeli osobnym akapitem)."""
    t = BLOK_KODU.sub("\n", tekst or "")
    t = BOXED.sub(r"\1", t)
    t = LATEX_BLOK.sub(" ", t)
    t = LATEX_W_LINII.sub(" ", t)
    t = KOD_W_LINII.sub(" ", t)
    t = URL.sub(" ", t)
    t = HTML.sub(" ", t)
    t = POLECENIE_LATEX.sub(" ", t).replace("{", " ").replace("}", " ")
    t = CUDZYSLOWY.sub('"', t)
    akapity = []
    for linia in t.splitlines():
        s = linia.strip()
        if not s or SEPARATOR.fullmatch(s):
            continue
        komorki = [k for k in s.strip("|").split("|")] if s.count("|") >= 2 else [s]
        for k in komorki:
            k = CYTAT.sub("", k.strip())
            k = NAGLOWEK.sub("", k)
            k = PUNKT_LISTY.sub("", k)
            k = k.replace("**", "").replace("__", "")
            k = KURSYWA.sub(r"\1", k)
            k = re.sub(r"[ \t]{2,}", " ", k).strip()
            if k and not SEPARATOR.fullmatch(k) and SLOWO.search(k):
                akapity.append(k)
    return "\n\n".join(akapity)


def liczba_slow(tekst: str) -> int:
    return len(SLOWO.findall(tekst))


def fragment_utf16(tekst: str, offset: int, dlugosc: int) -> str:
    """LanguageTool (Java) podaje pozycje w jednostkach UTF-16; emoji zajmują dwie."""
    b = tekst.encode("utf-16-le")
    return b[2 * offset:2 * (offset + dlugosc)].decode("utf-16-le", errors="replace")


# ---------------------------------------------------------------------------
# Klasyfikacja dopasowań
# ---------------------------------------------------------------------------
def wczytaj_slownik(plik: Path = PLIK_SLOWNIKA) -> dict:
    """słowo (małymi literami) -> sekcja ([nazwy], [terminy], [obce]); komentarze po #."""
    if not plik.exists():
        return {}
    slowa, sekcja = {}, None
    for linia in plik.read_text(encoding="utf-8").splitlines():
        linia = linia.split("#", 1)[0].strip()
        if linia.startswith("[") and linia.endswith("]"):
            sekcja = linia[1:-1]
        elif linia:
            for slowo in linia.split():
                slowa[slowo.lower()] = sekcja
    return slowa


def slowa_polecen():
    """id zadania -> zbiór słów (małymi literami) z polecenia; K6: obie tury."""
    wynik = {}
    for kat in KATEGORIE:
        for l in (KATALOG_ZADAN / f"{kat.lower()}.jsonl").read_text(encoding="utf-8").splitlines():
            if l.strip():
                z = json.loads(l)
                tekst = z.get("prompt") or "\n".join(z.get("tury", []))
                wynik[z["id"]] = {x.lower() for x in SLOWO.findall(tekst)}
    return wynik


def grupa(dop: dict) -> str:
    if dop["regula"] in POMIJANE_REGULY or dop["typ"] == "whitespace":
        return "pominiete"
    if dop["kategoria"] in GRUPY_KATEGORII:
        return GRUPY_KATEGORII[dop["kategoria"]]
    # kategoria spoza listy (np. z nowszej wersji LanguageTool): według typu, raportowana w wynikach
    return {"misspelling": "pisownia", "grammar": "gramatyka"}.get(dop["typ"], "pominiete")


def wyjatek_pisowni(dop: dict, slownik, automatyczne=True, ze_slownikiem=True, slowa_polecenia=frozenset()):
    """Powód pominięcia zgłoszenia pisowni albo None (zgłoszenie liczone jako błąd)."""
    if dop["regula"] not in REGULY_PISOWNI:
        return None
    token = dop["fragment"]
    if automatyczne:
        if token.lower() in slowa_polecenia:
            return "z_polecenia"
        if any(c.isdigit() for c in token):
            return "cyfra"
        if sum(c.isupper() for c in token) >= 2:
            return "skrot"
        if any(c in "./_@:\\" for c in token):
            return "identyfikator"
    if ze_slownikiem and token.lower() in slownik:
        return "slownik"
    return None


def policz_bledy(dopasowania, slownik, automatyczne=True, ze_slownikiem=True, slowa_polecenia=frozenset()):
    """-> (Counter grup, lista policzonych dopasowań z polem 'grupa')."""
    licznik, policzone = Counter(), []
    for d in dopasowania:
        g = grupa(d)
        if g == "pominiete" or wyjatek_pisowni(d, slownik, automatyczne, ze_slownikiem, slowa_polecenia):
            licznik["pominiete"] += 1
            continue
        licznik[g] += 1
        policzone.append({**d, "grupa": g})
    return licznik, policzone


# ---------------------------------------------------------------------------
# Zbieranie odpowiedzi
# ---------------------------------------------------------------------------
def sha1_pliku(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()


def zadania_wykluczone_k4():
    wykl = {}
    for l in (KATALOG_ZADAN / "k4.jsonl").read_text(encoding="utf-8").splitlines():
        if not l.strip():
            continue
        z = json.loads(l)
        typy = {r["typ"] for r in z["ocena"]["reguly"]} & REGULY_WYKLUCZAJACE_K4
        if typy:
            wykl[z["id"]] = sorted(typy)
    return wykl


def tekst_odpowiedzi(w: dict) -> str:
    if w.get("tury"):  # K6: obie tury, bez myślenia
        return "\n\n".join((t.get("odpowiedz") or "") for t in w["tury"])
    return w.get("odpowiedz") or ""


def zbierz_odpowiedzi(zrodla):
    wykl = zadania_wykluczone_k4()
    wiersze, widziane = [], set()
    for plik, kategorie in zrodla:
        for w in wczytaj_jsonl(KORZEN / plik):
            if w["kategoria"] not in kategorie:
                continue
            klucz = (w["kategoria"], w["id"], w["konfiguracja"])
            if klucz in widziane:
                sys.exit(f"Powtórzona odpowiedź {klucz} w źródłach - sprawdź pliki.")
            widziane.add(klucz)
            tekst = tekst_odpowiedzi(w)
            pominieta = None
            if w.get("blad"):
                pominieta = "blad_generowania"
            elif w["id"] in wykl:
                pominieta = "k4_regula_" + "+".join(wykl[w["id"]])
            elif not tekst.strip():
                pominieta = "pusta"
            wiersze.append({"kategoria": w["kategoria"], "id": w["id"], "konfiguracja": w["konfiguracja"],
                            "plik": plik, "sha1_zadania": w.get("sha1_zadania"), "ucieta": w.get("ucieta"),
                            "tekst_oryginalny": tekst, "pominieta": pominieta})
    return wiersze, wykl


# ---------------------------------------------------------------------------
# sprawdz: LanguageTool na wszystkich odpowiedziach
# ---------------------------------------------------------------------------
def wersja_javy():
    java = shutil.which("java")
    if not java:
        return None
    wynik = subprocess.run([java, "-version"], capture_output=True, text=True)
    linie = [l for l in (wynik.stderr + wynik.stdout).splitlines() if "version" in l.lower()]
    return linie[0].strip() if linie else "?"


def dopasowania_z_odpowiedzi(tekst: str, dane: dict):
    wynik = []
    for m in dane["matches"]:
        r = m["rule"]
        wynik.append({
            "regula": r["id"], "kategoria": r["category"]["id"], "typ": r.get("issueType"),
            "offset": m["offset"], "dlugosc": m["length"],
            "fragment": fragment_utf16(tekst, m["offset"], m["length"]),
            "komunikat": m["message"],
            "kontekst": m["context"]["text"],
            "propozycje": [x["value"] for x in m.get("replacements", [])[:3]],
        })
    return wynik


def sprawdz(args):
    try:
        import language_tool_python
        import requests
    except ImportError:
        sys.exit("Brak pakietu language_tool_python: pip install -r requirements.txt")
    java = wersja_javy()
    if not java:
        sys.exit("Brak Javy. LanguageTool 6.8 wymaga Javy 17+: winget install EclipseAdoptium.Temurin.21.JRE "
                 "(potem nowy terminal).")
    zrodla = [(p, k.split(",")) for p, k in (z.split(":") for z in args.zrodla)] if args.zrodla else DOMYSLNE_ZRODLA
    odpowiedzi, wykl = zbierz_odpowiedzi(zrodla)
    do_sprawdzenia = [o for o in odpowiedzi if not o["pominieta"]]
    print(f"Odpowiedzi: {len(odpowiedzi)}, do sprawdzenia: {len(do_sprawdzenia)}, "
          f"pominięte: {Counter(o['pominieta'] for o in odpowiedzi if o['pominieta'])}")
    print(f"Java: {java}")

    stempel = datetime.now().strftime("%Y%m%d_%H%M%S") + (f"_{args.etykieta}" if args.etykieta else "")
    baza = KATALOG_WYNIKOW / f"e2_lt_{stempel}"
    plik_surowe, plik_meta = Path(f"{baza}_surowe.jsonl"), Path(f"{baza}_meta.json")
    start = time.time()
    try:
        tool = language_tool_python.LanguageTool(JEZYK, language_tool_download_version=WERSJA_LT)
    except Exception as e:  # brak Javy w PATH, zła wersja, brak sieci przy pierwszym pobraniu
        sys.exit(f"Nie udało się uruchomić LanguageTool {WERSJA_LT}: {e}")
    adres = urllib.parse.urljoin(tool.url, "check")
    oprogramowanie = None
    try:
        with open(plik_surowe, "w", encoding="utf-8") as f:
            for i, o in enumerate(odpowiedzi, 1):
                wiersz = {k: v for k, v in o.items() if k != "tekst_oryginalny"}
                if not o["pominieta"]:
                    tekst = przygotuj_tekst(o["tekst_oryginalny"])
                    t0 = time.time()
                    r = requests.post(adres, data={"text": tekst, "language": JEZYK}, timeout=300)
                    r.raise_for_status()
                    dane = r.json()
                    oprogramowanie = oprogramowanie or dane.get("software")
                    wiersz.update({
                        "tekst": tekst, "sha1_tekstu": hashlib.sha1(tekst.encode("utf-8")).hexdigest(),
                        "slowa": liczba_slow(tekst), "znaki_oryginalu": len(o["tekst_oryginalny"]),
                        "cudzyslowy": {n: o["tekst_oryginalny"].count(z) for n, z in ZNAKI_CUDZYSLOWU.items()},
                        "czas_s": round(time.time() - t0, 3),
                        "dopasowania": dopasowania_z_odpowiedzi(tekst, dane),
                    })
                f.write(json.dumps(wiersz, ensure_ascii=False) + "\n")
                if i % 20 == 0 or i == len(odpowiedzi):
                    print(f"  {i}/{len(odpowiedzi)}")
    finally:
        tool.close()

    try:
        from importlib.metadata import version
        wersja_ltp = version("language_tool_python")
    except Exception:
        wersja_ltp = None
    try:
        from language_tool_python.download_lt import EXPECTED_DOWNLOAD_SHA256
        sha_lt = EXPECTED_DOWNLOAD_SHA256.get(WERSJA_LT)
    except Exception:
        sha_lt = None
    meta = {
        "skrypt": "e2_languagetool.py", "data": datetime.now().isoformat(timespec="seconds"),
        "czas_s": round(time.time() - start, 1),
        "languagetool": {"wersja": WERSJA_LT, "sha256_zip": sha_lt, "jezyk": JEZYK, "serwer": oprogramowanie},
        "language_tool_python": wersja_ltp, "java": java,
        "python": sys.version.split()[0], "system": platform.platform(),
        "zrodla": [{"plik": p, "kategorie": k, "sha1": sha1_pliku(KORZEN / p)} for p, k in zrodla],
        "zadania_wykluczone_k4": wykl,
        "odpowiedzi": len(odpowiedzi), "sprawdzone": len(do_sprawdzenia),
        "pominiete": dict(Counter(o["pominieta"] for o in odpowiedzi if o["pominieta"])),
    }
    plik_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Zapisano: {plik_surowe.name}, {plik_meta.name} ({meta['czas_s']} s)")


# ---------------------------------------------------------------------------
# slowa: ślepa lista zgłoszeń pisowni do słownika dziedzinowego
# ---------------------------------------------------------------------------
def wczytaj_surowe(plik):
    return wczytaj_jsonl(plik)


def slowa(args):
    wiersze = [w for w in wczytaj_surowe(args.surowe) if not w["pominieta"]]
    slownik, polecenia = wczytaj_slownik(), slowa_polecen()
    licznik, odpowiedzi, konteksty = Counter(), defaultdict(set), {}
    for w in wiersze:
        for d in w["dopasowania"]:
            if d["regula"] not in REGULY_PISOWNI or grupa(d) == "pominiete":
                continue
            if wyjatek_pisowni(d, slownik, True, False, polecenia.get(w["id"], frozenset())):
                continue
            klucz = d["fragment"].lower()
            licznik[klucz] += 1
            odpowiedzi[klucz].add((w["kategoria"], w["id"], w["konfiguracja"]))
            konteksty.setdefault(klucz, d["kontekst"])
    plik = Path(args.surowe.replace("_surowe.jsonl", "_slowa.csv"))
    with open(plik, "w", encoding="utf-8", newline="") as f:
        z = csv.writer(f, delimiter=";")
        z.writerow(["slowo", "wystapienia", "odpowiedzi", "w_slowniku", "przyklad_kontekstu"])
        for s, n in sorted(licznik.items(), key=lambda x: (-x[1], x[0])):
            z.writerow([s, n, len(odpowiedzi[s]), "tak" if s in slownik else "", konteksty[s]])
    print(f"{len(licznik)} różnych słów, {sum(licznik.values())} zgłoszeń -> {plik.name} "
          f"(bez informacji o konfiguracji; słownik: {PLIK_SLOWNIKA.relative_to(KORZEN)})")


# ---------------------------------------------------------------------------
# wyniki
# ---------------------------------------------------------------------------
def bootstrap_wskaznik(pozycje, seed=SEED, n=LOSOWANIA_BOOTSTRAP):
    """pozycje: lista (kategoria, bledy, slowa). Losowanie odpowiedzi w obrębie kategorii."""
    if not pozycje:
        return None, None
    po_kat = defaultdict(list)
    for kat, b, s in pozycje:
        po_kat[kat].append((b, s))
    los = random.Random(seed)
    wyniki = []
    for _ in range(n):
        b = s = 0
        for lista in po_kat.values():
            for bb, ss in los.choices(lista, k=len(lista)):
                b += bb
                s += ss
        wyniki.append(100 * b / s if s else 0.0)
    wyniki.sort()
    return round(wyniki[int(0.025 * n)], 2), round(wyniki[int(0.975 * n) - 1], 2)


def mediana(x):
    x = sorted(x)
    if not x:
        return None
    k = len(x) // 2
    return x[k] if len(x) % 2 else (x[k - 1] + x[k]) / 2


def analiza(wiersze, slownik, automatyczne, ze_slownikiem, polecenia):
    """-> {(konf, kategoria): {id: dane odpowiedzi}}"""
    wynik = defaultdict(dict)
    for w in wiersze:
        licznik, policzone = policz_bledy(w["dopasowania"], slownik, automatyczne, ze_slownikiem,
                                          polecenia.get(w["id"], frozenset()))
        bledy = sum(licznik[g] for g in GRUPY)
        wynik[(w["konfiguracja"], w["kategoria"])][w["id"]] = {
            "slowa": w["slowa"], "bledy": bledy, **{g: licznik[g] for g in GRUPY},
            "pominiete": licznik["pominiete"], "policzone": policzone,
            "wskaznik": 100 * bledy / w["slowa"] if w["slowa"] else None,
        }
    return wynik


def odpowiedzi_zakresu(dane, konf, zakres):
    kategorie = KATEGORIE if zakres == "razem" else [zakres]
    return {(k, i): o for k in kategorie for i, o in dane.get((konf, k), {}).items() if o["slowa"]}


def wiersz_konfiguracji(dane, konf, zakres, wariant):
    odp = odpowiedzi_zakresu(dane, konf, zakres)
    slowa_suma = sum(o["slowa"] for o in odp.values())
    bledy = sum(o["bledy"] for o in odp.values())
    ci = bootstrap_wskaznik([(k, o["bledy"], o["slowa"]) for (k, _), o in odp.items()])
    return {
        "typ": "konfiguracja", "wariant": wariant, "zakres": zakres, "konfiguracja": konf,
        "odpowiedzi": len(odp), "slowa": slowa_suma, "bledy": bledy,
        "na_100_slow": round(100 * bledy / slowa_suma, 2) if slowa_suma else None,
        "ci_dol": ci[0], "ci_gora": ci[1],
        **{f"{g}_na_100": round(100 * sum(o[g] for o in odp.values()) / slowa_suma, 2) if slowa_suma else None
           for g in GRUPY},
        "mediana_odpowiedzi": round(mediana([o["wskaznik"] for o in odp.values()]), 2) if odp else None,
        "odsetek_z_bledem": round(100 * sum(1 for o in odp.values() if o["bledy"]) / len(odp), 1) if odp else None,
        "srednio_slow": round(slowa_suma / len(odp)) if odp else None,
    }


def wiersz_pary(dane, para, zakres, wariant):
    x, y = para.split(":")
    ox, oy = odpowiedzi_zakresu(dane, x, zakres), odpowiedzi_zakresu(dane, y, zakres)
    wspolne = sorted(set(ox) & set(oy))
    roznice = [ox[k]["wskaznik"] - oy[k]["wskaznik"] for k in wspolne]
    return {
        "typ": "para", "wariant": wariant, "zakres": zakres, "konfiguracja": para, "odpowiedzi": len(wspolne),
        "x_mniej_bledow": sum(1 for d in roznice if d < 0), "remis": sum(1 for d in roznice if d == 0),
        "y_mniej_bledow": sum(1 for d in roznice if d > 0),
        "srednia_roznica": round(sum(roznice) / len(roznice), 2) if roznice else None,
        "p_wilcoxon": wilcoxon_dokladny([round(d, 9) for d in roznice]) if roznice else None,
    }


def pokaz(klucz, wartosc):
    return "<0.0001" if klucz == "p_wilcoxon" and wartosc == 0 else str(wartosc)


def drukuj_tabele(wiersze, kolumny, naglowki):
    szer = [max(len(n), *(len(pokaz(k, w.get(k, ""))) for w in wiersze)) for k, n in zip(kolumny, naglowki)]
    print("  ".join(n.ljust(s) for n, s in zip(naglowki, szer)))
    for w in wiersze:
        print("  ".join(pokaz(k, w.get(k, "")).ljust(s) for k, s in zip(kolumny, szer)))


def wyniki(args):
    wszystkie = wczytaj_surowe(args.surowe)
    wiersze = [w for w in wszystkie if not w["pominieta"]]
    slownik, polecenia = wczytaj_slownik(), slowa_polecen()
    baza = args.surowe.replace("_surowe.jsonl", "")
    print(f"Odpowiedzi sprawdzone: {len(wiersze)}; pominięte: "
          f"{dict(Counter(w['pominieta'] for w in wszystkie if w['pominieta']))}; słownik: {len(slownik)} słów")
    nieznane = Counter(d["kategoria"] for w in wiersze for d in w["dopasowania"]
                       if d["kategoria"] not in GRUPY_KATEGORII)
    if nieznane:
        print(f"UWAGA: kategorie spoza GRUPY_KATEGORII (przypisane według typu): {dict(nieznane)}")

    tabela, dane_glowne = [], None
    for wariant, (automatyczne, ze_slownikiem) in WARIANTY.items():
        dane = analiza(wiersze, slownik, automatyczne, ze_slownikiem, polecenia)
        if wariant == "glowny":
            dane_glowne = dane
        for zakres in ["razem"] + KATEGORIE:
            tabela += [wiersz_konfiguracji(dane, k, zakres, wariant) for k in KONFIGURACJE_E2]
            tabela += [wiersz_pary(dane, p, zakres, wariant) for p in PARY]

    kol_k = ["zakres", "konfiguracja", "odpowiedzi", "slowa", "na_100_slow", "ci_dol", "ci_gora",
             "pisownia_na_100", "gramatyka_na_100", "leksyka_na_100", "interpunkcja_na_100",
             "mediana_odpowiedzi", "odsetek_z_bledem"]
    nag_k = ["zakres", "konf", "n", "słowa", "błędy/100", "CI-", "CI+", "pis.", "gram.", "leks.", "interp.",
             "mediana", "%z_bł."]
    kol_p = ["zakres", "konfiguracja", "odpowiedzi", "x_mniej_bledow", "remis", "y_mniej_bledow",
             "srednia_roznica", "p_wilcoxon"]
    nag_p = ["zakres", "para X:Y", "n", "X mniej", "remis", "Y mniej", "śr. różnica", "p"]
    print("\nWynik główny (błędy na 100 słów; wyjątki automatyczne + słownik):")
    drukuj_tabele([w for w in tabela if w["typ"] == "konfiguracja" and w["wariant"] == "glowny"], kol_k, nag_k)
    print("\nPary na tych samych zadaniach (wynik główny):")
    drukuj_tabele([w for w in tabela if w["typ"] == "para" and w["wariant"] == "glowny"], kol_p, nag_p)
    for wariant in list(WARIANTY)[1:]:
        print(f"\nKontrola odporności - wariant {wariant} (razem):")
        drukuj_tabele([w for w in tabela if w["wariant"] == wariant and w["zakres"] == "razem"
                       and w["typ"] == "konfiguracja"], kol_k, nag_k)
        drukuj_tabele([w for w in tabela if w["wariant"] == wariant and w["zakres"] == "razem"
                       and w["typ"] == "para"], kol_p, nag_p)

    if all("cudzyslowy" in w for w in wiersze):
        print("\nTypografia (poza wynikiem): znaki cudzysłowu podwójnego w oryginalnych odpowiedziach")
        for konf in KONFIGURACJE_E2:
            c = Counter()
            for w in wiersze:
                if w["konfiguracja"] == konf:
                    c.update(w["cudzyslowy"])
            otw, zam, prosty = c["„"], c["”"] + c["“"], c['"']
            bez_pary = max(0, otw - zam)
            opis = f"; „ bez pary ” lub “: {bez_pary} ({100 * bez_pary / otw:.0f}%)" if otw else ""
            print(f"  {konf}: „ {otw}, ” lub “ {zam}, prosty {prosty}, « » {c['«'] + c['»']}{opis}")
    print("\nNajczęstsze policzone reguły (wynik główny):")
    for konf in KONFIGURACJE_E2:
        reguly = Counter(d["regula"] for kat in KATEGORIE for o in dane_glowne.get((konf, kat), {}).values()
                         for d in o["policzone"])
        print(f"  {konf}: " + ", ".join(f"{r} {n}" for r, n in reguly.most_common(6)))

    kolumny = list(dict.fromkeys(k for w in tabela for k in w))
    with open(f"{baza}_wyniki.csv", "w", encoding="utf-8", newline="") as f:
        z = csv.DictWriter(f, fieldnames=kolumny, delimiter=";")
        z.writeheader()
        z.writerows(tabela)
    with open(f"{baza}_odpowiedzi.csv", "w", encoding="utf-8", newline="") as f:
        z = csv.writer(f, delimiter=";")
        z.writerow(["kategoria", "id", "konfiguracja", "slowa", "bledy", *GRUPY, "pominiete_dopasowania",
                    "na_100_slow", "ucieta"])
        ucieta = {(w["kategoria"], w["id"], w["konfiguracja"]): w.get("ucieta") for w in wiersze}
        for (konf, kat), odp in sorted(dane_glowne.items()):
            for i, o in sorted(odp.items()):
                z.writerow([kat, i, konf, o["slowa"], o["bledy"], *(o[g] for g in GRUPY), o["pominiete"],
                            round(o["wskaznik"], 2) if o["wskaznik"] is not None else "", ucieta[(kat, i, konf)]])
    with open(f"{baza}_bledy.csv", "w", encoding="utf-8", newline="") as f:
        z = csv.writer(f, delimiter=";")
        z.writerow(["kategoria", "id", "konfiguracja", "grupa", "regula", "kategoria_lt", "fragment",
                    "komunikat", "kontekst"])
        for (konf, kat), odp in sorted(dane_glowne.items()):
            for i, o in sorted(odp.items()):
                for d in o["policzone"]:
                    z.writerow([kat, i, konf, d["grupa"], d["regula"], d["kategoria"], d["fragment"],
                                d["komunikat"], d["kontekst"]])
    print(f"\nZapisano: {Path(baza).name}_wyniki.csv, _odpowiedzi.csv, _bledy.csv")


# ---------------------------------------------------------------------------
# porownaj: czy dwa przebiegi dały te same dopasowania (odtwarzalność)
# ---------------------------------------------------------------------------
def porownaj(args):
    a = {(w["kategoria"], w["id"], w["konfiguracja"]): w for w in wczytaj_surowe(args.a)}
    b = {(w["kategoria"], w["id"], w["konfiguracja"]): w for w in wczytaj_surowe(args.b)}
    if set(a) != set(b):
        print(f"Różne zbiory odpowiedzi: tylko A {len(set(a) - set(b))}, tylko B {len(set(b) - set(a))}")
    rozne_tekst = rozne_dop = 0
    for k in sorted(set(a) & set(b)):
        if a[k].get("sha1_tekstu") != b[k].get("sha1_tekstu"):
            rozne_tekst += 1
        klucz = lambda w: sorted((d["regula"], d["offset"], d["dlugosc"]) for d in w.get("dopasowania", []))
        if klucz(a[k]) != klucz(b[k]):
            rozne_dop += 1
            if rozne_dop <= 5:
                print(f"  różne dopasowania: {k}")
    print(f"Wspólne odpowiedzi: {len(set(a) & set(b))}; inny tekst po przygotowaniu: {rozne_tekst}; "
          f"inne dopasowania: {rozne_dop}")


def main():
    parser = argparse.ArgumentParser(description="E2 - błędy językowe (LanguageTool) w K4, K5, K6")
    sub = parser.add_subparsers(dest="polecenie", required=True)
    p = sub.add_parser("sprawdz", help="uruchom LanguageTool na zapisanych odpowiedziach")
    p.add_argument("--zrodla", nargs="+", help="plik:K4,K6 ... (domyślnie DOMYSLNE_ZRODLA)")
    p.add_argument("--etykieta", help="dopisek do nazwy plików wyników")
    p = sub.add_parser("slowa", help="ślepa lista słów zgłoszonych jako błąd pisowni")
    p.add_argument("surowe")
    p = sub.add_parser("wyniki", help="błędy na 100 słów, pary, kontrola odporności")
    p.add_argument("surowe")
    p = sub.add_parser("porownaj", help="porównanie dopasowań dwóch przebiegów")
    p.add_argument("a")
    p.add_argument("b")
    args = parser.parse_args()
    if sys.prefix == sys.base_prefix:
        print("UWAGA: skrypt nie działa w .venv - aktywuj środowisko: .venv\\Scripts\\activate")
    {"sprawdz": sprawdz, "slowa": slowa, "wyniki": wyniki, "porownaj": porownaj}[args.polecenie](args)


if __name__ == "__main__":
    main()
