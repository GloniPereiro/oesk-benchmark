#!/usr/bin/env python3
"""
Rozmiary wag i parametry architektury modeli z nagłówków plików GGUF (do wykresu roofline, W28).

Czyta tylko nagłówek i tabelę tensorów (bez wag), więc działa w sekundę także dla plików 5 GB.
Wynik przepisany na stałe do analysis/analiza.py (WAGI_B, KV_NA_TOKEN), żeby analiza nie wymagała
dostępu do modeli.

Uruchomienie (Windows, aktywne .venv):
    python analysis/rozmiary_gguf.py
    python analysis/rozmiary_gguf.py --modele C:\\Users\\<ja>\\.ollama\\models

Model bez manifestu (np. utworzony przez `ollama create`) można podać wprost ścieżką do pliku:
    python analysis/rozmiary_gguf.py --plik B4=C:\\...\\blobs\\sha256-acf9...
"""
import argparse
import json
import struct
from pathlib import Path

# Nazwy modeli z wspolne.KONFIGURACJE -> ścieżka manifestu w katalogu modeli Ollamy.
MANIFESTY = {
    "Q4": "registry.ollama.ai/library/qwen3.5/4b",
    "Q8": "registry.ollama.ai/library/qwen3.5/4b-q8_0",
    "B4": "registry.ollama.ai/library/bielik-4.5b-v3/q4_K_M",
    "B8": "registry.ollama.ai/SpeakLeash/bielik-4.5b-v3.0-instruct/Q8_0",
}

SKALARY = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}


def czytaj(f, fmt):
    return struct.unpack("<" + fmt, f.read(struct.calcsize("<" + fmt)))


def napis(f):
    (n,) = czytaj(f, "Q")
    return f.read(n).decode("utf-8", "replace")


def wartosc(f, typ):
    if typ in SKALARY:
        return czytaj(f, SKALARY[typ])[0]
    if typ == 8:
        return napis(f)
    if typ == 9:  # tablica
        (typ_el,) = czytaj(f, "I")
        (n,) = czytaj(f, "Q")
        if typ_el == 8:
            el = [napis(f) for _ in range(n)]
            return el if n <= 64 else f"<{n} napisów>"
        dane = f.read(struct.calcsize("<" + SKALARY[typ_el]) * n)
        return list(struct.unpack(f"<{n}{SKALARY[typ_el]}", dane)) if n <= 128 else f"<{n} wartości>"
    raise ValueError(f"nieznany typ GGUF {typ}")


def naglowek_gguf(sciezka: Path):
    """Metadane i lista tensorów (nazwa, rozmiar w bajtach). Rozmiar = różnica przesunięć kolejnych
    tensorów, więc nie wymaga tabeli rozmiarów bloków kwantyzacji (zawiera wyrównanie, kilkadziesiąt B)."""
    with open(sciezka, "rb") as f:
        if f.read(4) != b"GGUF":
            raise ValueError(f"{sciezka} nie jest plikiem GGUF")
        _wersja, liczba_tensorow, liczba_kv = czytaj(f, "IQQ")
        meta = {}
        for _ in range(liczba_kv):
            klucz = napis(f)
            (typ,) = czytaj(f, "I")
            meta[klucz] = wartosc(f, typ)
        tensory = []
        for _ in range(liczba_tensorow):
            nazwa = napis(f)
            (wymiary,) = czytaj(f, "I")
            czytaj(f, f"{wymiary}Q")
            czytaj(f, "I")  # typ kwantyzacji
            (przesuniecie,) = czytaj(f, "Q")
            tensory.append([nazwa, przesuniecie])
        wyrownanie = meta.get("general.alignment", 32)
        poczatek_danych = (f.tell() + wyrownanie - 1) // wyrownanie * wyrownanie
    koniec = sciezka.stat().st_size - poczatek_danych
    tensory.sort(key=lambda t: t[1])
    rozmiary = {}
    for i, (nazwa, przes) in enumerate(tensory):
        nastepny = tensory[i + 1][1] if i + 1 < len(tensory) else koniec
        rozmiary[nazwa] = nastepny - przes
    return meta, rozmiary


def plik_modelu(katalog: Path, manifest: str) -> Path:
    m = json.loads((katalog / "manifests" / manifest).read_text(encoding="utf-8"))
    warstwa = next(w for w in m["layers"] if w["mediaType"] == "application/vnd.ollama.image.model")
    return katalog / "blobs" / warstwa["digest"].replace(":", "-")


def podsumuj(kid: str, sciezka: Path):
    meta, rozmiary = naglowek_gguf(sciezka)
    arch = meta["general.architecture"]
    a = lambda k, d=None: meta.get(f"{arch}.{k}", d)
    suma = sum(rozmiary.values())
    osadzenia = rozmiary.get("token_embd.weight", 0)
    # Osobna warstwa wyjściowa: z token_embd czytany jest jeden wiersz na token, więc go pomijamy.
    # Wagi związane (brak output.weight): token_embd służy też jako warstwa wyjściowa i jest czytany cały.
    czytane = suma - osadzenia if "output.weight" in rozmiary else suma
    warstwy = a("block_count")
    rekurencyjne = a("attention.recurrent_layers")
    pelna_uwaga = warstwy - sum(bool(x) for x in rekurencyjne) if isinstance(rekurencyjne, list) else warstwy
    kv = pelna_uwaga * a("attention.head_count_kv") * (a("attention.key_length", 0) + a("attention.value_length", 0)) * 2
    return {
        "konfiguracja": kid, "architektura": arch, "plik_b": sciezka.stat().st_size, "tensory_b": suma,
        "token_embd_b": osadzenia, "wyjscie_osobne": "output.weight" in rozmiary,
        "czytane_na_token_b": czytane, "warstwy": warstwy, "warstwy_pelna_uwaga": pelna_uwaga,
        "glowice_kv": a("attention.head_count_kv"), "kv_f16_na_token_b": kv,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--modele", default=str(Path.home() / ".ollama" / "models"))
    p.add_argument("--plik", action="append", default=[], help="KONF=ścieżka do pliku GGUF (zamiast manifestu)")
    args = p.parse_args()
    katalog = Path(args.modele)
    pliki = {k: v for k, v in (x.split("=", 1) for x in args.plik)}
    for kid, manifest in MANIFESTY.items():
        try:
            sciezka = Path(pliki[kid]) if kid in pliki else plik_modelu(katalog, manifest)
            print(json.dumps(podsumuj(kid, sciezka), ensure_ascii=False))
        except (FileNotFoundError, StopIteration) as e:
            print(f"{kid}: brak pliku modelu ({e}); podaj --plik {kid}=<ścieżka>")


if __name__ == "__main__":
    main()
