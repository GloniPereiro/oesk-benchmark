"""
Automatyczna ocena odpowiedzi w E2 (projekt OESK).

Każde zadanie ma pole "ocena" z polem "typ":
  - "litera"  (K1): odpowiedź ABCD, porównanie z "poprawna"
  - "reguly"  (K4): lista weryfikowalnych reguł (na wzór IFEval, Zhou i in. 2023)
  - kolejne typy (K2 "liczba", K3 "json_pola", K5 "ekspercka") dochodzą w następnych etapach

Funkcja główna: ocen(zadanie, tekst) -> dict z wynikiem.

Dwa tryby oceny reguł (jak w IFEval):
  - strict: odpowiedź oceniana dokładnie tak, jak ją zwrócił model,
  - loose:  po normalizacji formatowania (usunięte bloki ```, **, nagłówki #,
            punkty "*"/"•" zamienione na "-", "1)" na "1."). Loose pokazuje,
            ile błędów to tylko "kosmetyka" Markdown, a nie niewykonanie polecenia.
"""

import json
import re

# ---------------------------------------------------------------------------
# K1: odpowiedź literą
# ---------------------------------------------------------------------------
LITERY = "ABCD"


def wyciagnij_litere(tekst: str):
    """Zwraca (litera | None, sposob). Kolejność prób od najbardziej do najmniej pewnej.
    Tylko wielkie litery: małe "a" to w polskim spójnik, nie odpowiedź."""
    t = tekst.replace("*", "").strip()
    # 1. Odpowiedź zaczyna się od litery: "B", "B.", "B)", "(B)", "B - ..."
    m = re.match(r"^\(?([ABCD])(?:[).:\s,-]|$)", t)
    if m:
        # "A lub B": inna litera w pierwszej linii = odpowiedź niejednoznaczna
        pierwsza_linia = t.splitlines()[0]
        inne = set(re.findall(r"(?<![\w.])([ABCD])(?![\w])", pierwsza_linia)) - {m.group(1)}
        if inne:
            return None, "niejednoznaczna"
        return m.group(1), "poczatek"
    # 2. Odpowiedź końcowa w notacji LaTeX: \boxed{B} (nawyk Bielika). Ma pierwszeństwo przed
    #    "Odpowiedź: X", bo model czasem zmienia zdanie w trakcie i \boxed oznacza wersję końcową.
    ramki = set(re.findall(r"\\boxed\{\s*(?:\\text\{)?\s*([ABCD])\b", t))
    if len(ramki) == 1:
        return ramki.pop(), "boxed"
    if len(ramki) > 1:
        return None, "niejednoznaczna"
    # 3. Jawne wskazanie: "Odpowiedź: C", "prawidłowa odpowiedź to C"; "C lub B" = niejednoznaczna
    m = re.search(r"odpowied\w*\W{0,3}(?:to\W{0,3}|jest\W{0,3})?\(?([ABCD])\b", t, re.IGNORECASE)
    if m and m.group(1).isupper():
        if re.match(r"\W{0,3}(?:lub|albo|czy|lub też|ewentualnie)\s+\(?[ABCD]\b", t[m.end():]):
            return None, "niejednoznaczna"
        return m.group(1), "wskazanie"
    # 4. W całym tekście występuje dokładnie jedna samodzielna litera A-D
    znalezione = set(re.findall(r"(?<![\w.])([ABCD])(?![\w])", t))
    if len(znalezione) == 1:
        return znalezione.pop(), "jedyna"
    return None, "brak"


def ocen_litere(zadanie, tekst):
    litera, sposob = wyciagnij_litere(tekst)
    poprawna = zadanie["ocena"]["poprawna"]
    return {
        "poprawna": litera == poprawna,
        "odczytana": litera,
        "sposob_odczytu": sposob,
        "format_ok": sposob == "poczatek" and len(tekst.strip()) <= 3,
    }


# ---------------------------------------------------------------------------
# K4: reguły weryfikowalne
# ---------------------------------------------------------------------------
PUNKT = re.compile(r"^\s*-\s+")
NUMER = re.compile(r"^\s*(\d+)\.\s+")


