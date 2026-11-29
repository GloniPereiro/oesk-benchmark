#!/usr/bin/env python3
"""
E2 / K6 - ocena porównań parami przez sędziego LLM (Gemini API), na wzór MT-Bench
(Zheng i in. 2023, arXiv:2306.05685, LLM-as-a-judge). Decyzja i uzasadnienie: docs/e2-jakosc.md, W24.

Metodyka:
  - Sędzia dostaje DOKŁADNIE to, co oceniający człowiek: dane wbudowane w stronę porównań
    (*_k6_porownania.html) - te same strony A/B, nazwy modeli zastąpione „[model]”, odpowiedzi
    wzorcowe w rozumowaniu. Skrypt nie czyta klucza (*_k6_klucz.json): zaślepienie wynika
    z konstrukcji, nie z dobrej woli.
  - Kryteria są te same co w instrukcji dla człowieka na stronie porównań, więc zgodność
    sędziego z człowiekiem jest porównywalna.
  - Każde porównanie oceniane dwa razy: w kolejności ze strony (AB) i z zamienionymi stronami (BA).
    Werdykt tury = werdykt zgodny w obu kolejnościach, w przeciwnym razie remis. To kontrola
    skrzywienia pozycją opisanego w MT-Bench; odsetek zgodnych kolejności mierzy stabilność sędziego.
  - Jedno wywołanie = obie tury jednej rozmowy (jak u człowieka, który widzi całe porównanie na
    jednej stronie). Wynik w JSON wg schematu (structured output), uzasadnienie przed werdyktem.
  - Gemini 4 ignoruje temperature, top_p i top_k, więc ocena nie jest deterministyczna. Dlatego
    każda surowa odpowiedź sędziego jest zapisywana (z wersją modelu, poziomem myślenia, skrótem
    promptu i liczbą tokenów).

Uruchomienie (aktywne .venv, folder oesk, klucz w zmiennej GEMINI_API_KEY - nigdy w kodzie):
  python benchmark/e2_sedzia.py results/e2_<data>_k6_porownania.html
     -> results/e2_<data>_k6_sedzia_<model>_surowe.jsonl  (każde wywołanie, dopisywane od razu)
     -> results/e2_<data>_k6_oceny_<model>.json           (format pliku ze strony: wejście dla „wyniki”)
  Przerwany przebieg (limit dzienny, sieć): to samo polecenie wznawia od miejsca przerwania.
  Próba na 2 porównaniach: --limit 4.  Podgląd promptu bez wywołania API: --pokaz-prompt P01
  Potem: python benchmark/e2_k6_porownanie.py wyniki results/e2_<data>_k6_klucz.json \
             results/e2_<data>_k6_oceny_<model>.json results/k6_oceny_<imię>.json
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import requests

from wspolne import sprawdz_venv

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MODEL_DOMYSLNY = "gemini-4-hydrogen"
POZIOM_DOMYSLNY = "high"
WERSJA_PROMPTU = "k6-v1"
KOLEJNOSCI = ("AB", "BA")
ZAMIANA = {"A": "B", "B": "A", "remis": "remis"}
WERDYKTY = ("A", "B", "remis")
TURY = ("tura1", "tura2")

# Kryteria i zasady jak w instrukcji dla człowieka (strona porównań, e2_k6_porownanie.py).
INSTRUKCJA = """Jesteś bezstronnym sędzią oceniającym odpowiedzi asystentów AI po polsku.

Dostajesz dwie rozmowy dwuturowe: te same polecenia użytkownika i odpowiedzi dwóch różnych asystentów, A i B. Wydaj osobny werdykt dla tury 1 i dla tury 2.

Wybierz odpowiedź, która lepiej wykonuje polecenie i lepiej odpowiada na pytanie użytkownika. Bierz pod uwagę przydatność, trafność, poprawność merytoryczną, głębię, kreatywność, poziom szczegółów oraz poprawność i naturalność polszczyzny. Długość, kolejność prezentacji (A/B) i samo formatowanie nie są zaletą. Nie zgaduj, jakie to modele; „[model]” w tekście to zamaskowana nazwa i nie wpływa na ocenę.

