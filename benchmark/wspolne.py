"""
Wspólne elementy skryptów benchmarku OESK (E1, E5, ...):
konfiguracje modeli, komunikacja z Ollamą, monitor GPU, kontrola zasilania.
"""

import json
import platform
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime

import requests

# 127.0.0.1 zamiast "localhost": na Windows "localhost" najpierw próbuje IPv6 (::1),
# na którym Ollama nie nasłuchuje - każde zapytanie traciło ~2 s (wniosek W12).
OLLAMA = "http://127.0.0.1:11434"

# think=None: model bez trybu myślenia (parametr "think" nie jest wysyłany).
KONFIGURACJE = {
    "Q4": {"model": "qwen3.5:4b", "rodzina": "Qwen", "kwantyzacja": "Q4_K_M", "think": False},
    "Q4T": {"model": "qwen3.5:4b", "rodzina": "Qwen", "kwantyzacja": "Q4_K_M", "think": True},
    "Q8": {"model": "qwen3.5:4b-q8_0", "rodzina": "Qwen", "kwantyzacja": "Q8_0", "think": False},
    "B4": {"model": "bielik-4.5b-v3:q4_K_M", "rodzina": "Bielik", "kwantyzacja": "Q4_K_M", "think": None},
    "B8": {"model": "SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0", "rodzina": "Bielik", "kwantyzacja": "Q8_0", "think": None},
}

# Parametry wspólne dla wszystkich konfiguracji (plan-projektu.md, sekcja 2).
# Wszystkie parametry próbkowania podane JAWNIE: inaczej Ollama bierze je z Modelfile,
# a te różnią się między modelami (Qwen: presence_penalty 1.5, Bielik: brak kary) - wniosek W19.
OPCJE_BAZOWE = {
    "temperature": 0, "seed": 42, "num_ctx": 4096, "num_gpu": 99,
    "top_k": 40, "top_p": 0.95, "min_p": 0.0,
    "repeat_penalty": 1.1, "repeat_last_n": 64,
    "presence_penalty": 0.0, "frequency_penalty": 0.0,
}


class BladGenerowania(RuntimeError):
    """Błąd zapytania (np. 'token repeat limit reached', zerwane połączenie).
    Przechowuje tekst wygenerowany do momentu błędu i czasy (t_start, t_pierwszy, t_koniec)."""

    def __init__(self, komunikat, tekst="", czasy=(0.0, 0.0, 0.0)):
        super().__init__(komunikat)
        self.tekst = tekst
        self.czasy = czasy


def sprawdz_venv():
    """Ostrzega, jeśli skrypt nie działa w wirtualnym środowisku projektu (.venv)."""
    if sys.prefix == sys.base_prefix:
        print("UWAGA: skrypt nie działa w .venv - aktywuj środowisko: .venv\\Scripts\\activate")