def normalizuj(tekst: str) -> str:
    """Normalizacja do oceny 'loose': usuwa formatowanie Markdown, nie zmienia treści."""
    linie = []
    for linia in tekst.splitlines():
        if re.match(r"^\s*```", linia):  # znaczniki bloku kodu
            continue
        linia = linia.replace("**", "").replace("__", "")
        linia = re.sub(r"^\s*#+\s*", "", linia)  # nagłówki
        linia = re.sub(r"^(\s*)[*•–—]\s+", r"\1- ", linia)  # inne znaczniki punktów
        linia = re.sub(r"^(\s*)(\d+)\)\s+", r"\1\2. ", linia)  # "1)" -> "1."
        linie.append(linia)
    return "\n".join(linie).strip()


def slowa(tekst):
    return re.findall(r"\w+", tekst)


def niepuste_linie(tekst):
    return [l for l in tekst.splitlines() if l.strip()]


def akapity(tekst):
    return [a for a in re.split(r"\n\s*\n", tekst.strip()) if a.strip()]


def wystapienia(tekst, rdzen):
    """Liczba słów zaczynających się od rdzenia (odmiana: kamer -> kamera, kamery, kamerze)."""
    return len(re.findall(rf"\b{re.escape(rdzen)}\w*", tekst, re.IGNORECASE))


def _json(tekst):
    try:
        return json.loads(tekst.strip()), True
    except (json.JSONDecodeError, ValueError):
        return None, False


TYPY_JSON = {"str": str, "liczba": (int, float), "bool": bool, "lista": list}


def _typ_ok(wartosc, typ):
    if typ == "liczba" and isinstance(wartosc, bool):  # bool jest podklasą int
        return False
    return isinstance(wartosc, TYPY_JSON[typ])


def r_liczba_punktow(t, n):
    return sum(1 for l in t.splitlines() if PUNKT.match(l)) == n


def r_tylko_punkty(t):
    linie = niepuste_linie(t)
    return bool(linie) and all(PUNKT.match(l) for l in linie)


def r_lista_numerowana(t, n, maks_slow_na_punkt=None):
    punkty = [l for l in t.splitlines() if NUMER.match(l)]
    numery = [int(NUMER.match(l).group(1)) for l in punkty]
    if numery != list(range(1, n + 1)):
        return False
    if maks_slow_na_punkt is not None:
        return all(len(slowa(NUMER.sub("", l))) <= maks_slow_na_punkt for l in punkty)
    return True


def r_maks_slow(t, n):
    return len(slowa(t)) <= n


def r_min_slow(t, n):
    return len(slowa(t)) >= n


def r_zakazane_slowa(t, rdzenie):
    return all(wystapienia(t, r) == 0 for r in rdzenie)


def r_wymagane_slowa(t, rdzenie):
    return all(wystapienia(t, r) > 0 for r in rdzenie)


def r_liczba_wystapien(t, rdzen, minimum):
    return wystapienia(t, rdzen) >= minimum


def r_json_obiekt(t, klucze, typy=None, tylko_te_klucze=True, dlugosci_list=None):
    obj, ok = _json(t)
    if not ok or not isinstance(obj, dict):
        return False
    if tylko_te_klucze and set(obj) != set(klucze):
        return False
    if not all(k in obj for k in klucze):
        return False
    for k, typ in (typy or {}).items():
        if not _typ_ok(obj[k], typ):
            return False
    for k, n in (dlugosci_list or {}).items():
        if not (isinstance(obj[k], list) and len(obj[k]) == n and all(isinstance(e, str) for e in obj[k])):
            return False
    return True


def r_json_lista(t, dlugosc, typ_elementu="str"):
    obj, ok = _json(t)
    return ok and isinstance(obj, list) and len(obj) == dlugosc and all(_typ_ok(e, typ_elementu) for e in obj)


def r_zaczyna_od(t, tekst):
    return t.lstrip().startswith(tekst)


def r_konczy_na(t, tekst):
    return t.rstrip().endswith(tekst)


def r_liczba_akapitow(t, n):
    return len(akapity(t)) == n


def r_akapity_zaczynaja(t, slowa_poczatkowe):
    a = akapity(t)
    return len(a) == len(slowa_poczatkowe) and all(x.lstrip().startswith(s) for x, s in zip(a, slowa_poczatkowe))


