# Środowisko testowe

Projekt OESK: porównanie lokalnych modeli LLM w Ollamie, **Qwen 3.5 4B** i **Bielik v3 4.5B**.

Data weryfikacji środowiska: 2026-11-22

## 1. Specyfikacja

| Komponent | Wartość |
|---|---|
| System operacyjny | Windows 11 Pro 25H2 |
| Procesor (CPU) | 11th Gen Intel Core i7-11800H @ 2.30 GHz, 8 rdzeni / 16 wątków (zweryfikowane) |
| Pamięć RAM | 32 GB: 2 × 16 GB DDR4 3200 MT/s (dwa moduły, praca dwukanałowa) |
| Karta graficzna (GPU) | NVIDIA GeForce RTX 3060 Laptop GPU |
| Pamięć GPU (VRAM) | 6144 MiB (6 GB) |
| Limit mocy GPU (TGP) | 65 W |
| Tryb sterownika | WDDM |
| Sterownik NVIDIA | 596.36 |
| Wersja CUDA (obsługiwana przez sterownik) | 13.2 |
| Ollama | 0.40.16 |
| VRAM zajęty przez system w spoczynku | ~250 MiB, czyli ~5.8 GB dostępne dla modeli |

## 2. Komendy użyte do weryfikacji (PowerShell)

### 2.1. Ollama

```powershell
# Wersja Ollamy
ollama --version

# Czy Ollama jest w PATH / gdzie jest zainstalowana
Get-Command ollama -ErrorAction SilentlyContinue
Test-Path "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
winget list --name Ollama

# Instalacja / aktualizacja
winget install Ollama.Ollama
winget upgrade Ollama.Ollama

# Czy serwer Ollamy działa (oczekiwana odpowiedź: "Ollama is running")
curl.exe http://localhost:11434

# Lista pobranych modeli i modele aktualnie załadowane do pamięci
ollama list
ollama ps

# Usuwanie zbędnych modeli (przygotowanie czystego środowiska)
ollama stop nazwa_modelu:tag
ollama rm nazwa_modelu:tag
```

### 2.2. Karta graficzna

```powershell
# Model GPU, sterownik, wersja CUDA, zajętość VRAM, limit mocy
nvidia-smi

# Monitoring w trakcie testów (co 1 s): temperatura, taktowanie, pobór mocy, VRAM
nvidia-smi --query-gpu=temperature.gpu,clocks.sm,power.draw,memory.used --format=csv -l 1
```

### 2.3. System i procesor

```powershell
# Wersja Windows (okno graficzne)
winver

# Wersja Windows (tekstowo)
Get-ComputerInfo | Select-Object OsName, OsDisplayVersion, OsBuildNumber

# Model procesora, liczba rdzeni i wątków
Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors

# Pamięć RAM: łączna pojemność i taktowanie modułów
(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
Get-CimInstance Win32_PhysicalMemory | Select-Object Capacity, Speed, Manufacturer
```

## 3. Warunki prowadzenia pomiarów

Sprzęt to laptop, więc wydajność GPU zależy od zasilania i temperatury. Żeby wyniki były powtarzalne, każdy pomiar wykonuje się w tych samych warunkach:

1. **Zasilacz podłączony.** Na baterii GPU jest mocno ograniczane.
2. **Stały profil zasilania** w Windows i w narzędziu producenta laptopa, ten sam dla wszystkich testów.
3. **Rozgrzewka (warm-up).** Pierwsze uruchomienie modelu nie wchodzi do wyników, bo obejmuje wczytanie wag do VRAM.
4. **Monitoring GPU w tle** (komenda z pkt 2.2), żeby wykryć throttling termiczny.
5. **Zamknięte zbędne aplikacje**, zwłaszcza te z akceleracją GPU (przeglądarki, komunikatory), bo zajmują VRAM.
6. **Jeden model naraz w pamięci.** Przed zmianą modelu wykonać `ollama stop` i sprawdzić `ollama ps`.

## 4. Ograniczenia środowiska

- 6 GB VRAM: model razem z cache KV musi zmieścić się w ~5.8 GB. Inaczej część warstw schodzi na CPU (widać to w `ollama ps`, w kolumnie PROCESSOR), co zaniża prędkość generowania.
- Z tego powodu oba modele są porównywane w **tej samej kwantyzacji**. Szczegóły są w dokumencie o wyborze modeli.
