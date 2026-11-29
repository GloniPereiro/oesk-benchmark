#!/usr/bin/env python3
"""
E2 / K5 - ocena odpowiedzi dziedzinowych przez sędziego LLM (Gemini API) według rubryki 0-3. Decyzja: W26.

Metodyka (wzór: ocena pojedynczych odpowiedzi z odpowiedzią wzorcową, MT-Bench, Zheng i in. 2023):
  - Sędzia dostaje DOKŁADNIE to, co oceniający człowiek: dane wbudowane w stronę oceny
    (*_k5_ocena.html) - pytanie, wzorzec, rubrykę 0-3, zasady wspólne i odpowiedź z nazwami modeli
    zastąpionymi „[model]”. Skrypt nie czyta klucza (*_k5_klucz.json): zaślepienie z konstrukcji.
  - Każda odpowiedź oceniana osobno (jedno wywołanie = jedna odpowiedź), bez porównywania z innymi:
    rubryka jest bezwzględna, a pojedyncza odpowiedź w wywołaniu wyklucza skrzywienie pozycją.
  - Wynik w JSON wg schematu: najpierw spełnione elementy rubryki i błędy merytoryczne, potem
    uzasadnienie i ocena 0-3 (już po odjęciu poziomu za błąd, jak u człowieka).
  - Gemini 4 ignoruje temperature, więc ocena nie jest deterministyczna: każda surowa odpowiedź
    sędziego jest zapisywana (wersja modelu, poziom myślenia, SHA-1 instrukcji i promptu, tokeny).
  - Na ekranie nie ma ocen sędziego: człowiek ocenia podzbiór do walidacji, zanim je zobaczy.

Uruchomienie (aktywne .venv, folder oesk, klucz w zmiennej GEMINI_API_KEY):
  python benchmark/e2_sedzia_k5.py results/e2_<data>_k5_ocena.html            # całość (75 wywołań)
  python benchmark/e2_sedzia_k5.py results/e2_<data>_k5_ocena.html --limit 2  # próba
  python benchmark/e2_sedzia_k5.py results/e2_<data>_k5_ocena.html --pokaz-prompt O01
     -> results/e2_<data>_k5_sedzia_<model>_surowe.jsonl  (każde wywołanie, dopisywane od razu)
     -> results/e2_<data>_k5_oceny_<model>.json           (format pliku ze strony: wejście dla „wyniki”)
  Potem: python benchmark/e2_k5_ocena.py wyniki results/e2_<data>_k5_klucz.json \
             results/e2_<data>_k5_oceny_<model>.json results/k5_oceny_<imię>.json
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

from e2_sedzia import MODEL_DOMYSLNY, POZIOM_DOMYSLNY, Przerwij, wczytaj_surowe, wywolaj
from wspolne import sprawdz_venv

WERSJA_PROMPTU = "k5-v1"

# Te same zasady co w instrukcji dla człowieka na stronie oceny (e2_k5_ocena.py) i w docs/k5-pytania.md.
INSTRUKCJA = """Jesteś ekspertem od systemów CCTV i sieci komputerowych. Oceniasz odpowiedź asystenta AI na pytanie dziedzinowe po polsku.

Dostajesz pytanie, wzorzec (poprawne elementy odpowiedzi), rubrykę 0-3 i zasady oceny. Oceń odpowiedź wyłącznie według rubryki i zasad. Ocena jest bezwzględna: porównujesz odpowiedź ze wzorcem, nie z innymi odpowiedziami.

Trafny element spoza wzorca liczy się, jeśli jest merytorycznie poprawny i odpowiada na pytanie. Liczy się treść, nie długość ani formatowanie. Nie zgaduj, jaki model napisał odpowiedź; „[model]” w tekście to zamaskowana nazwa i nie wpływa na ocenę.