# ---------------------------------------------------------------------------
# Monitor GPU: nvidia-smi w osobnym procesie, próbki zbierane w wątku.
# ---------------------------------------------------------------------------
class MonitorGPU:
    POLA = ["power.draw", "memory.used", "utilization.gpu", "temperature.gpu", "clocks.sm", "clocks.mem",
            "power.limit"]
    KLUCZE = ["moc_w", "vram_mib", "util_proc", "temp_c", "zegar_mhz", "zegar_pamieci_mhz", "limit_mocy_w"]

    def __init__(self, interwal_ms: int = 200):
        self.probki = []  # lista (czas_perf_counter, dict)
        self.blokada = threading.Lock()
        self.proc = subprocess.Popen(
            ["nvidia-smi", f"--query-gpu={','.join(self.POLA)}",
             "--format=csv,noheader,nounits", "-lms", str(interwal_ms)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        self.watek = threading.Thread(target=self._czytaj, daemon=True)
        self.watek.start()

    def _czytaj(self):
        for linia in self.proc.stdout:
            wartosci = [w.strip() for w in linia.split(",")]
            if len(wartosci) != len(self.KLUCZE):
                continue
            probka = {}
            for k, w in zip(self.KLUCZE, wartosci):
                try:
                    probka[k] = float(w)
                except ValueError:
                    probka[k] = None  # np. "[N/A]"
            with self.blokada:
                self.probki.append((time.perf_counter(), probka))

    def ostatnia(self):
        with self.blokada:
            return self.probki[-1][1] if self.probki else {}

    def okno(self, t0: float, t1: float) -> list:
        with self.blokada:
            w = [p for t, p in self.probki if t0 <= t <= t1]
            if not w and self.probki:  # okno krótsze niż interwał: najbliższa próbka
                srodek = (t0 + t1) / 2
                w = [min(self.probki, key=lambda tp: abs(tp[0] - srodek))[1]]
        return w

    def zmiana_temp(self, okno_s: float = 120, usrednianie_s: float = 20):
        """Trend temperatury: średnia z ostatnich `usrednianie_s` sekund minus średnia z takiego
        samego odcinka sprzed `okno_s` sekund. Uśrednianie usuwa skoki czujnika o 1°C
        (nvidia-smi podaje pełne stopnie), a długie okno wykrywa powolny dryf (~0,5°C/min, W20).
        None, jeśli monitor nie zbiera jeszcze danych przez pełne okno."""
        with self.blokada:
            if not self.probki or self.probki[-1][0] - self.probki[0][0] < okno_s + usrednianie_s:
                return None
            teraz = self.probki[-1][0]
            nowe = [p["temp_c"] for t, p in self.probki
                    if t >= teraz - usrednianie_s and p.get("temp_c") is not None]
            stare = [p["temp_c"] for t, p in self.probki
                     if teraz - okno_s - usrednianie_s <= t < teraz - okno_s and p.get("temp_c") is not None]
        if not nowe or not stare:
            return None
        return round(statistics.fmean(nowe) - statistics.fmean(stare), 2)

    def okno_z_czasem(self, t0: float, t1: float) -> list:
        with self.blokada:
            return [(t, p) for t, p in self.probki if t0 <= t <= t1]

    @staticmethod
    def srednia(probki, klucz):
        v = [p[klucz] for p in probki if p.get(klucz) is not None]
        return round(statistics.fmean(v), 2) if v else None

    @staticmethod
    def maks(probki, klucz):
        v = [p[klucz] for p in probki if p.get(klucz) is not None]
        return max(v) if v else None

    @staticmethod
    def mini(probki, klucz):
        v = [p[klucz] for p in probki if p.get(klucz) is not None]
        return min(v) if v else None

    def stop(self):
        self.proc.terminate()


# ---------------------------------------------------------------------------
# Stan zasilania GPU. W laptopie limit mocy GPU ustawia platforma (tryb zasilania,
# tryb termiczny Dell, praca na baterii). Wnioski W16-W17: boost ~60 W przez ~30 s,
# potem limit ustalony ~40 W przy ~68°C.
# ---------------------------------------------------------------------------
def stan_zasilania_gpu():
    pola = ["power.limit", "power.default_limit", "power.max_limit", "temperature.gpu", "pstate"]
    try:
        wynik = subprocess.run(["nvidia-smi", f"--query-gpu={','.join(pola)}",
                                "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=15).stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    wartosci = [w.strip() for w in wynik.splitlines()[0].split(",")] if wynik else []
    if len(wartosci) != len(pola):
        return None
    stan = {}
    for k, w in zip(["limit_w", "limit_domyslny_w", "limit_max_w", "temp_c", "pstate"], wartosci):
        try:
            stan[k] = float(w)
        except ValueError:
            stan[k] = w
    return stan


def limit_obnizony(limit, domyslny):
    return isinstance(limit, float) and isinstance(domyslny, float) and limit < 0.95 * domyslny


def kontrola_zasilania(ignoruj: bool):
    """Wypisuje stan zasilania; przerywa program przy obniżonym limicie (chyba że ignoruj)."""
    zasilanie = stan_zasilania_gpu()
    if not zasilanie:
        print("Nie udało się odczytać stanu zasilania GPU.")
        return zasilanie
    print(f"Limit mocy GPU: {zasilanie['limit_w']} W (domyślny {zasilanie['limit_domyslny_w']} W, "
          f"maks. {zasilanie['limit_max_w']} W), temp. {zasilanie['temp_c']}°C")
    if not isinstance(zasilanie["limit_w"], float):
        print("  Sterownik nie podaje bieżącego limitu (N/A) - weryfikacja na podstawie zmierzonej mocy.")
    elif limit_obnizony(zasilanie["limit_w"], zasilanie["limit_domyslny_w"]):
        print("\nUWAGA: limit mocy GPU jest OBNIŻONY względem domyślnego!\n"
              "Sprawdź: zasilacz podłączony, tryb zasilania Windows 'Najlepsza wydajność'.")
        if not ignoruj:
            sys.exit("Przerwano. Aby mimo to uruchomić pomiar, dodaj --ignoruj-limit-mocy.")
    return zasilanie


# ---------------------------------------------------------------------------
# Komunikacja z Ollamą
# ---------------------------------------------------------------------------
def api_get(sciezka):
    r = requests.get(f"{OLLAMA}{sciezka}", timeout=30)
    r.raise_for_status()
    return r.json()


def zaladowane_modele():
    return api_get("/api/ps").get("models", [])


def wyladuj_wszystkie():
    for m in zaladowane_modele():
        requests.post(f"{OLLAMA}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=60)
    for _ in range(60):
        if not zaladowane_modele():
            return
        time.sleep(0.5)
    print("  UWAGA: nie udało się wyładować wszystkich modeli z pamięci.")


def udzial_gpu(model: str):
    for m in zaladowane_modele():
        if m.get("name") == model or m.get("model") == model:
            if m.get("size"):
                return round(100 * m.get("size_vram", 0) / m["size"], 1)
    return None


def zapytanie_strumien(konf: dict, prompt: str, opcje: dict, na_token=None):
    """
    Wysyła zapytanie w trybie strumieniowym.
    na_token(czas_perf_counter) - opcjonalna funkcja wywoływana dla każdego fragmentu odpowiedzi.
    Zwraca (statystyki_serwera, tekst, (t_start, t_pierwszy_token, t_koniec)).
    Przy trybie myślenia (think=True) statystyki_serwera zawierają dodatkowo:
      "_myslenie" - tekst myślenia, "_fragmenty_myslenia" - liczba fragmentów strumienia
      (Ollama wysyła ~1 token na fragment, więc to przybliżona liczba tokenów myślenia;
      eval_count obejmuje myślenie i odpowiedź razem).
    """
    payload = {"model": konf["model"], "prompt": prompt, "stream": True,
               "options": opcje, "keep_alive": "15m"}
    if konf["think"] is not None:
        payload["think"] = konf["think"]

    t_start = time.perf_counter()
    t_pierwszy = None
    tekst = []
    myslenie = []
    koniec = {}

    def blad(komunikat):
        t = time.perf_counter()
        return BladGenerowania(komunikat, "".join(tekst), (t_start, t_pierwszy or t, t))

    try:
        with requests.post(f"{OLLAMA}/api/generate", json=payload, stream=True, timeout=900) as r:
            if r.status_code >= 400:
                raise blad(f"HTTP {r.status_code}: {r.text[:300]}")
            for linia in r.iter_lines():
                if not linia:
                    continue
                fragment = json.loads(linia)
                if "error" in fragment:
                    raise blad(fragment["error"])
                if fragment.get("response") or fragment.get("thinking"):
                    teraz = time.perf_counter()
                    if t_pierwszy is None:
                        t_pierwszy = teraz
                    if na_token:
                        na_token(teraz)
                    tekst.append(fragment.get("response", ""))
                    if fragment.get("thinking"):
                        myslenie.append(fragment["thinking"])
                if fragment.get("done"):
                    koniec = fragment
    except requests.RequestException as e:
        raise blad(f"{type(e).__name__}: {e}") from e
    t_koniec = time.perf_counter()
    if t_pierwszy is None:
        t_pierwszy = t_koniec
    if myslenie:
        koniec["_myslenie"] = "".join(myslenie)
        koniec["_fragmenty_myslenia"] = len(myslenie)
    return koniec, "".join(tekst), (t_start, t_pierwszy, t_koniec)


def zapytanie_czat_strumien(konf: dict, wiadomosci: list, opcje: dict):
    """
    Jak zapytanie_strumien, ale przez /api/chat z historią rozmowy (E2/K6: rozmowy dwuturowe).
    wiadomosci: [{"role": "user" | "assistant", "content": ...}, ...]; szablon czatu modelu
    nakłada Ollama, tak samo jak w /api/generate.
    Zwraca (statystyki_serwera, tekst, (t_start, t_pierwszy_token, t_koniec)). Statystyki zawierają
    dodatkowo "_fragmenty_odpowiedzi" (≈ tokeny samej odpowiedzi, bez myślenia; eval_count obejmuje
    oba), a przy myśleniu "_myslenie" i "_fragmenty_myslenia".
    """
    payload = {"model": konf["model"], "messages": wiadomosci, "stream": True,
               "options": opcje, "keep_alive": "15m"}
    if konf["think"] is not None:
        payload["think"] = konf["think"]

    t_start = time.perf_counter()
    t_pierwszy = None
    tekst, myslenie = [], []
    koniec = {}

    def blad(komunikat):
        t = time.perf_counter()
        return BladGenerowania(komunikat, "".join(tekst), (t_start, t_pierwszy or t, t))

    try:
        with requests.post(f"{OLLAMA}/api/chat", json=payload, stream=True, timeout=900) as r:
            if r.status_code >= 400:
                raise blad(f"HTTP {r.status_code}: {r.text[:300]}")
            for linia in r.iter_lines():
                if not linia:
                    continue
                fragment = json.loads(linia)
                if "error" in fragment:
                    raise blad(fragment["error"])
                wiadomosc = fragment.get("message") or {}
                tresc, mysl = wiadomosc.get("content") or "", wiadomosc.get("thinking") or ""
                if tresc or mysl:
                    if t_pierwszy is None:
                        t_pierwszy = time.perf_counter()
                    if tresc:
                        tekst.append(tresc)
                    if mysl:
                        myslenie.append(mysl)
                if fragment.get("done"):
                    koniec = fragment
    except requests.RequestException as e:
        raise blad(f"{type(e).__name__}: {e}") from e
    t_koniec = time.perf_counter()
    koniec["_fragmenty_odpowiedzi"] = len(tekst)
    if myslenie:
        koniec["_myslenie"] = "".join(myslenie)
        koniec["_fragmenty_myslenia"] = len(myslenie)
    return koniec, "".join(tekst), (t_start, t_pierwszy or t_koniec, t_koniec)


def na_tps(liczba, czas_ns):
    return round(liczba / (czas_ns / 1e9), 2) if liczba and czas_ns else None


def metadane_bazowe():
    meta = {
        "data_startu": datetime.now().isoformat(timespec="seconds"),
        "ollama": api_get("/api/version").get("version"),
        "python": sys.version.split()[0],
        "system": platform.platform(),
        "procesor": platform.processor(),
    }
    try:
        meta["gpu"] = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,power.limit",
             "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        meta["gpu"] = None
    return meta
