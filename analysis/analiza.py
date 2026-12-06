#!/usr/bin/env python3
"""
Etap 10: analiza statystyczna, tabele i wykresy (decyzje W28 w docs/plan-projektu.md).

Jedno polecenie generuje wszystkie wyniki z przebiegów końcowych:
    python analysis/analiza.py            (folder oesk, aktywne .venv)

Wejście: wyłącznie pliki z listy PLIKI (przebiegi końcowe; testowe i pilotaż są pomijane).
Wyjście:
    analysis/wykresy/*.png  - wykresy do raportu i README (200 dpi)
    analysis/tabele/*.csv   - tabele z kropką dziesiętną (do dalszej obróbki)
    analysis/tabele/*.md    - te same tabele z przecinkiem dziesiętnym (do wklejenia w raport)
Na końcu: kontrola zgodności z liczbami w docs/wyniki-e1.md i docs/wyniki-e2.md.

Statystyka: te same funkcje co skrypty pomiarowe (kwantyle t-Studenta z e1_wydajnosc, Wilson
z e2_jakosc, bootstrap i dokładny Wilcoxon z e2_k5_ocena, dokładny test znaków z e2_k6_porownanie).
Dokładny test McNemara to test znaków na parach niezgodnych. Korekta Holma w obrębie kategorii (W28).
"""
import math
import sys
import textwrap
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import ticker  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, to_rgb  # noqa: E402
from matplotlib.layout_engine import ConstrainedLayoutEngine  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

KATALOG = Path(__file__).resolve().parent
REPO = KATALOG.parent
sys.path.insert(0, str(REPO / "benchmark"))
from e1_wydajnosc import T_975  # noqa: E402
from e2_jakosc import wilson  # noqa: E402
from e2_k5_ocena import bootstrap_ci, wilcoxon_dokladny  # noqa: E402
from e2_k6_porownanie import test_znakow  # noqa: E402

WYNIKI = REPO / "results"
WYKRESY = KATALOG / "wykresy"
TABELE = KATALOG / "tabele"

# ---------------------------------------------------------------------------
# Przebiegi końcowe (jedyne źródło danych analizy)
# ---------------------------------------------------------------------------
PLIKI = {
    "e1": "e1_20261124_085842_pomiary.csv",            # E1 przebieg 2 (W22), wynik końcowy
    "e4": "e4_20261129_122426_pomiary.csv",            # E4: num_gpu 99 vs przydział domyślny
    "e5": "e5_20261123_192938_pierwszy_szereg.csv",    # E5: boost vs stan ustalony (Q4, B4)
    "e2": "e2_20261124_190051_wyniki.csv",             # E2: K1-K4 (i K6 - tylko odpowiedzi)
    "e2_k5": "e2_20261128_223952_wyniki.csv",          # E2: K5 z limitem 3072 (W25)
    "k5_oceny": "e2_20261128_223952_k5_oceny.csv",     # K5: oceny sędziego i człowieka (W26)
    "k6_werdykty": "e2_20261124_190051_k6_werdykty.csv",  # K6: werdykty sędziego i człowieka (W24)
    "lt_odpowiedzi": "e2_lt_20261129_103826_odpowiedzi.csv",  # LanguageTool po W27b
    "lt_wyniki": "e2_lt_20261129_103826_wyniki.csv",
}
SEDZIA = "gemini-4-hydrogen"   # wynik główny K5 i K6
CZLOWIEK = "Karol"             # walidacja

KONF = ["Q4", "Q4T", "Q8", "B4", "B8"]
KONF_E1 = ["Q4", "Q8", "B4", "B8"]
ROZMIARY = ["S", "M", "L"]
KATEGORIE = ["K1", "K2", "K3", "K4", "K5"]
NAZWY_KAT = {"K1": "K1 wiedza (CKE)", "K2": "K2 rozumowanie", "K3": "K3 praca na danych",
             "K4": "K4 wykonywanie poleceń", "K5": "K5 CCTV i sieci"}
OPIS = {"Q4": "Qwen Q4_K_M", "Q4T": "Qwen Q4_K_M + myślenie", "Q8": "Qwen Q8_0",
        "B4": "Bielik Q4_K_M", "B8": "Bielik Q8_0"}
PARY = [("Q4", "B4"), ("Q8", "B8"), ("Q4", "Q8"), ("B4", "B8"), ("Q4", "Q4T")]
PARY_K6 = [("Q4", "B4"), ("Q8", "B8"), ("Q4", "Q4T")]
K1_WYKLUCZONE = {"K1-19", "K1-26"}   # W23: pytania wymagają rysunku lub mapy
SEED = 42
LOSOWANIA = 10_000

# ---------------------------------------------------------------------------
# Roofline (W28). Liczby z nagłówków GGUF: analysis/rozmiary_gguf.py (2026-12-02).
# ---------------------------------------------------------------------------
# Bajty wag czytane na jeden generowany token. Qwen 3.5 ma osadzenia związane z warstwą wyjściową
# (brak output.weight), więc token_embd jest czytany w całości; enkoder obrazu (projector, 676 MB)
# to osobny plik, niepotrzebny przy generowaniu tekstu. Bielik ma osobną warstwę wyjściową, a z
# token_embd czyta jeden wiersz na token, więc token_embd pomijamy.
WAGI_B = {"Q4": 2_637_625_344, "Q8": 4_471_435_264, "B4": 2_841_178_112, "B8": 4_990_738_432}
# Cache KV (f16) na token kontekstu: warstwy z pełną uwagą × głowice KV × (klucz + wartość) × 2 B.
# Qwen 3.5: 8 z 32 warstw z pełną uwagą, 4 głowice KV, 256 + 256. Bielik: 60 warstw, 2 głowice, 128 + 128.
KV_NA_TOKEN_B = {"Q4": 32_768, "Q8": 32_768, "B4": 61_440, "B8": 61_440}
# Qwen 3.5: 24 warstwy rekurencyjne (Gated DeltaNet) mają stały stan 32 głowice × 128 × 128 (f32),
# czytany i zapisywany przy każdym tokenie (szacunek z metadanych GGUF). Bielik: brak.
STAN_REK_B = {"Q4": 2 * 24 * 32 * 128 * 128 * 4, "Q8": 2 * 24 * 32 * 128 * 128 * 4, "B4": 0, "B8": 0}
ZEGAR_PAMIECI_MHZ = 5501   # nvidia-smi clocks.mem: stały we wszystkich pomiarach E1 i E4
SZYNA_BIT = 192
# GDDR6: nvidia-smi podaje połowę efektywnej szybkości transmisji (5501 MHz = 11 Gb/s na pin = 264 GB/s).
# Potwierdzone: Max Clocks Memory 6001 MHz = 12 Gb/s = 288 GB/s (dane katalogowe wariantu 65 W);
# w obliczeniach CUDA sterownik trzyma pamięć na 5501 MHz, więc limitem jest 264 GB/s.
PRZEPUSTOWOSC_B_S = ZEGAR_PAMIECI_MHZ * 1e6 * 2 * SZYNA_BIT / 8
KONTEKST_E5 = 600          # E5: krótki prompt + średnio połowa z 1024 generowanych tokenów

# ---------------------------------------------------------------------------
# Wygląd (dataviz: kolor = rodzina modelu, wypełnienie = kwantyzacja, kształt = rodzina)
# ---------------------------------------------------------------------------
KOLOR = {"Qwen": "#257de0", "Bielik": "#f47230", "Q4T": "#00b894"}
TEKST, TEKST2, SIATKA, OS, NEUTRALNY = "#191919", "#666666", "#e6e6e6", "#bdbdbd", "#9c9c9c"
NIEBIESKI = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
PORZADKOWA = ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]   # oceny 0-3 (rampa porządkowa)
MA_HATCHCOLOR = hasattr(Patch, "set_hatchcolor")
ZNACZNIK = {"Q4": "o", "Q8": "o", "Q4T": "D", "B4": "s", "B8": "s"}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
    "axes.edgecolor": OS, "axes.linewidth": 0.8, "axes.labelcolor": TEKST2, "text.color": TEKST,
    "xtick.color": TEKST2, "ytick.color": TEKST2, "xtick.labelsize": 8.5, "ytick.labelsize": 8.5,
    "axes.grid": True, "grid.color": SIATKA, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "legend.fontsize": 8.5, "savefig.dpi": 200, "hatch.linewidth": 0.9, "axes.titlelocation": "left",
    "axes.titleweight": "bold", "axes.titlecolor": TEKST,
})


def kolor(k):
    return KOLOR["Q4T"] if k == "Q4T" else KOLOR["Qwen"] if k.startswith("Q") else KOLOR["Bielik"]


def jasny(c, udzial=0.6):
    r, g, b = to_rgb(c)
    return (r + (1 - r) * udzial, g + (1 - g) * udzial, b + (1 - b) * udzial)


def q8(k):
    return k in ("Q8", "B8")


def styl_slupka(k):
    """Q8: ten sam kolor rodziny, jaśniejsze wypełnienie z teksturą 45° (druga zmienna bez nowego koloru)."""
    if q8(k):
        styl = dict(facecolor=jasny(kolor(k)), hatch="////", linewidth=0)
        # hatchcolor od matplotlib 3.11 (requirements.txt); starsze rysują teksturę kolorem krawędzi
        styl.update(dict(hatchcolor=kolor(k), edgecolor="none") if MA_HATCHCOLOR else dict(edgecolor=kolor(k)))
        return styl
    return dict(facecolor=kolor(k), linewidth=0)


def styl_znacznika(k, rozmiar=8):
    c = kolor(k)
    return dict(marker=ZNACZNIK[k], markersize=rozmiar, color=c, markeredgecolor=c, markeredgewidth=1.8,
                markerfacecolor="white" if q8(k) else c, linestyle="none")


def legenda_konf(konf, slupki=True):
    if slupki:
        return [Patch(label=OPIS[k], **{x: v for x, v in styl_slupka(k).items() if x != "linewidth"}) for k in konf]
    return [Line2D([], [], label=OPIS[k], **styl_znacznika(k, 7)) for k in konf]