Najpierw wypisz elementy rubryki, które odpowiedź spełnia, oraz błędy merytoryczne (twierdzenia nieprawdziwe albo szkodliwe w kontekście pytania). Potem napisz krótkie uzasadnienie (2-4 zdania) i wystaw ocenę 0-3 już po odjęciu 1 poziomu za błąd merytoryczny, zgodnie z zasadami."""

SCHEMAT = {
    "type": "object",
    "properties": {
        "elementy_spelnione": {"type": "array", "items": {"type": "string"}},
        "bledy_merytoryczne": {"type": "array", "items": {"type": "string"}},
        "uzasadnienie": {"type": "string"},
        "ocena": {"type": "integer", "minimum": 0, "maximum": 3},
    },
    "required": ["elementy_spelnione", "bledy_merytoryczne", "uzasadnienie", "ocena"],
}

SHA1_INSTRUKCJI = hashlib.sha1((WERSJA_PROMPTU + INSTRUKCJA + json.dumps(SCHEMAT, sort_keys=True))
                               .encode("utf-8")).hexdigest()[:12]


def wczytaj_strone(plik_html: Path):
    html = plik_html.read_text(encoding="utf-8")
    m_dane = re.search(r"^const DANE = (.*);$", html, re.M)
    m_syg = re.search(r'^const SYGNATURA = "(\w+)";$', html, re.M)
    if not (m_dane and m_syg):
        sys.exit(f"{plik_html}: nie znaleziono danych (to nie jest strona z e2_k5_ocena.py?)")
    return json.loads(m_dane.group(1)), m_syg.group(1)


def zbuduj_prompt(pytanie, odpowiedz, zasady):
    rubryka = "\n".join(f"{k} = {pytanie['rubryka'][k]}" for k in ("3", "2", "1", "0"))
    tekst = odpowiedz["tekst"].strip() or "[pusta odpowiedź]"
    return "\n\n".join([
        "<<<PYTANIE>>>\n" + pytanie["pytanie"],
        "<<<WZORZEC>>>\n" + pytanie["wzorzec"],
        "<<<RUBRYKA>>>\n" + rubryka,
        "<<<ZASADY>>>\n" + "\n".join(f"- {z}" for z in zasady),
        "<<<ODPOWIEDŹ DO OCENY>>>\n" + tekst + "\n<<<KONIEC ODPOWIEDZI>>>",
        "Oceń odpowiedź zgodnie z instrukcją.",
    ])


def odczytaj(odp):
    kandydaci = odp.get("candidates") or []
    if not kandydaci:
        raise ValueError(f"brak odpowiedzi (promptFeedback: {odp.get('promptFeedback')})")
    k = kandydaci[0]
    tekst = "".join(p.get("text", "") for p in (k.get("content") or {}).get("parts", []) if not p.get("thought"))
    if k.get("finishReason") not in (None, "STOP"):
        raise ValueError(f"finishReason={k.get('finishReason')}; tekst: {tekst[:200]}")
    try:
        dane = json.loads(tekst)
    except ValueError:
        m = re.search(r"\{.*\}", tekst, re.S)
        if not m:
            raise ValueError(f"odpowiedź nie jest JSON-em: {tekst[:200]}")
        dane = json.loads(m.group(0))
    ocena = dane.get("ocena")
    if isinstance(ocena, float) and ocena.is_integer():
        ocena = int(ocena)
    if ocena not in (0, 1, 2, 3) or isinstance(ocena, bool):
        raise ValueError(f"niepoprawna ocena {ocena!r}")
    return {"ocena": ocena, "elementy": dane.get("elementy_spelnione") or [],
            "bledy": dane.get("bledy_merytoryczne") or [], "uzasadnienie": (dane.get("uzasadnienie") or "").strip()}


def zapisz_oceny(plik, sygnatura, model, poziom, wpisy, liczba):
    ostatnie = {w["odpowiedz_id"]: w for w in wpisy if not w.get("blad")}
    oceny = {}
    for oid, w in ostatnie.items():
        kom = w["uzasadnienie"]
        if w["bledy"]:
            kom += " Błędy: " + "; ".join(w["bledy"])
        oceny[oid] = {"ocena": w["ocena"], "blad": bool(w["bledy"]), "komentarz": "sędzia LLM; " + kom,
                      "sekundy": w["sekundy"]}
    plik.write_text(json.dumps({
        "sygnatura": sygnatura, "oceniajacy": model, "zapisano": datetime.now().isoformat(timespec="seconds"),
        "liczba_odpowiedzi": liczba, "oceny": oceny,
        "sedzia": {"model": model, "wersje_modelu": sorted({w.get("wersja_modelu") or "?" for w in ostatnie.values()}),
                   "poziom_myslenia": poziom, "wersja_promptu": WERSJA_PROMPTU, "sha1_instrukcji": SHA1_INSTRUKCJI},
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(oceny)


def main():
    parser = argparse.ArgumentParser(description="K5 - sędzia LLM (Gemini API), rubryka 0-3 (OESK)")
    parser.add_argument("strona", help="results/e2_<data>_k5_ocena.html")
    parser.add_argument("--model", default=MODEL_DOMYSLNY, help="model Gemini (domyślnie: %(default)s)")
    parser.add_argument("--poziom", default=POZIOM_DOMYSLNY, choices=["low", "medium", "high", "xhigh"],
                        help="poziom myślenia sędziego (domyślnie: %(default)s)")
    parser.add_argument("--limit", type=int, default=0, help="maks. liczba wywołań w tym uruchomieniu (0 = bez limitu)")
    parser.add_argument("--przerwa", type=float, default=2.0, help="sekundy między wywołaniami")
    parser.add_argument("--timeout", type=float, default=600, help="limit czasu jednego wywołania [s]")
    parser.add_argument("--pokaz-prompt", metavar="ID", help="wypisz prompt dla odpowiedzi ID (np. O01) i zakończ")
    args = parser.parse_args()

    plik_html = Path(args.strona)
    dane, sygnatura = wczytaj_strone(plik_html)
    pary = [(p, o) for p in dane["pytania"] for o in p["odpowiedzi"]]
    if args.pokaz_prompt:
        para = next(((p, o) for p, o in pary if o["id"] == args.pokaz_prompt), None)
        if para is None:
            sys.exit(f"Brak odpowiedzi {args.pokaz_prompt}")
        print("=== INSTRUKCJA (systemInstruction) ===\n" + INSTRUKCJA + "\n\n=== PROMPT ===\n"
              + zbuduj_prompt(para[0], para[1], dane["zasady"]))
        return

    sprawdz_venv()
    klucz = os.environ.get("GEMINI_API_KEY", "").strip()
    if not klucz:
        sys.exit("Brak zmiennej GEMINI_API_KEY. Ustaw: setx GEMINI_API_KEY \"<klucz>\" i otwórz nowe okno terminala.")

    baza = plik_html.name.replace("_k5_ocena.html", "")
    nazwa_modelu = re.sub(r"[^A-Za-z0-9._-]+", "_", args.model)
    plik_surowe = plik_html.with_name(f"{baza}_k5_sedzia_{nazwa_modelu}_surowe.jsonl")
    plik_ocen = plik_html.with_name(f"{baza}_k5_oceny_{nazwa_modelu}.json")

    wpisy = wczytaj_surowe(plik_surowe)
    for w in wpisy:
        if w.get("sygnatura") != sygnatura:
            sys.exit(f"{plik_surowe.name}: wpisy z innej strony oceny (sygnatura {w.get('sygnatura')}).")
        if w.get("sha1_instrukcji") != SHA1_INSTRUKCJI or w.get("poziom_myslenia") != args.poziom:
            sys.exit(f"{plik_surowe.name}: wpisy z inną instrukcją lub poziomem myślenia niż teraz. "
                     "Nie mieszaj wersji sędziego w jednym pliku - przenieś stary plik w inne miejsce.")
    gotowe = {w["odpowiedz_id"] for w in wpisy if not w.get("blad")}
    do_zrobienia = [(p, o) for p, o in pary if o["id"] not in gotowe]
    print(f"Sędzia K5: {args.model}, myślenie: {args.poziom}, instrukcja {WERSJA_PROMPTU} ({SHA1_INSTRUKCJI})")
    print(f"Odpowiedzi: {len(pary)}, ocenione: {len(gotowe)}, do zrobienia: {len(do_zrobienia)}"
          + (f" (w tym uruchomieniu maks. {args.limit})" if args.limit else ""))
    print("Oceny sędziego nie są wyświetlane: najpierw oceń swój podzbiór na stronie.")

    sesja = requests.Session()
    wykonane, mozna_wznowic = 0, True
    try:
        for p, o in do_zrobienia:
            if args.limit and wykonane >= args.limit:
                print(f"Osiągnięto --limit {args.limit}.")
                break
            if wykonane:
                time.sleep(args.przerwa)
            prompt = zbuduj_prompt(p, o, dane["zasady"])
            wpis = {"odpowiedz_id": o["id"], "zadanie": p["zadanie"], "sygnatura": sygnatura, "model": args.model,
                    "poziom_myslenia": args.poziom, "wersja_promptu": WERSJA_PROMPTU,
                    "sha1_instrukcji": SHA1_INSTRUKCJI,
                    "sha1_promptu": hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:12],
                    "czas": datetime.now().isoformat(timespec="seconds"), "blad": None}
            t0 = time.perf_counter()
            try:
                odp = wywolaj(sesja, klucz, args.model, args.poziom, prompt, args.timeout,
                              instrukcja=INSTRUKCJA, schemat=SCHEMAT)
                wpis.update({"wersja_modelu": odp.get("modelVersion"), "tokeny": odp.get("usageMetadata")})
                wpis.update(odczytaj(odp))
            except (RuntimeError, ValueError) as e:
                wpis["blad"] = str(e)
            wpis["sekundy"] = round(time.perf_counter() - t0, 1)
            with open(plik_surowe, "a", encoding="utf-8") as f:
                f.write(json.dumps(wpis, ensure_ascii=False) + "\n")
            wpisy.append(wpis)
            wykonane += 1
            nr = len(gotowe) + wykonane
            if wpis["blad"]:
                print(f"[{nr:3}/{len(pary)}] {o['id']}  BŁĄD: {wpis['blad'][:150]} (do powtórzenia)")
            else:
                mysl = (wpis.get("tokeny") or {}).get("thoughtsTokenCount", "?")
                print(f"[{nr:3}/{len(pary)}] {o['id']}  ok  {wpis['sekundy']:5.0f} s  myślenie {mysl} tok.")
    except Przerwij as e:
        print(f"\nPRZERWANO: {e}")
        mozna_wznowic = "dzienny limit" in str(e)
    except KeyboardInterrupt:
        print("\nPrzerwano (Ctrl+C). Postęp zapisany.")

    udane = [w for w in wpisy if not w.get("blad")]
    if not udane:
        print("Brak udanych ocen - plik ocen nie powstał.")
        return
    n = zapisz_oceny(plik_ocen, sygnatura, args.model, args.poziom, wpisy, len(pary))
    tok = {k: sum((w.get("tokeny") or {}).get(k) or 0 for w in udane)
           for k in ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount")}
    print(f"\nOcenione odpowiedzi: {n} / {len(pary)}; tokeny: wejście {tok['promptTokenCount']}, "
          f"odpowiedź {tok['candidatesTokenCount']}, myślenie {tok['thoughtsTokenCount']}")
    print(f"Plik ocen: {plik_ocen}")
    if n < len(pary):
        print(f"Brakuje {len(pary) - n} ocen - " + ("uruchom to samo polecenie ponownie." if mozna_wznowic
                                                    else "najpierw usuń przyczynę przerwania (komunikat wyżej)."))


if __name__ == "__main__":
    main()
