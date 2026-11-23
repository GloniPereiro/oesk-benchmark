# Wybór modeli i kwantyzacji

Projekt OESK: porównanie lokalnych modeli LLM w Ollamie, **Qwen 3.5 4B** i **Bielik v3 4.5B**.

Data przygotowania modeli: 2026-11-22

## 1. Czym jest kwantyzacja

Model LLM to miliardy liczb, czyli wag. W oryginale każda waga zajmuje 16 bitów (FP16/BF16). Kwantyzacja zapisuje wagi na mniejszej liczbie bitów (8, 4…). Wagi dzieli się na bloki i każdy blok dostaje własny współczynnik skali, co ogranicza błąd zaokrągleń.

Oznaczenia:
- **Q8_0**: ~8,5 bita na wagę. Jakość praktycznie nie do odróżnienia od FP16.
- **Q4_K_M**: ~4,8 bita na wagę. „K” to k-quants (kwantyzacja blokowa z superblokami). „M” (medium) to miks precyzji: najbardziej wrażliwe tensory (część `attention.wv` i `feed_forward.w2`) są zapisane w Q6_K, reszta w Q4_K.

Wpływ na badany system:

| Aspekt | Efekt mniejszej liczby bitów |
|---|---|
| Rozmiar w pamięci | proporcjonalnie mniejszy |
| Szybkość generowania | wyższa: generowanie jest ograniczone przepustowością pamięci, a każdy token wymaga odczytu wszystkich wag |
| Mieszczenie się w VRAM | łatwiejsze (dostępne ~5,8 GB z 6 GB) |
| Jakość odpowiedzi | może nieznacznie spaść |

## 2. Plan eksperymentu: układ czynnikowy 2²

Badane są dwa czynniki, każdy na dwóch poziomach:

| Czynnik | Poziom 1 | Poziom 2 |
|---|---|---|
| Model | Qwen 3.5 4B | Bielik v3 4.5B |
| Kwantyzacja | Q4_K_M | Q8_0 |

Daje to 4 konfiguracje. Taki układ pozwala ocenić:
1. wpływ modelu na wydajność i jakość,
2. wpływ kwantyzacji na wydajność i jakość,
3. interakcję czynników, czyli czy oba modele tracą na kwantyzacji w tym samym stopniu.

## 3. Konfiguracje testowe

| ID | Nazwa w Ollamie | Kwantyzacja | Rozmiar | Digest (ID) | Źródło |
|---|---|---|---|---|---|
| Q-Q4 | `qwen3.5:4b` | Q4_K_M | 3,3 GB | `d8b0f5e9760c` | oficjalna biblioteka Ollama |
| Q-Q8 | `qwen3.5:4b-q8_0` | Q8_0 | 5,2 GB | `e15635ee9312` | oficjalna biblioteka Ollama |
| B-Q4 | `bielik-4.5b-v3:q4_K_M` | Q4_K_M | 2,9 GB | `2d2295de641b` | kwantyzacja własna z FP16 (llama.cpp) |
| B-Q8 | `SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0` | Q8_0 | 5,1 GB | `818476f48b29` | oficjalny model SpeakLeash |

Parametry modeli:

| | Qwen 3.5 4B | Bielik v3 4.5B |
|---|---|---|
| Liczba parametrów | 4.2B (+ projektor obrazu CLIP 333.51M) | 4.8B |
| Architektura | qwen35 (multimodalna: tekst i obraz) | llama (tylko tekst) |
| Embedding length | 2560 | 2048 |
| Maks. okno kontekstu | 262 144 | 8 192 |
| Możliwości (capabilities) | completion, vision, tools, thinking | completion |
| Tryb myślenia | dostępny, **domyślnie włączony** (`default true`) | brak |
| Format czatu | renderer/parser `qwen3.5` (wymaga Ollamy ≥ 0.30.0) | ChatML (`<\|im_start\|>`, `<\|im_end\|>`) |
| Domyślne parametry próbkowania | `temperature 1`, `top_k 20`, `top_p 0.95`, `presence_penalty 1.5` | `temperature 0.1` |
| Licencja | Apache 2.0 | Apache 2.0 |

Wynik `ollama show qwen3.5:4b` (fragment):

```
Model
  architecture        qwen35
  parameters          4.2B
  context length      262144
  embedding length    2560
  quantization        Q4_K_M
  requires            0.30.0
  renderer            qwen3.5
  parser              qwen3.5
Capabilities
  completion, vision, tools, thinking (levels: false, true; default: true)
Projector
  architecture        clip
  parameters          333.51M
Parameters
  presence_penalty    1.5
  temperature         1
  top_k               20
  top_p               0.95
```

## 4. Procedura odtworzenia (PowerShell)

### 4.1. Pobranie modeli

```powershell
ollama pull qwen3.5:4b
ollama pull qwen3.5:4b-q8_0
ollama pull SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0
ollama pull SpeakLeash/bielik-4.5b-v3.0-instruct:FP16
```

### 4.2. Kwantyzacja Bielika do Q4_K_M

SpeakLeash udostępnia w Ollamie Bielika 4.5B v3 tylko w wariantach Q8_0 i FP16. Wariant Q4_K_M powstaje z FP16.

Narzędzie: **llama.cpp, build b12602** (instalacja przez winget, ID `ggml.llamacpp`).