def pl(x, n=2):
    """Liczba z przecinkiem dziesiętnym (raport po polsku)."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return f"{x:,.{n}f}".replace(",", " ").replace(".", ",")


def pl_p(p):
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "–"
    return "< 0,0001" if p < 0.0001 else pl(p, 4 if p < 0.001 else 3)


def os_pl(ax, n=0, os="y"):
    f = ticker.FuncFormatter(lambda v, _: pl(v, n))
    (ax.yaxis if os == "y" else ax.xaxis).set_major_formatter(f)


def figura(szer, wys, tytul, podtytul, zrodlo, **kw):
    """Figura z tytułem, podtytułem (wniosek) i stopką ze źródłem danych poza obszarem wykresu."""
    podtytul = textwrap.fill(podtytul, width=int(szer * 14.2))
    zrodlo = textwrap.fill(zrodlo, width=int(szer * 17.5))
    gora = 1 - (0.50 + 0.155 * (podtytul.count("\n") + 1)) / wys
    dol = (0.20 + 0.12 * (zrodlo.count("\n") + 1)) / wys
    fig, osie = plt.subplots(figsize=(szer, wys), **kw,
                             layout=ConstrainedLayoutEngine(rect=(0, dol, 1, gora - dol), h_pad=0.06, w_pad=0.06))
    fig.text(0.008, 1 - 0.10 / wys, tytul, fontsize=11.5, fontweight="bold", va="top", color=TEKST)
    fig.text(0.008, 1 - 0.36 / wys, podtytul, fontsize=8.8, va="top", color=TEKST2, linespacing=1.35)
    fig.text(0.008, 0.06 / wys, zrodlo, fontsize=7, va="bottom", color=TEKST2, linespacing=1.3)
    return fig, osie


def zapisz_wykres(fig, nazwa):
    fig.savefig(WYKRESY / nazwa, facecolor="white")
    plt.close(fig)
    ZAPISANE_WYKRESY.append(nazwa)


ZAPISANE_WYKRESY, ZAPISANE_TABELE, KONTROLE = [], [], []


# ---------------------------------------------------------------------------
# Statystyka pomocnicza
# ---------------------------------------------------------------------------
def srednia_ci(v):
    """(średnia, połowa szerokości 95% CI t-Studenta) - jak w e1_wydajnosc.srednia_ci."""
    v = np.asarray(v, dtype=float)
    if len(v) < 2:
        return (float(v[0]) if len(v) else math.nan), math.nan
    return float(v.mean()), T_975.get(len(v) - 1, 1.96) * float(v.std(ddof=1)) / math.sqrt(len(v))


def holm(p):
    """Skorygowane p Holma (kolejność wejścia zachowana); None pomijane."""
    idx = [i for i, x in enumerate(p) if x is not None and not math.isnan(x)]
    m = len(idx)
    wynik = [None] * len(p)
    biezace = 0.0
    for r, i in enumerate(sorted(idx, key=lambda i: p[i])):
        biezace = max(biezace, min(1.0, (m - r) * p[i]))
        wynik[i] = biezace
    return wynik


def p_wilcoxon(roznice):
    """Dokładny Wilcoxon; brak różnic niezerowych = p 1,0. Uwaga: funkcja zaokrągla do 4 miejsc,
    więc 0,0 oznacza p < 0,00005 (nie wolno go zamieniać na 1,0)."""
    p = wilcoxon_dokladny(list(roznice))
    return 1.0 if p is None else p


def mcnemar(x, y):
    """Dokładny McNemar = test znaków na parach niezgodnych (x poprawne / y błędne i odwrotnie)."""
    b, c = int(((x == 1) & (y == 0)).sum()), int(((x == 0) & (y == 1)).sum())
    return b, c, (test_znakow(b, c) if b + c else 1.0)


# ---------------------------------------------------------------------------
# Wczytanie danych
# ---------------------------------------------------------------------------
def csv(klucz, **kw):
    sciezka = WYNIKI / PLIKI[klucz]
    if not sciezka.exists():
        sys.exit(f"Brak pliku {sciezka} - analiza wymaga przebiegów końcowych w results/")
    return pd.read_csv(sciezka, **kw)


def logiczne(s):
    return s.astype(str).str.strip().str.lower().map({"true": 1.0, "false": 0.0, "1.0": 1.0, "0.0": 0.0})


def wczytaj():
    d = {}
    for k in ("e1", "e4"):
        t = csv(k)
        d[k] = t[t["blad"].isna()].copy()
    d["e5"] = csv("e5")

    e2 = csv("e2")
    e2 = e2[e2["kategoria"].isin(["K1", "K2", "K3", "K4"]) & ~e2["id"].isin(K1_WYKLUCZONE)].copy()
    e2["wynik"] = logiczne(e2["poprawna"])
    if e2["wynik"].isna().any():
        sys.exit("E2: odpowiedzi K1-K4 bez oceny - uruchom e2_jakosc.py --ocen")
    k5 = csv("e2_k5")
    k5 = k5[k5["kategoria"] == "K5"].copy()
    oceny = csv("k5_oceny")
    d["k5_oceny"] = oceny
    sedzia = oceny[oceny["oceniajacy"] == SEDZIA][["konfiguracja", "zadanie", "ocena"]]
    k5 = k5.merge(sedzia.rename(columns={"zadanie": "id"}), on=["konfiguracja", "id"], how="left")
    if k5["ocena"].isna().any():
        sys.exit("K5: brak oceny sędziego dla części odpowiedzi")
    k5["wynik"] = k5["ocena"] / 3
    kol = ["konfiguracja", "kategoria", "id", "wynik", "czas_s", "ucieta", "tokeny_wygenerowane",
           "tokeny_myslenia_przybl"]
    zad = pd.concat([e2[kol], k5[kol]], ignore_index=True)
    zad["ucieta"] = logiczne(zad["ucieta"])
    d["zadania"] = zad
    d["e2_wszystkie"] = csv("e2")       # z K6 (czasy i ucięcia rozmów)
    d["k6"] = csv("k6_werdykty")
    d["lt"] = csv("lt_odpowiedzi", sep=";")
    d["lt_wyniki"] = csv("lt_wyniki", sep=";")
    return d


# ---------------------------------------------------------------------------
# E1, E4, E5: wydajność
# ---------------------------------------------------------------------------
def e1_tabela(e1):
    w = []
    for k in KONF_E1:
        for r in ROZMIARY:
            g = e1[(e1["konfiguracja"] == k) & (e1["rozmiar"] == r)]
            gen, h = srednia_ci(g["generowanie_tps"])
            pre, hp = srednia_ci(g["prefill_tps"])
            w.append({"konfiguracja": k, "rozmiar": r, "n": len(g), "tokeny_promptu": g["tokeny_promptu"].mean(),
                      "prefill_tps": pre, "prefill_ci": hp, "generowanie_tps": gen, "generowanie_ci": h,
                      "ttft_ms": g["ttft_ms_klient"].mean(), "calkowity_s": g["calkowity_ms_klient"].mean() / 1000,
                      "vram_mib": g["vram_max_mib"].max(), "j_na_token": g["j_na_token"].mean(),
                      "j_na_token_ci": srednia_ci(g["j_na_token"])[1], "moc_w": g["moc_generowanie_w"].mean(),
                      "temp_min_c": g["temp_przed_c"].min(), "temp_max_c": g["temp_max_c"].max()})
    return pd.DataFrame(w)


def iloraz(d, x, y, miara="generowanie_tps", odwrotny=False):
    """Iloraz sparowany w tej samej rundzie i rozmiarze (Series z indeksem (runda, rozmiar))."""
    p = d.pivot_table(index=["runda", "rozmiar"], columns="konfiguracja", values=miara)
    return (p[y] / p[x]) if odwrotny else (p[x] / p[y])


def e1_ilorazy(e1):
    r = {f"{x}/{y}": iloraz(e1, x, y) for x, y in [("Q4", "B4"), ("Q8", "B8"), ("Q4", "Q8"), ("B4", "B8")]}
    r["efekt modelu (Qwen/Bielik)"] = np.sqrt(r["Q4/B4"] * r["Q8/B8"])
    r["efekt kwantyzacji (Q4/Q8)"] = np.sqrt(r["Q4/Q8"] * r["B4/B8"])
    r["interakcja"] = r["Q4/B4"] / r["Q8/B8"]
    w = []
    for nazwa, s in r.items():
        wiersz = {"porownanie": nazwa}
        for rozm in ROZMIARY:
            m, h = srednia_ci(s.xs(rozm, level="rozmiar"))
            wiersz[f"{rozm}"], wiersz[f"{rozm}_ci"] = m, h
        wiersz["lacznie"], wiersz["lacznie_ci"] = srednia_ci(s)
        wiersz["n_par"] = len(s)
        w.append(wiersz)
    return pd.DataFrame(w)


def e1_dryf(e1):
    w = []
    for k in KONF_E1:
        g = e1[e1["konfiguracja"] == k].groupby("runda").agg(gen=("generowanie_tps", "mean"),
                                                             temp=("temp_max_c", "mean"))
        nachylenie = np.polyfit(g.index, g["gen"], 1)[0]
        czulosc = np.polyfit(g["temp"], g["gen"], 1)[0]
        for runda, r in g.iterrows():
            w.append({"konfiguracja": k, "runda": runda, "generowanie_tps": r["gen"], "temp_c": r["temp"],
                      "dryf_proc_na_runde": 100 * nachylenie / g["gen"].mean(),
                      "czulosc_proc_na_c": 100 * czulosc / g["gen"].mean(),
                      "korelacja_temp": float(np.corrcoef(g["temp"], g["gen"])[0, 1])})
    return pd.DataFrame(w)


def roofline(e1t, e5):
    """Limit przepustowości pamięci: tok/s ≤ przepustowość / bajty czytane na token."""
    w = []
    for _, r in e1t.iterrows():
        k = r["konfiguracja"]
        kontekst = r["tokeny_promptu"] + 128      # średnio połowa z 256 generowanych tokenów
        bajty = WAGI_B[k] + KV_NA_TOKEN_B[k] * kontekst + STAN_REK_B[k]
        limit = PRZEPUSTOWOSC_B_S / bajty
        w.append({"zrodlo": "E1 (40 W, ~80°C)", "konfiguracja": k, "rozmiar": r["rozmiar"], "kontekst_tok": kontekst,
                  "bajty_na_token_gb": bajty / 1e9, "limit_tps": limit, "zmierzone_tps": r["generowanie_tps"],
                  "odsetek_limitu": 100 * r["generowanie_tps"] / limit,
                  "przepustowosc_osiagnieta_gb_s": r["generowanie_tps"] * bajty / 1e9})
    for k in ("Q4", "B4"):
        g = e5[e5["konfiguracja"] == k]
        bajty = WAGI_B[k] + KV_NA_TOKEN_B[k] * KONTEKST_E5 + STAN_REK_B[k]
        limit = PRZEPUSTOWOSC_B_S / bajty
        for faza, zakres in (("E5 0–30 s", (2, 30)), ("E5 120–300 s", (120, 300))):
            s = g[(g["t_s"] >= zakres[0]) & (g["t_s"] <= zakres[1])]
            tps, moc = s["tok_s"].mean(), s["moc_w"].mean()
            w.append({"zrodlo": f"{faza} ({moc:.0f} W)", "konfiguracja": k, "rozmiar": "–", "kontekst_tok": KONTEKST_E5,
                      "bajty_na_token_gb": bajty / 1e9, "limit_tps": limit, "zmierzone_tps": tps,
                      "odsetek_limitu": 100 * tps / limit, "przepustowosc_osiagnieta_gb_s": tps * bajty / 1e9})
    return pd.DataFrame(w)


def e4_tabela(e4):
    w = []
    for x, d in (("Q8", "Q8D"), ("B8", "B8D")):
        for miara, odwr in (("generowanie_tps", False), ("prefill_tps", False), ("ttft_ms_klient", True),
                            ("calkowity_ms_klient", True)):
            s = iloraz(e4, x, d, miara, odwrotny=odwr)
            wiersz = {"para": f"{x} / {d}", "miara": miara}
            for rozm in ROZMIARY:
                wiersz[rozm], wiersz[f"{rozm}_ci"] = srednia_ci(s.xs(rozm, level="rozmiar"))
            wiersz["lacznie"], wiersz["lacznie_ci"] = srednia_ci(s)
            w.append(wiersz)
    return pd.DataFrame(w)


def e4_srednie(e4):
    w = []
    for k in ("Q8", "Q8D", "B8", "B8D"):
        for r in ROZMIARY:
            g = e4[(e4["konfiguracja"] == k) & (e4["rozmiar"] == r)]
            m, h = srednia_ci(g["generowanie_tps"])
            w.append({"konfiguracja": k, "rozmiar": r, "generowanie_tps": m, "generowanie_ci": h,
                      "udzial_gpu_proc": g["udzial_gpu_proc"].mean(), "vram_mib": g["vram_max_mib"].max(),
                      "moc_w": g["moc_generowanie_w"].mean(), "temp_c": g["temp_max_c"].mean()})
    return pd.DataFrame(w)


# ---------------------------------------------------------------------------
# E2: jakość, czas, indeks, testy par
# ---------------------------------------------------------------------------
def macierz(zad, kat, kol="wynik"):
    m = zad[zad["kategoria"] == kat].pivot_table(index="id", columns="konfiguracja", values=kol)
    return m[KONF]


def jakosc_tabela(zad):
    w = []
    for kat in KATEGORIE:
        m, czas, uc = macierz(zad, kat), macierz(zad, kat, "czas_s"), macierz(zad, kat, "ucieta")
        mysl = macierz(zad, kat, "tokeny_myslenia_przybl")
        tok = macierz(zad, kat, "tokeny_wygenerowane")
        for k in KONF:
            n = int(m[k].notna().sum())
            if kat == "K5":
                oceny = (m[k] * 3).round().astype(int).tolist()
                dol, gora = bootstrap_ci(oceny)
                wynik, ci = 100 * m[k].mean(), (100 * dol / 3, 100 * gora / 3)
                srednia_0_3 = m[k].mean() * 3
            else:
                k_ok = int(m[k].sum())
                wynik, ci, srednia_0_3 = 100 * k_ok / n, wilson(k_ok, n), math.nan
            w.append({"kategoria": kat, "konfiguracja": k, "n": n, "wynik_proc": wynik, "ci_dol": ci[0],
                      "ci_gora": ci[1], "k5_srednia_0_3": srednia_0_3, "czas_sr_s": czas[k].mean(),
                      "czas_suma_s": czas[k].sum(), "uciete": int(uc[k].sum()), "tokeny_sr": tok[k].mean(),
                      "tokeny_myslenia_sr": mysl[k].mean()})
    return pd.DataFrame(w)


def indeks_bootstrap(zad):
    """Indeks K1-K5 (równe wagi, W28) i średni czas na zadanie; bootstrap warstwowy po zadaniach,
    ten sam wylosowany zestaw zadań dla wszystkich konfiguracji (pary pozostają sparowane)."""
    rng = np.random.default_rng(SEED)
    macierze = {kat: (macierz(zad, kat).to_numpy(), macierz(zad, kat, "czas_s").to_numpy()) for kat in KATEGORIE}
    n_zadan = sum(m.shape[0] for m, _ in macierze.values())
    ind = np.zeros((LOSOWANIA, len(KONF)))
    czas = np.zeros((LOSOWANIA, len(KONF)))
    for m, c in macierze.values():
        los = rng.integers(0, m.shape[0], size=(LOSOWANIA, m.shape[0]))
        ind += m[los].mean(axis=1) / len(KATEGORIE)
        czas += c[los].sum(axis=1) / n_zadan
    punkt_ind = sum(m.mean(axis=0) for m, _ in macierze.values()) / len(KATEGORIE)
    punkt_czas = sum(c.sum(axis=0) for _, c in macierze.values()) / n_zadan
    w = []
    for i, k in enumerate(KONF):
        roznica = ind[:, i] - ind[:, KONF.index("Q4")]
        w.append({"konfiguracja": k, "indeks_proc": 100 * punkt_ind[i],
                  "indeks_ci_dol": 100 * np.percentile(ind[:, i], 2.5),
                  "indeks_ci_gora": 100 * np.percentile(ind[:, i], 97.5),
                  "roznica_vs_q4_pp": 100 * (punkt_ind[i] - punkt_ind[KONF.index("Q4")]),
                  "roznica_ci_dol": 100 * np.percentile(roznica, 2.5),
                  "roznica_ci_gora": 100 * np.percentile(roznica, 97.5),
                  "czas_na_zadanie_s": punkt_czas[i],
                  "czas_ci_dol": np.percentile(czas[:, i], 2.5), "czas_ci_gora": np.percentile(czas[:, i], 97.5),
                  "n_zadan": n_zadan})
    t = pd.DataFrame(w)
    t["front_pareto"] = [not any((o["indeks_proc"] >= r["indeks_proc"]) and (o["czas_na_zadanie_s"] <= r["czas_na_zadanie_s"])
                                 and ((o["indeks_proc"] > r["indeks_proc"]) or (o["czas_na_zadanie_s"] < r["czas_na_zadanie_s"]))
                                 for _, o in t.iterrows()) for _, r in t.iterrows()]
    return t


def k6_rozmowy(k6, oceniajacy=SEDZIA):
    """Werdykty tur -> wynik rozmowy (wygrywa konfiguracja z większą liczbą wygranych tur)."""
    v = k6[k6["oceniajacy"] == oceniajacy]
    w = []
    for x, y in PARY_K6:
        g = v[v["para"] == f"{x}:{y}"]
        for zakres in ("tura 1", "tura 2", "rozmowa"):
            if zakres == "rozmowa":
                wx = wy = rem = 0
                for _, p in g.groupby("porownanie"):
                    a, b = (p["zwyciezca"] == x).sum(), (p["zwyciezca"] == y).sum()
                    wx, wy, rem = wx + (a > b), wy + (b > a), rem + (a == b)
            else:
                t = g[g["tura"] == int(zakres[-1])]
                wx, wy = int((t["zwyciezca"] == x).sum()), int((t["zwyciezca"] == y).sum())
                rem = len(t) - wx - wy
            dol, gora = wilson(wx, wx + wy) if wx + wy else (math.nan, math.nan)
            w.append({"para": f"{x} vs {y}", "x": x, "y": y, "zakres": zakres, "n": wx + wy + rem,
                      "wygrane_x": int(wx), "remisy": int(rem), "wygrane_y": int(wy),
                      "odsetek_x_proc": 100 * (wx + 0.5 * rem) / (wx + wy + rem),
                      "rozstrzygniete_x_proc": 100 * wx / (wx + wy) if wx + wy else math.nan,
                      "ci_dol": dol, "ci_gora": gora, "p": test_znakow(int(wx), int(wy)) if wx + wy else 1.0})
    return pd.DataFrame(w)


def lt_na_zadanie(lt):
    lt = lt.copy()
    lt["na_100"] = 100 * lt["bledy"] / lt["slowa"]
    return lt.pivot_table(index=["kategoria", "id"], columns="konfiguracja", values="na_100")


def testy_par(zad, k6r, lt):
    """Wszystkie porównania par w jednej tabeli; Holm w obrębie kategorii (rodziny), W28."""
    w = []
    for kat in KATEGORIE:
        m = macierz(zad, kat)
        for x, y in PARY:
            if kat == "K5":
                roz = (m[x] - m[y]) * 3
                w.append({"kategoria": kat, "para": f"{x} vs {y}", "metoda": "Wilcoxon (dokładny), oceny sędziego 0–3",
                          "n": len(roz), "x_lepsza": int((roz > 0).sum()), "remis": int((roz == 0).sum()),
                          "y_lepsza": int((roz < 0).sum()), "efekt": float(roz.mean()), "efekt_jednostka": "pkt (0–3)",
                          "p": p_wilcoxon(roz)})
            else:
                b, c, p = mcnemar(m[x], m[y])
                w.append({"kategoria": kat, "para": f"{x} vs {y}", "metoda": "McNemar (dokładny)", "n": len(m),
                          "x_lepsza": b, "remis": len(m) - b - c, "y_lepsza": c,
                          "efekt": 100 * (m[x].mean() - m[y].mean()), "efekt_jednostka": "p.p.", "p": p})
    for _, r in k6r[k6r["zakres"] == "rozmowa"].iterrows():
        w.append({"kategoria": "K6", "para": r["para"], "metoda": "test znaków (dokładny), rozmowy, sędzia",
                  "n": r["n"], "x_lepsza": r["wygrane_x"], "remis": r["remisy"], "y_lepsza": r["wygrane_y"],
                  "efekt": r["odsetek_x_proc"], "efekt_jednostka": "% wygranych X", "p": r["p"]})
    for x, y in PARY:
        p = lt[[x, y]].dropna()
        roz = p[x] - p[y]     # > 0: X ma więcej błędów
        w.append({"kategoria": "LanguageTool", "para": f"{x} vs {y}", "metoda": "Wilcoxon (dokładny), błędy na 100 słów",
                  "n": len(roz), "x_lepsza": int((roz < 0).sum()), "remis": int((roz == 0).sum()),
                  "y_lepsza": int((roz > 0).sum()), "efekt": float(roz.mean()), "efekt_jednostka": "błędy/100 słów (X − Y)",
                  "p": p_wilcoxon(roz)})
    t = pd.DataFrame(w)
    t["p_holm"] = np.nan
    for kat, g in t.groupby("kategoria", sort=False):
        t.loc[g.index, "p_holm"] = holm(g["p"].tolist())
    t["istotne_holm"] = t["p_holm"] < 0.05
    return t


def lt_konfiguracje(ltw):
    t = ltw[(ltw["typ"] == "konfiguracja") & (ltw["wariant"] == "glowny")]
    return t[["zakres", "konfiguracja", "odpowiedzi", "slowa", "bledy", "na_100_slow", "ci_dol", "ci_gora",
              "pisownia_na_100", "gramatyka_na_100", "interpunkcja_na_100"]].reset_index(drop=True)


def myslenie_tabela(zad, e2w):
    """Koszt trybu myślenia: tokeny, czas i ucięcia Q4T względem Q4 w każdej kategorii."""
    k6 = e2w[e2w["kategoria"] == "K6"].copy()
    k6["ucieta"] = logiczne(k6["ucieta"])
    caly = pd.concat([zad, k6[zad.columns.intersection(k6.columns)]], ignore_index=True)
    w = []
    for kat in KATEGORIE + ["K6"]:
        g = caly[caly["kategoria"] == kat]
        a, b = g[g["konfiguracja"] == "Q4"], g[g["konfiguracja"] == "Q4T"]
        w.append({"kategoria": kat, "n": len(b), "tokeny_myslenia_sr": b["tokeny_myslenia_przybl"].mean(),
                  "tokeny_q4t_sr": b["tokeny_wygenerowane"].mean(), "tokeny_q4_sr": a["tokeny_wygenerowane"].mean(),
                  "czas_q4t_s": b["czas_s"].mean(), "czas_q4_s": a["czas_s"].mean(),
                  "krotnosc_czasu": b["czas_s"].mean() / a["czas_s"].mean(),
                  "uciete_q4t": int(b["ucieta"].sum()), "uciete_q4t_proc": 100 * b["ucieta"].mean()})
    return pd.DataFrame(w)


# ---------------------------------------------------------------------------
# Tabele: CSV (kropka) i Markdown (przecinek)
# ---------------------------------------------------------------------------
def do_md(df):
    w = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    w += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(w) + "\n"


def zapisz_tabele(nazwa, dane, md, opis):
    dane.to_csv(TABELE / f"{nazwa}.csv", index=False, float_format="%.6g")
    (TABELE / f"{nazwa}.md").write_text(f"<!-- {opis}. Wygenerowane przez analysis/analiza.py -->\n\n" + do_md(md),
                                        encoding="utf-8")
    ZAPISANE_TABELE.append(nazwa)


def pm(m, h, n=2):
    return f"{pl(m, n)} ± {pl(h, n)}"


def tabele(w):
    t = w["e1"]
    zapisz_tabele("t01_e1_wydajnosc", t, pd.DataFrame({
        "Konf.": t["konfiguracja"], "Rozmiar": t["rozmiar"], "Tokeny promptu": t["tokeny_promptu"].map(lambda v: pl(v, 0)),
        "Prefill [tok/s]": t["prefill_tps"].map(lambda v: pl(v, 0)),
        "Generowanie [tok/s]": [pm(a, b) for a, b in zip(t["generowanie_tps"], t["generowanie_ci"])],
        "TTFT [ms]": t["ttft_ms"].map(lambda v: pl(v, 0)), "Całkowity [s]": t["calkowity_s"].map(lambda v: pl(v, 1)),
        "VRAM [MiB]": t["vram_mib"].map(lambda v: pl(v, 0)), "J/tok": t["j_na_token"].map(lambda v: pl(v, 2)),
        "Temp. [°C]": [f"{a:.0f}–{b:.0f}" for a, b in zip(t["temp_min_c"], t["temp_max_c"])]}),
        "E1: średnia z 10 rund, generowanie ± połowa 95% CI (t-Studenta)")

    t = w["e1_ilorazy"]
    zapisz_tabele("t02_e1_ilorazy", t, pd.DataFrame({
        "Porównanie (generowanie)": t["porownanie"],
        **{r: [pm(a, b, 3) for a, b in zip(t[r], t[f"{r}_ci"])] for r in ROZMIARY},
        "Łącznie": [pm(a, b, 3) for a, b in zip(t["lacznie"], t["lacznie_ci"])], "Pary": t["n_par"]}),
        "E1: ilorazy sparowane w tej samej rundzie i rozmiarze, 95% CI; efekty układu 2²")

    t = w["e4"]
    zapisz_tabele("t03_e4_ilorazy", t, pd.DataFrame({
        "Para": t["para"], "Miara": t["miara"],
        **{r: [pm(a, b) for a, b in zip(t[r], t[f"{r}_ci"])] for r in ROZMIARY},
        "Łącznie": [pm(a, b) for a, b in zip(t["lacznie"], t["lacznie_ci"])]}),
        "E4: num_gpu 99 vs przydział domyślny; > 1 = przydział domyślny gorszy")

    t = w["roofline"]
    zapisz_tabele("t04_roofline", t, pd.DataFrame({
        "Pomiar": t["zrodlo"], "Konf.": t["konfiguracja"], "Rozmiar": t["rozmiar"],
        "Bajty na token [GB]": t["bajty_na_token_gb"].map(lambda v: pl(v, 3)),
        "Limit [tok/s]": t["limit_tps"].map(lambda v: pl(v, 1)), "Zmierzone [tok/s]": t["zmierzone_tps"].map(lambda v: pl(v, 1)),
        "% limitu": t["odsetek_limitu"].map(lambda v: pl(v, 0)),
        "Osiągnięta przepustowość [GB/s]": t["przepustowosc_osiagnieta_gb_s"].map(lambda v: pl(v, 0))}),
        f"Roofline: limit = {PRZEPUSTOWOSC_B_S / 1e9:.0f} GB/s / bajty czytane na token (wagi + cache KV + stan rekurencyjny)")

    t = w["jakosc"]
    md = t.pivot(index="konfiguracja", columns="kategoria", values="wynik_proc").loc[KONF]
    dol = t.pivot(index="konfiguracja", columns="kategoria", values="ci_dol").loc[KONF]
    gora = t.pivot(index="konfiguracja", columns="kategoria", values="ci_gora").loc[KONF]
    ind = w["indeks"].set_index("konfiguracja").loc[KONF]
    tab = pd.DataFrame({"Konf.": KONF})
    for kat in KATEGORIE:
        tab[NAZWY_KAT[kat]] = [f"{pl(md.loc[k, kat], 1)} ({pl(dol.loc[k, kat], 0)}–{pl(gora.loc[k, kat], 0)})" for k in KONF]
    tab["Indeks K1–K5"] = [f"{pl(r['indeks_proc'], 1)} ({pl(r['indeks_ci_dol'], 1)}–{pl(r['indeks_ci_gora'], 1)})"
                           for _, r in ind.iterrows()]
    tab["Czas na zadanie [s]"] = [pl(v, 1 if v >= 1 else 2) for v in ind["czas_na_zadanie_s"]]
    zapisz_tabele("t05_jakosc", t, tab, "E2: wynik kategorii w % (95% CI: Wilson dla K1–K4, bootstrap dla K5 = "
                  "średnia sędziego / 3); indeks = średnia K1–K5 z równymi wagami, CI z bootstrapu warstwowego (W28)")

    t = w["indeks"]
    zapisz_tabele("t06_kompromis", t, pd.DataFrame({
        "Konf.": t["konfiguracja"], "Opis": t["konfiguracja"].map(OPIS),
        "Indeks K1–K5 [%]": [f"{pl(a, 1)} ({pl(b, 1)}–{pl(c, 1)})" for a, b, c in
                             zip(t["indeks_proc"], t["indeks_ci_dol"], t["indeks_ci_gora"])],
        "Różnica vs Q4 [p.p.]": [("–" if k == "Q4" else f"{pl(a, 1)} ({pl(b, 1)}…{pl(c, 1)})") for k, a, b, c in
                                 zip(t["konfiguracja"], t["roznica_vs_q4_pp"], t["roznica_ci_dol"], t["roznica_ci_gora"])],
        "Czas na zadanie [s]": [f"{pl(a, 2)} ({pl(b, 2)}–{pl(c, 2)})" for a, b, c in
                                zip(t["czas_na_zadanie_s"], t["czas_ci_dol"], t["czas_ci_gora"])],
        "Front Pareto": t["front_pareto"].map({True: "tak", False: "nie"})}),
        "Kompromis jakość–czas: indeks K1–K5 i średni czas na zadanie w E2 (123 zadania), 95% CI z bootstrapu")

    t = w["testy"]
    zapisz_tabele("t07_testy_par", t, pd.DataFrame({
        "Kategoria": t["kategoria"], "Para (X vs Y)": t["para"], "Metoda": t["metoda"], "n": t["n"],
        "X lepsza / remis / Y lepsza": [f"{a} / {b} / {c}" for a, b, c in zip(t["x_lepsza"], t["remis"], t["y_lepsza"])],
        "Efekt": [f"{pl(e, 2 if j != 'p.p.' else 1)} {j}" for e, j in zip(t["efekt"], t["efekt_jednostka"])],
        "p": t["p"].map(pl_p), "p (Holm)": t["p_holm"].map(pl_p),
        "Istotne po korekcie": t["istotne_holm"].map({True: "**tak**", False: "nie"})}),
        "Wszystkie porównania par; korekta Holma w obrębie kategorii (5 par, w K6 3 pary), W28")

    t = w["k6"]
    zapisz_tabele("t08_k6", t, pd.DataFrame({
        "Para": t["para"], "Zakres": t["zakres"], "X / remis / Y": [f"{a} / {b} / {c}" for a, b, c in
                                                                  zip(t["wygrane_x"], t["remisy"], t["wygrane_y"])],
        "Odsetek X [%]": t["odsetek_x_proc"].map(lambda v: pl(v, 1)),
        "Rozstrzygnięte X [%] (95% CI)": [f"{pl(a, 1)} ({pl(b, 1)}–{pl(c, 1)})" for a, b, c in
                                          zip(t["rozstrzygniete_x_proc"], t["ci_dol"], t["ci_gora"])],
        "p": t["p"].map(pl_p)}), "K6: sędzia LLM, wygrane tur i rozmów, test znaków")

    t = w["lt"]
    zapisz_tabele("t09_languagetool", t, pd.DataFrame({
        "Zakres": t["zakres"], "Konf.": t["konfiguracja"], "Odpowiedzi": t["odpowiedzi"], "Słowa": t["slowa"],
        "Błędy na 100 słów (95% CI)": [f"{pl(a)} ({pl(b)}–{pl(c)})" for a, b, c in zip(t["na_100_slow"], t["ci_dol"], t["ci_gora"])],
        "Pisownia": t["pisownia_na_100"].map(pl), "Gramatyka": t["gramatyka_na_100"].map(pl),
        "Interpunkcja": t["interpunkcja_na_100"].map(pl)}), "LanguageTool (wariant główny, po W27b)")

    t = w["myslenie"]
    zapisz_tabele("t10_koszt_myslenia", t, pd.DataFrame({
        "Kategoria": t["kategoria"], "n": t["n"], "Tokeny myślenia (śr.)": t["tokeny_myslenia_sr"].map(lambda v: pl(v, 0)),
        "Tokeny Q4T / Q4": [f"{pl(a, 0)} / {pl(b, 0)}" for a, b in zip(t["tokeny_q4t_sr"], t["tokeny_q4_sr"])],
        "Czas Q4T / Q4 [s]": [f"{pl(a, 1)} / {pl(b, 1)}" for a, b in zip(t["czas_q4t_s"], t["czas_q4_s"])],
        "Krotność czasu": t["krotnosc_czasu"].map(lambda v: "×" + pl(v, 1)),
        "Ucięte Q4T": [f"{a} ({pl(b, 0)}%)" for a, b in zip(t["uciete_q4t"], t["uciete_q4t_proc"])]}),
        "Koszt trybu myślenia: Q4T względem Q4 (limit 3072 tokenów na myślenie i odpowiedź). K6: rozmowa dwuturowa "
        "(tokeny i czas obu tur), ucięta = co najmniej jedna tura ucięta")

    t = w["e4_srednie"]
    zapisz_tabele("t11_e4_wydajnosc", t, pd.DataFrame({
        "Konf.": t["konfiguracja"], "Rozmiar": t["rozmiar"],
        "Generowanie [tok/s]": [pm(a, b) for a, b in zip(t["generowanie_tps"], t["generowanie_ci"])],
        "Model na GPU [%]": t["udzial_gpu_proc"].map(lambda v: pl(v, 1)), "VRAM [MiB]": t["vram_mib"].map(lambda v: pl(v, 0)),
        "Moc GPU [W]": t["moc_w"].map(lambda v: pl(v, 1)), "Temp. [°C]": t["temp_c"].map(lambda v: pl(v, 1))}),
        "E4: średnie z 5 rund")


# ---------------------------------------------------------------------------
# Wykresy
# ---------------------------------------------------------------------------
def log_os_x(ax, wartosci=(0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200)):
    ax.set_xscale("log")
    ax.xaxis.set_major_locator(ticker.FixedLocator(wartosci))
    ax.xaxis.set_minor_locator(ticker.NullLocator())
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: pl(v, 1 if v < 1 else 0)))


def w01_kompromis(ind):
    t0 = ind.set_index("konfiguracja")
    fig, ax = figura(8.4, 5.6, "Kompromis jakość–czas: 5 konfiguracji",
                     f"Q4 jest najszybsze i ma najwyższy indeks bez trybu myślenia; myślenie (Q4T) dodaje "
                     f"{pl(t0.loc['Q4T', 'roznica_vs_q4_pp'], 1)} p.p. indeksu za ×"
                     f"{pl(t0.loc['Q4T', 'czas_na_zadanie_s'] / t0.loc['Q4', 'czas_na_zadanie_s'], 0)} dłuższy czas. "
                     "Q8 nic nie dodaje, a Bielik jest niżej głównie przez wykonywanie poleceń (K4). "
                     "Indeks: średnia K1–K5 z równymi wagami, te same 123 zadania; wąsy: 95% CI (bootstrap).",
                     "Źródło: E2, K1–K4 results/e2_20261124_190051, K5 e2_20261128_223952 (ocena sędziego). Metoda: W28.")
    t = ind.set_index("konfiguracja")
    front = t[t["front_pareto"]].sort_values("czas_na_zadanie_s")
    ax.plot(front["czas_na_zadanie_s"], front["indeks_proc"], color=NEUTRALNY, lw=1.2, zorder=1)
    przes = {"Q4": (-12, 10), "Q8": (12, 12), "B4": (-12, -4), "B8": (12, -10), "Q4T": (-12, 12)}
    for k in KONF:
        r = t.loc[k]
        ax.errorbar(r["czas_na_zadanie_s"], r["indeks_proc"],
                    xerr=[[r["czas_na_zadanie_s"] - r["czas_ci_dol"]], [r["czas_ci_gora"] - r["czas_na_zadanie_s"]]],
                    yerr=[[r["indeks_proc"] - r["indeks_ci_dol"]], [r["indeks_ci_gora"] - r["indeks_proc"]]],
                    ecolor=jasny(kolor(k), 0.35), elinewidth=1.2, capsize=0, zorder=2, **styl_znacznika(k, 9))
        dx, dy = przes[k]
        ax.annotate(f"{k} · {OPIS[k]}\n{pl(r['indeks_proc'], 1)}%, {pl(r['czas_na_zadanie_s'], 1)} s",
                    (r["czas_na_zadanie_s"], r["indeks_proc"]), xytext=(dx, dy), textcoords="offset points",
                    ha="right" if dx < 0 else "left", va="bottom" if dy > 0 else "top", fontsize=8.3, color=TEKST)
    if len(front) > 1:
        a, b = front.iloc[-2], front.iloc[-1]
        ax.annotate("front Pareto", (math.sqrt(a["czas_na_zadanie_s"] * b["czas_na_zadanie_s"]),
                                     (a["indeks_proc"] + b["indeks_proc"]) / 2),
                    xytext=(0, 8), textcoords="offset points", fontsize=8, color=TEKST2, ha="center")
    log_os_x(ax)
    dol = math.floor(t["indeks_ci_dol"].min() / 10) * 10 - 5
    ax.set_ylim(max(0, dol), min(100, math.ceil(t["indeks_ci_gora"].max() / 10) * 10 + 5))
    ax.set_xlim(t["czas_ci_dol"].min() / 2.2, t["czas_ci_gora"].max() * 2.2)
    ax.set_xlabel("Średni czas na zadanie [s], skala logarytmiczna →  wolniej")
    ax.set_ylabel("Indeks jakości K1–K5 [%]  ↑ lepiej")
    os_pl(ax, 0)
    ax.legend(handles=legenda_konf(KONF, slupki=False) + [Line2D([], [], color=NEUTRALNY, lw=1.2, label="front Pareto")],
              loc="lower right", ncols=2)
    zapisz_wykres(fig, "01_kompromis_jakosc_czas.png")


def w02_kategorie(jak):
    fig, osie = figura(10, 6.4, "Jakość i czas w każdej kategorii",
                       "Indeks z wykresu 01 rozbity na kategorie. Oś X: średni czas na zadanie w danej kategorii "
                       "(log). Wąsy: 95% CI (Wilson; K5: bootstrap).",
                       "Źródło: E2 (te same pliki co wykres 01). K5 = średnia ocena sędziego 0–3 przeliczona na %.",
                       nrows=2, ncols=3, sharey=True)
    osie = osie.ravel()
    for i, kat in enumerate(KATEGORIE):
        ax = osie[i]
        g = jak[jak["kategoria"] == kat].set_index("konfiguracja")
        for k in KONF:
            r = g.loc[k]
            ax.errorbar(r["czas_sr_s"], r["wynik_proc"], yerr=[[r["wynik_proc"] - r["ci_dol"]], [r["ci_gora"] - r["wynik_proc"]]],
                        ecolor=jasny(kolor(k), 0.35), elinewidth=1.2, capsize=0, **styl_znacznika(k, 7))
        ax.set_title(f"{NAZWY_KAT[kat]} (n = {int(g['n'].iloc[0])})", fontsize=9.5)
        log_os_x(ax)
        lo, hi = g["czas_sr_s"].min(), g["czas_sr_s"].max()
        ax.set_xlim(lo / 2.5, hi * 3)
        ax.set_ylim(0, 105)
        ax.set_xlabel("czas na zadanie [s]")
        if i % 3 == 0:
            ax.set_ylabel("wynik [%]")
    osie[5].axis("off")
    osie[5].legend(handles=legenda_konf(KONF, slupki=False), loc="center left", title="Konfiguracja",
                   title_fontsize=9, alignment="left")
    zapisz_wykres(fig, "02_kompromis_kategorie.png")


def slupki_grupowane(ax, tab, konf, kol, ci=None, grupy=ROZMIARY, szer=0.19):
    for i, k in enumerate(konf):
        g = tab[tab["konfiguracja"] == k].set_index("rozmiar").loc[grupy]
        x = np.arange(len(grupy)) + (i - (len(konf) - 1) / 2) * (szer + 0.02)
        ax.bar(x, g[kol], width=szer, **styl_slupka(k), zorder=2)
        if ci:
            ax.errorbar(x, g[kol], yerr=g[ci], fmt="none", ecolor=TEKST2, elinewidth=1, capsize=2, zorder=3)
    ax.set_xticks(np.arange(len(grupy)), [f"{r}" for r in grupy])
    ax.xaxis.grid(False)


def w03_e1_generowanie(e1t):
    fig, ax = figura(8, 4.6, "E1: szybkość generowania",
                     "Średnia z 10 rund przeplatanych przy ~80°C (zakres 75–83°C), 256 tokenów. Wąsy: 95% CI. "
                     "Wartości bezwzględne zależą od temperatury (W22); porównania: ilorazy (wykres 06).",
                     "Źródło: results/e1_20261124_085842_pomiary.csv (przebieg 2). S/M/L: prompt ok. 250 / 1400 / 3200 tokenów.")
    slupki_grupowane(ax, e1t, KONF_E1, "generowanie_tps", "generowanie_ci")
    ax.set_xticks(range(3), ["S (~250 tok.)", "M (~1400 tok.)", "L (~3200 tok.)"])
    ax.set_ylabel("generowanie [tok/s]")
    os_pl(ax, 0)
    ax.legend(handles=legenda_konf(KONF_E1), ncols=4, loc="upper center", bbox_to_anchor=(0.5, 1.12))
    ax.set_ylim(0, e1t["generowanie_tps"].max() * 1.15)
    zapisz_wykres(fig, "03_e1_generowanie.png")


def w04_e1_prefill_ttft(e1t):
    fig, (a, b) = figura(10, 4.4, "E1: przetwarzanie promptu (prefill) i czas do pierwszego tokenu",
                         "Qwen przetwarza długie prompty o 33–40% szybciej; mimo ~11% więcej tokenów na ten sam tekst "
                         "ma krótszy TTFT przy M i L.",
                         "Źródło: results/e1_20261124_085842_pomiary.csv. Średnie z 10 rund; wąsy: 95% CI.", ncols=2)
    slupki_grupowane(a, e1t, KONF_E1, "prefill_tps", "prefill_ci")
    a.set_title("Prefill [tok/s]")
    a.set_ylabel("tok/s")
    os_pl(a, 0)
    for k in KONF_E1:
        g = e1t[e1t["konfiguracja"] == k]
        b.plot(g["tokeny_promptu"], g["ttft_ms"] / 1000, lw=2, **{**styl_znacznika(k, 7), "linestyle": "-"})
    b.set_title("Czas do pierwszego tokenu [s]")
    b.set_xlabel("tokeny promptu")
    b.set_ylabel("TTFT [s]")
    os_pl(b, 1)
    b.xaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: pl(v, 0)))
    b.legend(handles=legenda_konf(KONF_E1, slupki=False), loc="upper left")
    zapisz_wykres(fig, "04_e1_prefill_ttft.png")


def w05_e1_vram_energia(e1t, e1):
    fig, (a, b) = figura(10, 3.9, "E1: pamięć GPU i energia na token",
                         "Q8 mieści się w 6 GB z zapasem tylko 370–680 MiB (system zajmuje ~250 MiB). Q4 zużywa ~22% mniej energii na token "
                         "(przy stałej mocy ~40 W J/tok to odwrotność szybkości).",
                         "Źródło: results/e1_20261124_085842_pomiary.csv. VRAM: maksimum w trakcie pomiaru (num_ctx 4096). "
                         "Energia: tylko GPU, z nvidia-smi co 200 ms.", ncols=2)
    vram = e1t.groupby("konfiguracja")["vram_mib"].max().loc[KONF_E1]
    y = np.arange(len(KONF_E1))[::-1]
    for yy, k in zip(y, KONF_E1):
        a.barh(yy, vram[k], height=0.6, **styl_slupka(k), zorder=2)
        a.annotate(f"{pl(vram[k], 0)} MiB", (vram[k], yy), xytext=(-4, 0), textcoords="offset points",
                   ha="right", va="center", fontsize=8, color=TEKST if not q8(k) else TEKST)
    a.axvline(6144, color=TEKST, lw=1)
    a.annotate("6 GB", (6144, y.max() + 0.4), ha="left", fontsize=7.5, color=TEKST2, xytext=(3, 0),
               textcoords="offset points")
    a.set_yticks(y, [OPIS[k] for k in KONF_E1])
    a.set_xlim(0, 6600)
    a.set_title("VRAM [MiB]")
    a.yaxis.grid(False)
    os_pl(a, 0, "x")
    jt = {k: srednia_ci(e1[e1["konfiguracja"] == k]["j_na_token"]) for k in KONF_E1}
    for yy, k in zip(y, KONF_E1):
        b.barh(yy, jt[k][0], height=0.6, **styl_slupka(k), zorder=2)
        b.errorbar(jt[k][0], yy, xerr=jt[k][1], fmt="none", ecolor=TEKST2, elinewidth=1, capsize=2, zorder=3)
        b.annotate(pl(jt[k][0], 2), (jt[k][0] + jt[k][1], yy), xytext=(4, 0), textcoords="offset points",
                   va="center", fontsize=8)
    b.set_yticks(y, [OPIS[k] for k in KONF_E1])
    b.set_title("Energia GPU na wygenerowany token [J/tok]")
    b.set_xlim(0, max(v[0] for v in jt.values()) * 1.2)
    b.yaxis.grid(False)
    b.xaxis.set_major_locator(ticker.MultipleLocator(0.5))
    os_pl(b, 1, "x")
    zapisz_wykres(fig, "05_e1_vram_energia.png")


def w06_e1_ilorazy(il):
    fig, ax = figura(8.4, 4.4, "E1: ilorazy sparowane i efekty układu 2²",
                     "Kwantyzacja zmienia szybkość generowania ~5,5× mocniej niż wybór modelu (w skali logarytmicznej); "
                     "interakcja praktycznie zerowa.",
                     "Źródło: results/e1_20261124_085842_pomiary.csv. Iloraz w tej samej rundzie i rozmiarze (30 par), "
                     "średnia i 95% CI; punkty szare: S, M, L osobno.")
    kolej = ["Q4/B4", "Q8/B8", "efekt modelu (Qwen/Bielik)", "Q4/Q8", "B4/B8", "efekt kwantyzacji (Q4/Q8)", "interakcja"]
    t = il.set_index("porownanie").loc[kolej]
    y = np.arange(len(kolej))[::-1]
    ax.axvline(1, color=TEKST2, lw=0.8)
    for yy, (nazwa, r) in zip(y, t.iterrows()):
        for rozm in ROZMIARY:
            ax.plot(r[rozm], yy + 0.18, marker="o", markersize=3.5, color=NEUTRALNY, linestyle="none")
        efekt = nazwa.startswith("efekt") or nazwa == "interakcja"
        ax.errorbar(r["lacznie"], yy, xerr=r["lacznie_ci"], fmt="D" if efekt else "o", markersize=6.5,
                    color=TEKST, ecolor=TEKST, elinewidth=1.2, capsize=3)
        ax.annotate(f"×{pl(r['lacznie'], 3)} ± {pl(r['lacznie_ci'], 3)}", (r["lacznie"], yy), xytext=(9, -1),
                    textcoords="offset points", va="center", fontsize=8)
    ax.set_yticks(y, kolej)
    ax.set_xlim(0.95, 1.38)
    ax.set_xlabel("iloraz szybkości generowania (> 1: pierwsza konfiguracja szybsza)")
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: pl(v, 2)))
    ax.yaxis.grid(False)
    zapisz_wykres(fig, "06_e1_ilorazy.png")


def w07_e1_dryf(dryf):
    d0 = dryf.drop_duplicates("konfiguracja").set_index("konfiguracja")
    fig, (a, b) = figura(10, 4.2, "E1: dryf termiczny w trakcie pomiaru (W22)",
                         f"GPU nagrzewało się przez cały przebieg; generowanie spadało o "
                         f"{pl(-d0['dryf_proc_na_runde'].max(), 1)}–{pl(-d0['dryf_proc_na_runde'].min(), 1)}% na rundę we "
                         "wszystkich konfiguracjach. Przeplatanie rund sprawia, że dryf jest wspólny i znosi się w ilorazach.",
                         "Źródło: results/e1_20261124_085842_pomiary.csv. Średnia S, M, L w rundzie; temperatura: maksimum "
                         "w trakcie pomiaru, średnia z konfiguracji.", ncols=2)
    for k in KONF_E1:
        g = dryf[dryf["konfiguracja"] == k]
        a.plot(g["runda"], g["generowanie_tps"], lw=2, **{**styl_znacznika(k, 6), "linestyle": "-"})
    a.set_title("Generowanie [tok/s] w kolejnych rundach")
    a.set_xlabel("runda")
    a.set_xticks(range(1, 11))
    a.legend(handles=legenda_konf(KONF_E1, slupki=False), loc="upper right", ncols=2)
    a.set_ylim(a.get_ylim()[0], a.get_ylim()[1] + 1.5)
    os_pl(a, 0)
    t = dryf.groupby("runda")["temp_c"].mean()
    b.plot(t.index, t.values, color=TEKST2, lw=2, marker="o", markersize=5)
    b.set_title("Temperatura GPU [°C]")
    b.set_xlabel("runda")
    b.set_xticks(range(1, 11))
    os_pl(b, 0)
    zapisz_wykres(fig, "07_e1_dryf_termiczny.png")


def w08_roofline(rf):
    gb_s = PRZEPUSTOWOSC_B_S / 1e9
    fig, ax = figura(8.4, 5.2, "Roofline: zmierzona szybkość względem limitu przepustowości pamięci",
                     f"Limit = {pl(gb_s, 0)} GB/s / bajty czytane na token. Przy 40 W generowanie osiąga tylko 31–43% limitu, "
                     "a w boost (~60 W) Q4 do 67%. W stanie ustalonym ogranicza budżet mocy (zegar rdzenia), nie pamięć; "
                     "dlatego Q4 jest tylko ×1,28 szybsze od Q8, choć czyta 1,7 raza mniej bajtów.",
                     "Źródło: E1 (results/e1_20261124_085842), E5 (e5_20261123_192938); bajty: nagłówki GGUF "
                     "(analysis/rozmiary_gguf.py). Przepustowość z zegara pamięci 5501 MHz w nvidia-smi.")
    x = np.linspace(2.3, 5.6, 100)
    ax.plot(x, gb_s / x, color=TEKST, lw=1.4)
    ax.annotate(f"limit pamięci {pl(gb_s, 0)} GB/s", (2.45, gb_s / 2.45), xytext=(6, 4), textcoords="offset points",
                fontsize=8, color=TEKST)
    e1 = rf[rf["zrodlo"].str.startswith("E1")]
    for k in KONF_E1:
        g = e1[e1["konfiguracja"] == k]
        ax.plot(g["bajty_na_token_gb"], g["zmierzone_tps"], **styl_znacznika(k, 7))
        gora_ = k in ("Q4", "Q8")
        r = g.iloc[1] if gora_ else g.iloc[-1]
        ax.annotate(f"{k}: {pl(g['odsetek_limitu'].min(), 0)}–{pl(g['odsetek_limitu'].max(), 0)}% limitu",
                    (r["bajty_na_token_gb"], r["zmierzone_tps"]), xytext=(0, 12) if gora_ else (10, -14),
                    textcoords="offset points", fontsize=8, ha="center" if gora_ else "left")
    e5 = rf[rf["zrodlo"].str.startswith("E5 0–30 s") & (rf["konfiguracja"] == "Q4")]
    for _, r in e5.iterrows():
        ax.plot(r["bajty_na_token_gb"], r["zmierzone_tps"], marker="*", markersize=15, color=kolor("Q4"),
                markeredgecolor="white", markeredgewidth=0.8, linestyle="none")
        ax.annotate(f"Q4, boost w E5 ({r['zrodlo'].split('(')[-1].rstrip(')')}): {pl(r['odsetek_limitu'], 0)}% limitu",
                    (r["bajty_na_token_gb"], r["zmierzone_tps"]), xytext=(10, 0), textcoords="offset points",
                    fontsize=8, va="center", color=TEKST)
    ax.set_xlim(2.3, 5.9)
    ax.set_ylim(0, 115)
    ax.set_xlabel("bajty czytane z VRAM na token [GB] (wagi + cache KV + stan rekurencyjny)")
    ax.set_ylabel("generowanie [tok/s]")
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: pl(v, 1)))
    os_pl(ax, 0)
    uchwyty = legenda_konf(KONF_E1, slupki=False)
    uchwyty.append(Line2D([], [], marker="*", markersize=12, color=kolor("Q4"), markeredgecolor="white",
                          linestyle="none", label="Qwen Q4_K_M, boost E5 (~60 W)"))
    ax.legend(handles=uchwyty, loc="upper right")
    zapisz_wykres(fig, "08_roofline.png")


def w09_e4(e4s, e4i):
    gpu = e4s.groupby("konfiguracja")["udzial_gpu_proc"].mean()
    fig, osie = figura(10, 4.2, "E4: koszt domyślnego przydziału warstw w Ollamie",
                       f"Bez num_gpu Ollama zostawia ~1,4 GB VRAM wolne i przenosi część warstw na CPU "
                       f"(Qwen Q8: {pl(gpu['Q8D'], 1)}% modelu na GPU, Bielik Q8: {pl(gpu['B8D'], 1)}%). "
                       "Strata rośnie z długością kontekstu.",
                       "Źródło: results/e4_20261129_122426_pomiary.csv (5 rund, ~66°C). Wąsy: 95% CI. "
                       "Liczby nad słupkami: iloraz sparowany num_gpu 99 / domyślny.", ncols=2, sharey=True)
    for ax, (x, d) in zip(osie, (("Q8", "Q8D"), ("B8", "B8D"))):
        il = e4i[(e4i["para"] == f"{x} / {d}") & (e4i["miara"] == "generowanie_tps")].iloc[0]
        for i, (k, styl) in enumerate(((x, styl_slupka(x)), (d, dict(color="#d6d6d6", linewidth=0)))):
            g = e4s[e4s["konfiguracja"] == k].set_index("rozmiar").loc[ROZMIARY]
            xx = np.arange(3) + (i - 0.5) * 0.36
            ax.bar(xx, g["generowanie_tps"], width=0.34, **styl, zorder=2)
            ax.errorbar(xx, g["generowanie_tps"], yerr=g["generowanie_ci"], fmt="none", ecolor=TEKST2, capsize=2, elinewidth=1)
            if k == d:
                for j, r in enumerate(ROZMIARY):
                    ax.annotate(f"×{pl(il[r], 2)}", (xx[j], g["generowanie_tps"].iloc[j] + g["generowanie_ci"].iloc[j]),
                                xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8, color=TEKST)
        ax.set_xticks(range(3), ROZMIARY)
        ax.xaxis.grid(False)
        ax.set_title(f"{OPIS[x]}: łącznie ×{pl(il['lacznie'], 2)}")
        ax.legend(handles=[Patch(label="num_gpu 99 (100% na GPU)", **{k2: v for k2, v in styl_slupka(x).items() if k2 != "linewidth"}),
                           Patch(color="#d6d6d6", label=f"domyślny ({pl(gpu[d], 0)}% na GPU)")], loc="upper right")
    osie[0].set_ylabel("generowanie [tok/s]")
    osie[0].set_ylim(0, 36)
    zapisz_wykres(fig, "09_e4_przydzial_warstw.png")


def w10_e5(e5):
    fig, (a, b) = figura(9, 5.6, "E5: boost vs stan ustalony (300 s ciągłego generowania od zimnego GPU)",
                         "Qwen Q4 przez ~35 s generuje ~63 tok/s przy ~60 W, potem GPU schodzi do limitu ~40 W i szybkość "
                         "spada o połowę. Bielik nie dostał boostu w tym przebiegu (jeden przebieg, wynik opisowy).",
                         "Źródło: results/e5_20261123_192938_pierwszy_szereg.csv (próbki co 1 s; linia: średnia krocząca 5 s).",
                         nrows=2, sharex=True)
    for k in ("Q4", "B4"):
        g = e5[e5["konfiguracja"] == k].sort_values("t_s")
        a.plot(g["t_s"], g["tok_s"].rolling(5, center=True, min_periods=1).mean(), color=kolor(k), lw=2, label=OPIS[k])
        b.plot(g["t_s"], g["moc_w"].rolling(5, center=True, min_periods=1).mean(), color=kolor(k), lw=2, label=OPIS[k])
    for ax in (a, b):
        ax.axvspan(0, 30, color="#f3f3f3", zorder=0, lw=0)
    a.annotate("boost", (15, 4), ha="center", fontsize=8, color=TEKST2)
    a.set_ylabel("generowanie [tok/s]")
    b.set_ylabel("moc GPU [W]")
    b.set_xlabel("czas od startu [s]")
    a.legend(loc="upper right")
    a.set_ylim(0, 75)
    b.set_ylim(0, 70)
    os_pl(a, 0)
    os_pl(b, 0)
    zapisz_wykres(fig, "10_e5_boost.png")


def w11_mapa(jak, ind):
    m = jak.pivot(index="konfiguracja", columns="kategoria", values="wynik_proc").loc[KONF, KATEGORIE]
    m["Indeks"] = ind.set_index("konfiguracja").loc[KONF, "indeks_proc"]
    fig, ax = figura(8.4, 4.2, "Jakość: konfiguracja × kategoria",
                     "Wynik w % (K5: średnia sędziego / 3). Kolumny różnią się trudnością i liczbą zadań: porównuj w kolumnie. "
                     "Istotność różnic: tabela t07.",
                     "Źródło: E2, K1 n = 48, K2–K4 n = 20, K5 n = 15. Indeks: średnia K1–K5 z równymi wagami (W28).")
    cmap = LinearSegmentedColormap.from_list("niebieski", NIEBIESKI)
    dane = m.to_numpy()
    for j in range(dane.shape[1]):
        xx = j + (0.25 if j == dane.shape[1] - 1 else 0)
        for i in range(dane.shape[0]):
            v = dane[i, j]
            ax.add_patch(plt.Rectangle((xx, i), 0.96, 0.92, color=cmap(v / 100), lw=0))
            ax.text(xx + 0.48, i + 0.46, pl(v, 0), ha="center", va="center", fontsize=9.5,
                    color="white" if v >= 62 else TEKST, fontweight="bold" if j == dane.shape[1] - 1 else "normal")
    ax.set_xlim(0, dane.shape[1] + 0.25)
    ax.set_ylim(dane.shape[0], 0)
    ax.set_xticks([j + 0.48 + (0.25 if j == dane.shape[1] - 1 else 0) for j in range(dane.shape[1])],
                  ["K1\nwiedza", "K2\nrozumowanie", "K3\npraca na danych", "K4\npolecenia", "K5\nCCTV i sieci",
                   "Indeks\nK1–K5"], fontsize=8.5)
    ax.set_yticks([i + 0.46 for i in range(len(KONF))], [f"{k} · {OPIS[k]}" for k in KONF])
    ax.tick_params(length=0)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.xaxis.tick_top()
    zapisz_wykres(fig, "11_jakosc_mapa.png")


def w12_k5(oceny):
    s = oceny[oceny["oceniajacy"] == SEDZIA]
    c = oceny[oceny["oceniajacy"] == CZLOWIEK]
    fig, ax = figura(8.4, 4.0, "K5: rozkład ocen 0–3 (sędzia LLM, 15 pytań na konfigurację)",
                     "Żadna konfiguracja nie jest ekspertem: najwyższa średnia to 1,80/3, błędy merytoryczne w 68 z 75 odpowiedzi. "
                     "Człowiek oceniał łagodniej (o ~0,5 poziomu), ale w tej samej kolejności na górze.",
                     "Źródło: results/e2_20261128_223952_k5_oceny.csv. Ocena człowieka: podzbiór 46 odpowiedzi (8–10 na konfigurację), walidacja W26.")
    y = np.arange(len(KONF))[::-1]
    for yy, k in zip(y, KONF):
        g = s[s["konfiguracja"] == k]["ocena"]
        lewo = 0
        for ocena in range(4):
            n = int((g == ocena).sum())
            if n:
                ax.barh(yy, n, left=lewo, height=0.62, color=PORZADKOWA[ocena], lw=0, zorder=2)
                ax.text(lewo + n / 2, yy, str(n), ha="center", va="center", fontsize=8,
                        color="white" if ocena >= 1 else TEKST)
            lewo += n + 0.12
        h = c[c["konfiguracja"] == k]["ocena"]
        ax.text(15.9, yy, f"śr. {pl(g.mean(), 2)}   (człowiek: {pl(h.mean(), 2)}, n = {len(h)})", va="center", fontsize=8.3)
    ax.set_yticks(y, [f"{k} · {OPIS[k]}" for k in KONF])
    ax.set_xlim(0, 24.5)
    ax.set_xticks(range(0, 16, 5))
    ax.set_xlabel("liczba odpowiedzi")
    ax.yaxis.grid(False)
    ax.legend(handles=[Patch(color=PORZADKOWA[i], label=f"ocena {i}") for i in range(4)], ncols=4,
              loc="upper left", bbox_to_anchor=(0, 1.13))
    zapisz_wykres(fig, "12_k5_rozklad_ocen.png")


def w13_k6(k6r):
    fig, ax = figura(8.4, 4.6, "K6: rozmowa (MT-Bench PL), porównania parami przez sędziego LLM",
                     "Odsetek wygranych X wśród rozstrzygniętych porównań, 16 rozmów na parę. Wszystkie przedziały obejmują 50%: "
                     "w rozmowie konfiguracje są nierozróżnialne.",
                     "Źródło: results/e2_20261124_190051_k6_werdykty.csv (sędzia gemini-4-hydrogen, obie kolejności A/B). "
                     "Wąsy: 95% CI Wilsona; p: dokładny test znaków.")
    y = np.arange(len(k6r))[::-1]
    ax.axvline(50, color=TEKST2, lw=0.8)
    for yy, (_, r) in zip(y, k6r.iterrows()):
        glowny = r["zakres"] == "rozmowa"
        ax.errorbar(r["rozstrzygniete_x_proc"], yy, xerr=[[r["rozstrzygniete_x_proc"] - r["ci_dol"]],
                                                          [r["ci_gora"] - r["rozstrzygniete_x_proc"]]],
                    fmt="o", markersize=7 if glowny else 5, color=TEKST if glowny else NEUTRALNY,
                    markerfacecolor=TEKST if glowny else "white", ecolor=TEKST if glowny else NEUTRALNY,
                    elinewidth=1.3 if glowny else 1, markeredgewidth=1.4)
        ax.text(101, yy, f"{r['wygrane_x']} / {r['remisy']} / {r['wygrane_y']}    p = {pl_p(r['p'])}", va="center",
                fontsize=8, color=TEKST if glowny else TEKST2)
    ax.set_yticks(y, [f"{r['para']} · {r['zakres']}" for _, r in k6r.iterrows()])
    for lab, (_, r) in zip(ax.get_yticklabels(), k6r.iterrows()):
        if r["zakres"] == "rozmowa":
            lab.set_fontweight("bold")
    ax.set_xlim(0, 135)
    ax.set_xticks(range(0, 101, 25))
    ax.set_xlabel("wygrane X wśród rozstrzygniętych [%]   (X / remis / Y po prawej)")
    ax.yaxis.grid(False)
    zapisz_wykres(fig, "13_k6_rozmowa.png")


def w14_lt(lt):
    fig, (a, b) = figura(10, 4.2, "Poprawność polszczyzny (LanguageTool)",
                         "Bielik pisze z ~2,4 raza mniejszą liczbą błędów na 100 słów, prawie wyłącznie dzięki pisowni. "
                         "Kwantyzacja i tryb myślenia bez wpływu.",
                         "Źródło: results/e2_lt_20261129_103826 (wariant główny po W27b): odpowiedzi K4, K5, K6, 212 tekstów. "
                         "Wąsy: 95% CI (bootstrap).", ncols=2, gridspec_kw={"width_ratios": [1, 1.3]})
    r = lt[lt["zakres"] == "razem"].set_index("konfiguracja").loc[KONF]
    x = np.arange(len(KONF))
    for i, k in enumerate(KONF):
        a.bar(i, r.loc[k, "na_100_slow"], width=0.62, **styl_slupka(k), zorder=2)
        a.errorbar(i, r.loc[k, "na_100_slow"], yerr=[[r.loc[k, "na_100_slow"] - r.loc[k, "ci_dol"]],
                                                     [r.loc[k, "ci_gora"] - r.loc[k, "na_100_slow"]]],
                   fmt="none", ecolor=TEKST2, capsize=2, elinewidth=1)
        a.annotate(pl(r.loc[k, "na_100_slow"], 2), (i, r.loc[k, "ci_gora"]), xytext=(0, 3), textcoords="offset points",
                   ha="center", fontsize=8)
    a.set_xticks(x, KONF)
    a.xaxis.grid(False)
    a.set_title("K4 + K5 + K6 łącznie")
    a.set_ylabel("błędy na 100 słów")
    a.set_ylim(0, 1.15)
    os_pl(a, 1)
    kat = ["K4", "K5", "K6"]
    for i, k in enumerate(KONF):
        g = lt[lt["konfiguracja"] == k].set_index("zakres").loc[kat]
        xx = np.arange(3) + (i - 2) * 0.16
        b.bar(xx, g["na_100_slow"], width=0.15, **styl_slupka(k), zorder=2)
    b.set_xticks(range(3), ["K4 polecenia", "K5 CCTV i sieci", "K6 rozmowa"])
    b.xaxis.grid(False)
    b.set_title("W kategoriach")
    os_pl(b, 1)
    b.legend(handles=legenda_konf(KONF), loc="upper left", fontsize=8)
    zapisz_wykres(fig, "14_languagetool.png")


def w15_czas(jak, mysl):
    fig, ax = figura(8.4, 4.4, "Czas odpowiedzi w kategoriach",
                     "Q4T płaci za myślenie od ×"
                     f"{pl(mysl.set_index('kategoria').loc['K5', 'krotnosc_czasu'], 0)} (K5) do ×"
                     f"{pl(mysl.set_index('kategoria').loc['K1', 'krotnosc_czasu'], 0)} (K1, gdzie Q4 odpowiada jedną literą). "
                     "Bielik jest wolniejszy od Qwena tej samej kwantyzacji w K1–K4, bo pisze dłużej "
                     "(np. rozwiązuje pytania K1 na głos); w K5 odwrotnie.",
                     "Źródło: E2 (czas klienta od wysłania zapytania do ostatniego tokenu). Q4T: limit 3072 tokenów; "
                     "ucięcia: tabela t10.")
    y = np.arange(len(KATEGORIE))[::-1]
    for i, k in enumerate(KONF):
        g = jak[jak["konfiguracja"] == k].set_index("kategoria").loc[KATEGORIE]
        ax.plot(g["czas_sr_s"], y + (i - 2) * 0.12, **styl_znacznika(k, 7))
    ax.set_yticks(y, [NAZWY_KAT[k] for k in KATEGORIE])
    log_os_x(ax)
    ax.set_xlim(0.08, 250)
    ax.set_xlabel("średni czas na zadanie [s], skala logarytmiczna")
    ax.yaxis.grid(False)
    ax.legend(handles=legenda_konf(KONF, slupki=False), loc="lower left", bbox_to_anchor=(0, 1.0), ncols=5,
              fontsize=8, handletextpad=0.3, columnspacing=1.0)
    zapisz_wykres(fig, "15_czas_kategorie.png")


# ---------------------------------------------------------------------------
# Kontrola zgodności z dokumentacją (docs/wyniki-e1.md, docs/wyniki-e2.md)
# ---------------------------------------------------------------------------
def kontrola(nazwa, wartosc, oczekiwana, tolerancja):
    ok = wartosc is not None and abs(wartosc - oczekiwana) <= tolerancja
    KONTROLE.append((nazwa, wartosc, oczekiwana, ok))


def kontrole(w):
    e1 = w["e1"].set_index(["konfiguracja", "rozmiar"])
    kontrola("E1 Q4 S generowanie [tok/s]", e1.loc[("Q4", "S"), "generowanie_tps"], 29.88, 0.006)
    kontrola("E1 B8 L generowanie [tok/s]", e1.loc[("B8", "L"), "generowanie_tps"], 21.66, 0.006)
    il = w["e1_ilorazy"].set_index("porownanie")["lacznie"]
    kontrola("E1 Q4/B4 łącznie", il["Q4/B4"], 1.043, 0.0006)
    kontrola("E1 Q4/Q8 łącznie", il["Q4/Q8"], 1.282, 0.0006)
    kontrola("E1 efekt modelu", il["efekt modelu (Qwen/Bielik)"], 1.047, 0.0006)
    kontrola("E1 efekt kwantyzacji", il["efekt kwantyzacji (Q4/Q8)"], 1.286, 0.0006)
    kontrola("E1 interakcja", il["interakcja"], 0.993, 0.0006)
    e4 = w["e4"].set_index(["para", "miara"])["lacznie"]
    kontrola("E4 Q8/Q8D generowanie", e4[("Q8 / Q8D", "generowanie_tps")], 1.67, 0.006)
    kontrola("E4 B8/B8D generowanie", e4[("B8 / B8D", "generowanie_tps")], 1.30, 0.006)
    j = w["jakosc"].set_index(["kategoria", "konfiguracja"])["wynik_proc"]
    for (kat, k), v in {("K1", "Q4"): 56.2, ("K1", "B4"): 70.8, ("K2", "Q4T"): 100.0, ("K3", "Q4T"): 90.0,
                        ("K4", "Q4"): 95.0, ("K4", "B8"): 40.0}.items():
        kontrola(f"E2 {kat} {k} [%]", j[(kat, k)], v, 0.06)
    k5 = w["jakosc"].set_index(["kategoria", "konfiguracja"])["k5_srednia_0_3"]
    kontrola("K5 Q4T średnia", k5[("K5", "Q4T")], 1.80, 0.006)
    kontrola("K5 B8 średnia", k5[("K5", "B8")], 1.07, 0.006)
    t = w["testy"].set_index(["kategoria", "para"])["p"]
    kontrola("McNemar K1 Q4 vs B4", t[("K1", "Q4 vs B4")], 0.17, 0.006)
    kontrola("McNemar K4 Q4 vs B4", t[("K4", "Q4 vs B4")], 0.002, 0.0006)
    kontrola("McNemar K3 Q4 vs Q4T", t[("K3", "Q4 vs Q4T")], 0.008, 0.0006)
    kontrola("Wilcoxon K5 Q4 vs Q4T", t[("K5", "Q4 vs Q4T")], 0.021, 0.0006)
    kontrola("Test znaków K6 Q4 vs B4 (rozmowa)", t[("K6", "Q4 vs B4")], 1.0, 0.0001)
    kontrola("Wilcoxon LT Q4 vs Q4T", t[("LanguageTool", "Q4 vs Q4T")], 0.2894, 0.0006)
    kontrola("Wilcoxon LT Q4 vs B4 (< 0,0001)", t[("LanguageTool", "Q4 vs B4")], 0.0, 0.0001)
    lt = w["lt"].set_index(["zakres", "konfiguracja"])["na_100_slow"]
    kontrola("LT Q4 błędy/100 słów", lt[("razem", "Q4")], 0.86, 0.006)
    kontrola("LT B8 błędy/100 słów", lt[("razem", "B8")], 0.28, 0.006)
    k6 = w["k6"].set_index(["para", "zakres"])
    kontrola("K6 Q8 vs B8 rozmowa: wygrane Q8", k6.loc[("Q8 vs B8", "rozmowa"), "wygrane_x"], 5, 0)
    kontrola("K6 Q4 vs Q4T tura 2: wygrane Q4", k6.loc[("Q4 vs Q4T", "tura 2"), "wygrane_x"], 9, 0)


# ---------------------------------------------------------------------------
def main():
    WYKRESY.mkdir(exist_ok=True)
    TABELE.mkdir(exist_ok=True)
    d = wczytaj()
    w = {"e1": e1_tabela(d["e1"])}
    w["e1_ilorazy"] = e1_ilorazy(d["e1"])
    w["dryf"] = e1_dryf(d["e1"])
    w["roofline"] = roofline(w["e1"], d["e5"])
    w["e4"] = e4_tabela(d["e4"])
    w["e4_srednie"] = e4_srednie(d["e4"])
    w["jakosc"] = jakosc_tabela(d["zadania"])
    w["indeks"] = indeks_bootstrap(d["zadania"])
    w["k6"] = k6_rozmowy(d["k6"])
    w["lt"] = lt_konfiguracje(d["lt_wyniki"])
    w["testy"] = testy_par(d["zadania"], w["k6"], lt_na_zadanie(d["lt"]))
    w["myslenie"] = myslenie_tabela(d["zadania"], d["e2_wszystkie"])

    tabele(w)
    w01_kompromis(w["indeks"])
    w02_kategorie(w["jakosc"])
    w03_e1_generowanie(w["e1"])
    w04_e1_prefill_ttft(w["e1"])
    w05_e1_vram_energia(w["e1"], d["e1"])
    w06_e1_ilorazy(w["e1_ilorazy"])
    w07_e1_dryf(w["dryf"])
    w08_roofline(w["roofline"])
    w09_e4(w["e4_srednie"], w["e4"])
    w10_e5(d["e5"])
    w11_mapa(w["jakosc"], w["indeks"])
    w12_k5(d["k5_oceny"])
    w13_k6(w["k6"])
    w14_lt(w["lt"])
    w15_czas(w["jakosc"], w["myslenie"])
    kontrole(w)

    print(f"Wykresy ({len(ZAPISANE_WYKRESY)}): {WYKRESY.relative_to(REPO)}")
    for n in ZAPISANE_WYKRESY:
        print(f"  {n}")
    print(f"Tabele ({len(ZAPISANE_TABELE)}, .csv i .md): {TABELE.relative_to(REPO)}")
    for n in ZAPISANE_TABELE:
        print(f"  {n}")
    print("\nKompromis jakość–czas:")
    for _, r in w["indeks"].iterrows():
        print(f"  {r['konfiguracja']:4} indeks {r['indeks_proc']:5.1f}% ({r['indeks_ci_dol']:.1f}–{r['indeks_ci_gora']:.1f}), "
              f"czas {r['czas_na_zadanie_s']:6.2f} s, front Pareto: {'tak' if r['front_pareto'] else 'nie'}")
    print("\nIstotne po korekcie Holma:")
    for _, r in w["testy"][w["testy"]["istotne_holm"]].iterrows():
        print(f"  {r['kategoria']:12} {r['para']:10} p = {r['p']:.4f}, p(Holm) = {r['p_holm']:.4f}")
    print("\nKontrola zgodności z dokumentacją:")
    for nazwa, v, ocz, ok in KONTROLE:
        print(f"  [{'OK ' if ok else 'NIEZGODNE'}] {nazwa}: {v:.4g} (dokumentacja: {ocz})")
    bledne = sum(not ok for *_, ok in KONTROLE)
    print(f"\n{len(KONTROLE) - bledne}/{len(KONTROLE)} zgodnych" + ("" if not bledne else " - SPRAWDŹ NIEZGODNE"))
    return 1 if bledne else 0


if __name__ == "__main__":
    sys.exit(main())