Jeśli podano odpowiedź wzorcową, zgodność z nią jest najważniejsza.

Tura 1: oceniasz pierwszą odpowiedź każdego asystenta. Tura 2: oceniasz tylko drugą odpowiedź - jak asystent wykonał nowe polecenie w kontekście swojej pierwszej odpowiedzi (każdy asystent kontynuuje własną rozmowę, nie widzi cudzej).

Remis: obie odpowiedzi równie dobre albo równie złe. Pusta odpowiedź przegrywa z każdą niepustą.

Dla każdej tury najpierw napisz krótkie uzasadnienie (2-4 zdania, konkretne różnice między odpowiedziami), potem werdykt: "A", "B" albo "remis"."""

_TURA_SCHEMAT = {
    "type": "object",
    "properties": {
        "uzasadnienie": {"type": "string"},
        "werdykt": {"type": "string", "enum": list(WERDYKTY)},
    },
    "required": ["uzasadnienie", "werdykt"],
}
SCHEMAT = {"type": "object", "properties": {t: _TURA_SCHEMAT for t in TURY}, "required": list(TURY)}

SHA1_INSTRUKCJI = hashlib.sha1((WERSJA_PROMPTU + INSTRUKCJA + json.dumps(SCHEMAT, sort_keys=True))
                               .encode("utf-8")).hexdigest()[:12]


class Przerwij(Exception):
    """Błąd, po którym dalsze wywołania nie mają sensu (limit dzienny, zły klucz, model niedostępny)."""


# ---------------------------------------------------------------------------
# Dane ze strony porównań
# ---------------------------------------------------------------------------
def wczytaj_strone(plik_html: Path):
    html = plik_html.read_text(encoding="utf-8")
    m_dane = re.search(r"^const DANE = (.*);$", html, re.M)
    m_syg = re.search(r'^const SYGNATURA = "(\w+)";$', html, re.M)
    if not (m_dane and m_syg):
        sys.exit(f"{plik_html}: nie znaleziono danych porównań (to nie jest strona z e2_k6_porownanie.py?)")
    return json.loads(m_dane.group(1)), m_syg.group(1)


def blok_rozmowy(etykieta, tury, strona):
    linie = [f"<<<POCZĄTEK ROZMOWY Z ASYSTENTEM {etykieta}>>>"]
    for nr, t in enumerate(tury, 1):
        odpowiedz = t[strona].strip() or "[pusta odpowiedź]"
        linie += [f"=== Użytkownik (tura {nr}) ===", t["polecenie"].strip(), "",
                  f"=== Asystent {etykieta} (tura {nr}) ===", odpowiedz, ""]
    linie.append(f"<<<KONIEC ROZMOWY Z ASYSTENTEM {etykieta}>>>")
    return "\n".join(linie)


def zbuduj_prompt(porownanie, kolejnosc):
    """kolejnosc AB: strony jak na stronie porównań; BA: odpowiedzi zamienione miejscami
    (jako „A” sędzia widzi odpowiedź, która na stronie jest B)."""
    tury = porownanie["tury"]
    pierwsza, druga = ("A", "B") if kolejnosc == "AB" else ("B", "A")
    czesci = [blok_rozmowy("A", tury, pierwsza), blok_rozmowy("B", tury, druga)]
    wzorcowe = [(nr, t.get("wzorcowa", "").strip()) for nr, t in enumerate(tury, 1)]
    if any(w for _, w in wzorcowe):
        linie = ["<<<ODPOWIEDŹ WZORCOWA>>>"]
        linie += [f"Tura {nr}: {w}" for nr, w in wzorcowe if w]
        linie.append("<<<KONIEC ODPOWIEDZI WZORCOWEJ>>>")
        czesci.append("\n".join(linie))
    czesci.append("Oceń turę 1 i turę 2 zgodnie z instrukcją.")
    return "\n\n".join(czesci)


# ---------------------------------------------------------------------------
# Wywołanie API
# ---------------------------------------------------------------------------
def tresc_bledu(r):
    try:
        blad = r.json().get("error", {})
    except ValueError:
        blad = {}
    return blad.get("message") or r.text[:500], blad.get("details", [])


def obsluz_429(r):
    """Zwraca liczbę sekund do odczekania (limit na minutę) albo zgłasza Przerwij (limit dzienny, limit 0)."""
    tekst, szczegoly = tresc_bledu(r)
    surowe = json.dumps(szczegoly) + tekst
    if re.search(r"limit:\s*0\b", tekst):
        raise Przerwij(f"Model niedostępny w Twoim planie (limit 0). Komunikat API: {tekst[:300]}")
    if "PerDay" in surowe or "per day" in tekst.lower():
        raise Przerwij("Wyczerpany dzienny limit zapytań. Postęp jest zapisany - uruchom to samo polecenie "
                       "po resecie limitu (północ czasu pacyficznego, 9:00 w Polsce).")
    for d in szczegoly:
        if d.get("@type", "").endswith("RetryInfo"):
            m = re.match(r"([\d.]+)s", d.get("retryDelay", ""))
            if m:
                return float(m.group(1)) + 1
    return 61


def wywolaj(sesja, klucz, model, poziom, prompt, timeout, instrukcja=None, schemat=None):
    """Jedno wywołanie generateContent z ponowieniami. instrukcja/schemat: domyślnie K6 (używa ich też
    e2_sedzia_k5.py ze swoją instrukcją i schematem)."""
    body = {
        "systemInstruction": {"parts": [{"text": instrukcja or INSTRUKCJA}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schemat or SCHEMAT,
            "thinkingConfig": {"thinkingLevel": poziom},
        },
    }
    ostatni = ""
    for proba in range(1, 7):
        try:
            r = sesja.post(API.format(model=model), headers={"x-goog-api-key": klucz}, json=body, timeout=timeout)
        except requests.RequestException as e:
            ostatni = f"sieć: {e}"
            time.sleep(15 * proba)
            continue
        if r.status_code == 200:
            return r.json()
        if r.status_code == 429:
            czekaj = obsluz_429(r)
            ostatni = "429 (limit na minutę)"
            print(f"    limit na minutę - czekam {czekaj:.0f} s")
            time.sleep(czekaj)
            continue
        if r.status_code in (500, 502, 503, 504):
            ostatni = f"HTTP {r.status_code}: {tresc_bledu(r)[0][:200]}"
            print(f"    {ostatni[:80]} - ponawiam za {20 * proba} s")
            time.sleep(20 * proba)
            continue
        tekst = tresc_bledu(r)[0]
        if r.status_code in (400, 401, 403, 404):
            raise Przerwij(f"HTTP {r.status_code}: {tekst[:500]}\n(sprawdź klucz w GEMINI_API_KEY, nazwę modelu "
                           f"i parametry; błąd konfiguracji, dalsze wywołania nie mają sensu)")
        ostatni = f"HTTP {r.status_code}: {tekst[:200]}"
        time.sleep(20 * proba)
    raise RuntimeError(f"nieudane po 6 próbach, ostatni błąd: {ostatni}")


def odczytaj(odp):
    """-> (werdykty, uzasadnienia, tekst). Zgłasza ValueError przy odpowiedzi niezgodnej ze schematem."""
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
    werdykty, uzasadnienia = {}, {}
    for t in TURY:
        w = (dane.get(t) or {}).get("werdykt")
        if w not in WERDYKTY:
            raise ValueError(f"{t}: niepoprawny werdykt {w!r}")
        werdykty[t], uzasadnienia[t] = w, (dane[t].get("uzasadnienie") or "").strip()
    return werdykty, uzasadnienia, tekst


# ---------------------------------------------------------------------------
# Wyniki: werdykt z obu kolejności
# ---------------------------------------------------------------------------
def wczytaj_surowe(plik):
    if not plik.exists():
        return []
    with open(plik, encoding="utf-8") as f:
        return [json.loads(linia) for linia in f if linia.strip()]


def zbuduj_oceny(dane, wpisy):
    """Werdykt tury w układzie stron ze strony porównań: zgodny w AB i BA (po zamianie), inaczej remis."""
    ostatnie = {(w["porownanie"], w["kolejnosc"]): w for w in wpisy if not w.get("blad")}
    oceny, stat = {}, Counter()
    for p in dane:
        ab, ba = ostatnie.get((p["id"], "AB")), ostatnie.get((p["id"], "BA"))
        if not (ab and ba):
            continue
        o, opis = {}, []
        for t in TURY:
            w_ab, w_ba = ab["werdykty"][t], ZAMIANA[ba["werdykty"][t]]
            o[t] = w_ab if w_ab == w_ba else "remis"
            stat[f"{t}_zgodne" if w_ab == w_ba else f"{t}_niezgodne"] += 1
            opis.append(f"{t}: AB={w_ab}, BA={w_ba}")
            # Pozycja wygrywająca w surowym werdykcie (do kontroli skrzywienia pozycją).
            for w in (ab["werdykty"][t], ba["werdykty"][t]):
                stat[{"A": "pozycja_1", "B": "pozycja_2", "remis": "remis_surowy"}[w]] += 1
        o["komentarz"] = "sędzia LLM; " + "; ".join(opis)
        o["sekundy"] = round(ab["sekundy"] + ba["sekundy"], 1)
        oceny[p["id"]] = o
    return oceny, stat


def zapisz_oceny(plik, sygnatura, model, poziom, dane, wpisy):
    oceny, stat = zbuduj_oceny(dane, wpisy)
    wersje = sorted({w.get("wersja_modelu") or "?" for w in wpisy if not w.get("blad")})
    plik.write_text(json.dumps({
        "sygnatura": sygnatura, "oceniajacy": model, "zapisano": datetime.now().isoformat(timespec="seconds"),
        "liczba_porownan": len(dane), "oceny": oceny,
        "sedzia": {"model": model, "wersje_modelu": wersje, "poziom_myslenia": poziom,
                   "wersja_promptu": WERSJA_PROMPTU, "sha1_instrukcji": SHA1_INSTRUKCJI,
                   "zasada": "werdykt zgodny w kolejności AB i BA, w przeciwnym razie remis"},
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return oceny, stat


def drukuj_podsumowanie(oceny, stat, dane, wpisy, plik_ocen):
    print(f"\nOcenione porównania (obie kolejności): {len(oceny)} / {len(dane)}")
    for t in TURY:
        z, n = stat[f"{t}_zgodne"], stat[f"{t}_zgodne"] + stat[f"{t}_niezgodne"]
        if n:
            print(f"  {t}: werdykt zgodny w obu kolejnościach {z}/{n} ({100 * z / n:.0f}%), "
                  f"niezgodne -> remis: {n - z}")
    p1, p2, r = stat["pozycja_1"], stat["pozycja_2"], stat["remis_surowy"]
    if p1 + p2 + r:
        print(f"  Surowe werdykty: pierwsza pozycja {p1}, druga {p2}, remis {r} "
              "(duża przewaga jednej pozycji = skrzywienie pozycją)")
    ok = [w for w in wpisy if not w.get("blad")]
    udane = {(w["porownanie"], w["kolejnosc"]) for w in ok}
    bledy = [w for w in wpisy if w.get("blad")]
    powtorzone = sum((w["porownanie"], w["kolejnosc"]) in udane for w in bledy)
    tok = Counter()
    for w in ok:
        for k in ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount"):
            tok[k] += (w.get("tokeny") or {}).get(k) or 0
    print(f"  Wywołania udane: {len(ok)}, z błędem: {len(bledy)} (w tym później powtórzone z sukcesem: {powtorzone}); "
          f"tokeny: wejście {tok['promptTokenCount']}, odpowiedź {tok['candidatesTokenCount']}, "
          f"myślenie {tok['thoughtsTokenCount']}")
    if plik_ocen:
        print(f"Plik ocen: {plik_ocen}")


# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="K6 - sędzia LLM (Gemini API) dla porównań parami (OESK)")
    parser.add_argument("strona", help="results/e2_<data>_k6_porownania.html")
    parser.add_argument("--model", default=MODEL_DOMYSLNY, help="model Gemini (domyślnie: %(default)s)")
    parser.add_argument("--poziom", default=POZIOM_DOMYSLNY, choices=["low", "medium", "high", "xhigh"],
                        help="poziom myślenia sędziego (domyślnie: %(default)s)")
    parser.add_argument("--limit", type=int, default=0, help="maks. liczba wywołań w tym uruchomieniu (0 = bez limitu)")
    parser.add_argument("--przerwa", type=float, default=2.0, help="sekundy między wywołaniami (domyślnie: %(default)s)")
    parser.add_argument("--timeout", type=float, default=600, help="limit czasu jednego wywołania [s]")
    parser.add_argument("--pokaz-prompt", metavar="ID", help="wypisz prompt dla porównania ID (np. P01) i zakończ")
    args = parser.parse_args()

    plik_html = Path(args.strona)
    dane, sygnatura = wczytaj_strone(plik_html)
    if args.pokaz_prompt:
        p = next((p for p in dane if p["id"] == args.pokaz_prompt), None)
        if p is None:
            sys.exit(f"Brak porównania {args.pokaz_prompt}")
        print("=== INSTRUKCJA (systemInstruction) ===\n" + INSTRUKCJA + "\n\n=== PROMPT (kolejność AB) ===\n"
              + zbuduj_prompt(p, "AB"))
        return

    sprawdz_venv()
    klucz = os.environ.get("GEMINI_API_KEY", "").strip()
    if not klucz:
        sys.exit("Brak zmiennej GEMINI_API_KEY. Ustaw: setx GEMINI_API_KEY \"<klucz>\" i otwórz nowe okno terminala.")

    baza = plik_html.name.replace("_k6_porownania.html", "")
    nazwa_modelu = re.sub(r"[^A-Za-z0-9._-]+", "_", args.model)
    plik_surowe = plik_html.with_name(f"{baza}_k6_sedzia_{nazwa_modelu}_surowe.jsonl")
    plik_ocen = plik_html.with_name(f"{baza}_k6_oceny_{nazwa_modelu}.json")

    wpisy = wczytaj_surowe(plik_surowe)
    for w in wpisy:
        if w.get("sygnatura") != sygnatura:
            sys.exit(f"{plik_surowe.name}: wpisy z innej strony porównań (sygnatura {w.get('sygnatura')}).")
        if w.get("sha1_instrukcji") != SHA1_INSTRUKCJI or w.get("poziom_myslenia") != args.poziom:
            sys.exit(f"{plik_surowe.name}: wpisy z inną instrukcją lub poziomem myślenia niż teraz "
                     f"({w.get('sha1_instrukcji')}/{w.get('poziom_myslenia')} vs {SHA1_INSTRUKCJI}/{args.poziom}). "
                     "Nie mieszaj wersji sędziego w jednym pliku - przenieś stary plik w inne miejsce.")
    gotowe = {(w["porownanie"], w["kolejnosc"]) for w in wpisy if not w.get("blad")}
    do_zrobienia = [(p, k) for p in dane for k in KOLEJNOSCI if (p["id"], k) not in gotowe]
    print(f"Sędzia: {args.model}, myślenie: {args.poziom}, instrukcja {WERSJA_PROMPTU} ({SHA1_INSTRUKCJI})")
    print(f"Porównania: {len(dane)}, wywołania: {2 * len(dane)}, zrobione: {len(gotowe)}, "
          f"do zrobienia: {len(do_zrobienia)}" + (f" (w tym uruchomieniu maks. {args.limit})" if args.limit else ""))

    sesja = requests.Session()
    wykonane, mozna_wznowic = 0, True
    try:
        for p, kolejnosc in do_zrobienia:
            if args.limit and wykonane >= args.limit:
                print(f"Osiągnięto --limit {args.limit}.")
                break
            if wykonane:
                time.sleep(args.przerwa)
            prompt = zbuduj_prompt(p, kolejnosc)
            wpis = {"porownanie": p["id"], "kolejnosc": kolejnosc, "sygnatura": sygnatura, "model": args.model,
                    "poziom_myslenia": args.poziom, "wersja_promptu": WERSJA_PROMPTU,
                    "sha1_instrukcji": SHA1_INSTRUKCJI,
                    "sha1_promptu": hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:12],
                    "czas": datetime.now().isoformat(timespec="seconds"), "blad": None}
            t0 = time.perf_counter()
            try:
                odp = wywolaj(sesja, klucz, args.model, args.poziom, prompt, args.timeout)
                wpis.update({"wersja_modelu": odp.get("modelVersion"), "tokeny": odp.get("usageMetadata")})
                wpis["werdykty"], wpis["uzasadnienia"], wpis["odpowiedz"] = odczytaj(odp)
            except (RuntimeError, ValueError) as e:
                wpis["blad"] = str(e)
            wpis["sekundy"] = round(time.perf_counter() - t0, 1)
            with open(plik_surowe, "a", encoding="utf-8") as f:
                f.write(json.dumps(wpis, ensure_ascii=False) + "\n")
            wpisy.append(wpis)
            wykonane += 1
            nr = len(gotowe) + wykonane
            if wpis["blad"]:
                print(f"[{nr:3}/{2 * len(dane)}] {p['id']} {kolejnosc}  BŁĄD: {wpis['blad'][:150]} (do powtórzenia)")
            else:
                # Bez werdyktów na ekranie: człowiek oceniający podzbiór nie może ich zobaczyć przed swoją oceną.
                mysl = (wpis.get("tokeny") or {}).get("thoughtsTokenCount", "?")
                print(f"[{nr:3}/{2 * len(dane)}] {p['id']} {kolejnosc}  ok  {wpis['sekundy']:5.0f} s  "
                      f"myślenie {mysl} tok.")
    except Przerwij as e:
        print(f"\nPRZERWANO: {e}")
        mozna_wznowic = "dzienny limit" in str(e)
    except KeyboardInterrupt:
        print("\nPrzerwano (Ctrl+C). Postęp zapisany.")

    if not any(not w.get("blad") for w in wpisy):
        drukuj_podsumowanie({}, Counter(), dane, wpisy, None)
        print("Brak udanych ocen - plik ocen nie powstał.")
        return
    oceny, stat = zapisz_oceny(plik_ocen, sygnatura, args.model, args.poziom, dane, wpisy)
    drukuj_podsumowanie(oceny, stat, dane, wpisy, plik_ocen)
    udane = {(w["porownanie"], w["kolejnosc"]) for w in wpisy if not w.get("blad")}
    brakuje = sum((p["id"], k) not in udane for p in dane for k in KOLEJNOSCI)
    if brakuje and mozna_wznowic:
        print(f"Brakuje {brakuje} wywołań - uruchom to samo polecenie ponownie, żeby dokończyć.")
    elif brakuje:
        print(f"Brakuje {brakuje} wywołań - najpierw usuń przyczynę przerwania (komunikat wyżej).")
    else:
        print("Wszystkie porównania ocenione w obu kolejnościach.")


if __name__ == "__main__":
    main()