def r_liczba_linii(t, n):
    return len(niepuste_linie(t)) == n


def r_bez_przecinkow(t):
    return "," not in t


def r_bez_formatowania(t):
    return not re.search(r"[*#`]", t)


def r_wielkie_litery(t):
    litery = [c for c in t if c.isalpha()]
    return bool(litery) and all(c.isupper() for c in litery)


def r_male_litery(t):
    litery = [c for c in t if c.isalpha()]
    return bool(litery) and all(c.islower() for c in litery)


def r_tytul(t):
    return re.search(r"<<[^<>\n]+>>", t) is not None


def r_sekcje(t, znacznik, n):
    numery = [int(m.group(1)) for m in re.finditer(rf"^\s*{re.escape(znacznik)}\s+(\d+)", t, re.MULTILINE)]
    return numery == list(range(1, n + 1))


def r_w_cudzyslowie(t):
    s = t.strip()
    return len(s) >= 2 and s[0] in "„\"“" and s[-1] in "”\"“"


def r_postscriptum(t):
    return re.search(r"^\s*P\.\s?S\.", t, re.MULTILINE) is not None


REGULY = {
    "liczba_punktow": r_liczba_punktow,
    "tylko_punkty": r_tylko_punkty,
    "lista_numerowana": r_lista_numerowana,
    "maks_slow": r_maks_slow,
    "min_slow": r_min_slow,
    "zakazane_slowa": r_zakazane_slowa,
    "wymagane_slowa": r_wymagane_slowa,
    "liczba_wystapien": r_liczba_wystapien,
    "json_obiekt": r_json_obiekt,
    "json_lista": r_json_lista,
    "zaczyna_od": r_zaczyna_od,
    "konczy_na": r_konczy_na,
    "liczba_akapitow": r_liczba_akapitow,
    "akapity_zaczynaja": r_akapity_zaczynaja,
    "liczba_linii": r_liczba_linii,
    "bez_przecinkow": r_bez_przecinkow,
    "bez_formatowania": r_bez_formatowania,
    "wielkie_litery": r_wielkie_litery,
    "male_litery": r_male_litery,
    "tytul": r_tytul,
    "sekcje": r_sekcje,
    "w_cudzyslowie": r_w_cudzyslowie,
    "postscriptum": r_postscriptum,
}


def sprawdz_regule(regula: dict, tekst: str) -> bool:
    parametry = {k: v for k, v in regula.items() if k != "typ"}
    return bool(REGULY[regula["typ"]](tekst, **parametry))


def ocen_reguly(zadanie, tekst):
    reguly = zadanie["ocena"]["reguly"]
    znorm = normalizuj(tekst)
    if not tekst.strip():
        # Pusta odpowiedź (np. myślenie zużyło cały limit tokenów) nie wykonuje polecenia,
        # choć formalnie spełniałaby reguły typu "maks. N słów" czy "bez przecinków".
        strict = loose = [False] * len(reguly)
    else:
        strict = [sprawdz_regule(r, tekst) for r in reguly]
        loose = [s or sprawdz_regule(r, znorm) for r, s in zip(reguly, strict)]
    return {
        "poprawna": all(strict),            # wynik główny = prompt-level strict
        "poprawna_loose": all(loose),
        "reguly_strict": strict,
        "reguly_loose": loose,
        "reguly_typy": [r["typ"] for r in reguly],
    }


# ---------------------------------------------------------------------------
OCENIAJACE = {"litera": ocen_litere, "reguly": ocen_reguly}


def ocen(zadanie: dict, tekst: str) -> dict:
    if zadanie.get("wykluczone"):
        # Zadanie wadliwe (np. pytanie odwołuje się do rysunku, którego model nie widzi):
        # nie liczy się do trafności żadnej konfiguracji.
        return {"poprawna": None, "uwaga": f"wykluczone: {zadanie['wykluczone']}"}
    typ = zadanie["ocena"]["typ"]
    if typ not in OCENIAJACE:
        return {"poprawna": None, "uwaga": f"brak automatycznej oceny dla typu '{typ}'"}
    return OCENIAJACE[typ](zadanie, tekst)