> **Uwaga:** `ollama create --quantize` działa wyłącznie przy imporcie z plików safetensors. Dla modelu GGUF zwraca błąd `create-time quantization is only supported for safetensors imports`. Dlatego użyto narzędzia `llama-quantize` z llama.cpp, czyli silnika, na którym opiera się Ollama.

Komendy wykonuje się w jednym oknie PowerShella, bo zmienne obowiązują do jego zamknięcia.

```powershell
# 0. Instalacja llama.cpp (potem otworzyć nowe okno PowerShella)
winget install llama.cpp

# 1. Sprawdzenie dostępności narzędzia
Get-Command llama-quantize

# 2. Folder roboczy projektu
$dir = "$HOME\oesk\models"
New-Item -ItemType Directory -Force -Path $dir

# 3. Plik wynikowy
$out = "$dir\Bielik-4.5B-v3.0-Instruct.Q4_K_M.gguf"

# 4. Lokalizacja pliku GGUF FP16 w magazynie Ollamy
$src = ((ollama show SpeakLeash/bielik-4.5b-v3.0-instruct:FP16 --modelfile | Select-String '^FROM ').Line -replace '^FROM ','').Trim()
$src

# 5. Kwantyzacja FP16 -> Q4_K_M
llama-quantize $src $out Q4_K_M

# 6. Kontrola rozmiaru pliku
Get-Item $out | Select-Object Name, @{n='GB';e={[math]::Round($_.Length/1GB,2)}}

# 7. Modelfile: szablon i parametry z oficjalnego Q8_0, podmieniona tylko linia FROM
$mf = ollama show SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0 --modelfile | ForEach-Object { if ($_ -match '^FROM ') { "FROM $out" } else { $_ } }
[IO.File]::WriteAllLines("$dir\Modelfile-bielik-q4", $mf)

# 8. Podgląd Modelfile
Get-Content "$dir\Modelfile-bielik-q4" | Select-Object -First 10

# 9. Import do Ollamy
ollama create bielik-4.5b-v3:q4_K_M -f "$dir\Modelfile-bielik-q4"
```

Dlaczego tak:
- Szablon czatu i parametry są **kopiowane z oficjalnego Q8_0**. Dzięki temu warianty B-Q4 i B-Q8 różnią się wyłącznie kwantyzacją.
- `[IO.File]::WriteAllLines` zamiast `Out-File`, bo Windows PowerShell 5.1 dodaje BOM, który może zepsuć parsowanie Modelfile.
- `ollama create` kopiuje GGUF do własnego magazynu (`.ollama\models\blobs`). Plik w `oesk\models` można później usunąć.

### 4.3. Weryfikacja

```powershell
# Oczekiwane: architecture llama, parameters 4.8B, context length 8192, quantization Q4_K_M
ollama show bielik-4.5b-v3:q4_K_M

# Szablon i parametry identyczne z oficjalnym Q8_0 (brak wyniku = identyczne)
Compare-Object (ollama show SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0 --template) (ollama show bielik-4.5b-v3:q4_K_M --template)
Compare-Object (ollama show SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0 --parameters) (ollama show bielik-4.5b-v3:q4_K_M --parameters)
```

Uzyskany wynik `ollama show bielik-4.5b-v3:q4_K_M`:

```
architecture        llama
parameters          4.8B
context length      8192
embedding length    2048
quantization        Q4_K_M
stop                "<|im_end|>"
stop                "<|im_start|>"
temperature         0.1
```

### 4.4. Sprzątanie

```powershell
# Dopiero po pozytywnej weryfikacji
ollama rm SpeakLeash/bielik-4.5b-v3.0-instruct:FP16
ollama list
```

Stan końcowy (`ollama list`):

```
NAME                                         ID              SIZE
bielik-4.5b-v3:q4_K_M                        2d2295de641b    2.9 GB
SpeakLeash/bielik-4.5b-v3.0-instruct:Q8_0    818476f48b29    5.1 GB
qwen3.5:4b-q8_0                              e15635ee9312    5.2 GB
qwen3.5:4b                                   d8b0f5e9760c    3.3 GB
```

## 5. Zagrożenia dla trafności porównania

1. **Różne narzędzia kwantyzacji.** Qwen Q4_K_M przygotował zespół Ollamy, Bielik Q4_K_M powstał lokalnie przez `llama-quantize`. Format Q4_K_M jest ten sam, ale szczegóły procesu mogą się różnić (np. użycie macierzy ważności, imatrix).
2. **Domyślne parametry modeli są różne** (Bielik: `temperature 0.1`; Qwen: `temperature 1`, `top_k 20`, `top_p 0.95`, `presence_penalty 1.5`). W testach wszystkie parametry (`temperature`, `seed`, `num_ctx`, `num_predict`) są ustawiane jawnie i identycznie dla wszystkich konfiguracji.
3. **Qwen 3.5 ma tryb myślenia (reasoning) domyślnie włączony.** Generuje on dodatkowe tokeny, co wydłuża czas odpowiedzi. W testach tryb jest ustawiany jawnie (parametr `think` w API), a tokeny myślenia są liczone osobno.
4. **Qwen 3.5 jest multimodalny** (projektor CLIP, 333.51M parametrów). Enkoder obrazu może zajmować część VRAM, co wpływa na porównanie zajętości pamięci. Należy to sprawdzić w `ollama ps`.
5. **Warianty Q8_0 (5,1–5,2 GB) są na granicy dostępnego VRAM.** Należy sprawdzać `ollama ps` (kolumna PROCESSOR). Częściowe przeniesienie warstw na CPU jest wynikiem do raportu, nie błędem.
