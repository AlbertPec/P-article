<h1>
  <img src="backend/admin/static/particle-icon.svg" alt="Logo P-article" width="48" align="absmiddle">
  P-article
</h1>

Aplikacja mobilna ułatwiająca zapoznawanie się z artykułami naukowymi w przystępnej i angażującej formie. Inspirując się formatem znanym z mediów społecznościowych, takich jak Facebook, oraz krótkimi artykułami popularnonaukowymi, przygotujemy aplikację, która z wykorzystaniem SI będzie przekształcać wybrane artykuły naukowe w krótkie, zrozumiałe i atrakcyjne formy. Treści będą prezentowane w formie serii kart, które użytkownik będzie mógł przeglądać w wygodny, intuicyjny sposób.

## Aktualny stan

Zaimplementowane są:

- pełny pipeline PDF → Markdown → części → przepisane partie → nagłówki → eksport,
- serwer REST FastAPI z listą artykułów, metadanymi i particle’ami,
- strona administracyjna do dodawania PDF-ów i zmiany stylu przepisywania,
- aplikacja Jetpack Compose z feedem, ekranem artykułu, historią i ustawieniami,
- synchronizacja aplikacji z serwerem, lokalny magazyn Room oraz pamięć obrazów,
- stany czytania, historia, tryb ciemny i konfigurowalny adres serwera,
- ranking i układ paneli na feedzie oraz przechodzenie do kolejnej części.

Pipeline eksportuje `headers.json` i `panels.json`. Obrazy paneli pochodzą ze stałej puli w `backend/panel_images/`, w której na razie jest 10 jednokolorowych obrazów zastępczych. Artykuły wyeksportowane wcześniej trzeba przetworzyć ponownie od etapu `panels`. Funkcje rekomendacji i quizów są planowane, ale nie stanowią jeszcze docelowego przepływu aplikacji.

## Wymagane funkcjonalności

- skracanie i przekształcanie artykułu z zachowaniem faktów i sensu,
- zapisywanie i synchronizowanie artykułów,
- intuicyjna, atrakcyjna prezentacja treści w aplikacji Android.

## Opcjonalne funkcjonalności

- rekomendowanie artykułów zbliżonych tematycznie,
- quizy i pole na notatki,
- personalizacja promptu i stylu przepisywania.

## Historia prac

| Data | Status |
|------|--------|
| 23.10.2026 | Eksperymentowanie z modelami do skracania artykułów |
| 30.10.2026 | Wstępna konfiguracja projektu aplikacji Android |
| 08.11.2026 | Prototyp interfejsu i pipeline’u generowania particle’ów |
| 21.11.2026 | Implementacja parsera, pipeline’u LLM, serwera, synchronizacji, historii i panelu administracyjnego |
| 22.11.2026 | Feed paneli, przechodzenie do particle’a, ikony i lokalne zarządzanie stanami |
| 28.11.2026 | Dopracowanie logiki feedu i przenoszenia informacji o panelu |

## Słownik pojęć

| Pojęcie | Znaczenie |
|---------|-----------|
| **article** / artykuł | Oryginalny artykuł naukowy w PDF. |
| **article_id** | Identyfikator artykułu UUIDv4. |
| **part** | Fragment wycięty z `article.md`, zwykle zaplanowany na około 4–5 minut czytania. |
| **particle** / p-article | Przepisana, przystępniejsza wersja partu. |
| **header** / nagłówek | Chwytliwy nagłówek wygenerowany dla particle’a. |
| **panel** | Element feedu składający się z nagłówka i obrazu. |
| **status** | Stan czytania particle’a: nowy, przeczytany, zapisany lub ukryty. |

## Struktura projektu

- `app/` — aplikacja Android w Kotlinie:
  - Jetpack Compose i Navigation Compose,
  - Room do lokalnego magazynowania artykułów, particle’ów i paneli,
  - repozytorium łączące API REST z lokalnym cache,
  - warstwa `domain/feed/` odpowiedzialna za ranking i układ paneli.
- `backend/` — serwer FastAPI, strona administracyjna i pipeline Python:
  - `p_article_server/` — API i odczyt danych,
  - `pipeline/` — parser, podział, przepisywanie, nagłówki, metadane i eksport,
  - `article-skills/` — skille Claude Code uruchamiane przez etapy,
  - `admin/` — interfejs uploadu i konfiguracji,
  - `tests/` — testy serwera, administracji i eksportu.
- `test_data/` — dane i przykładowe wyniki używane podczas rozwijania pipeline’u.
- `high-level-architecture-v2.md` — architektura komunikacji i formatu danych.

## Uruchamianie

### Aplikacja Android

Wymagane są Android Studio lub Android SDK oraz emulator albo urządzenie z Androidem 7.0/API 24 lub nowszym.

```powershell
.\gradlew.bat installDebug
```

Domyślny adres serwera aplikacji to `http://10.0.2.2:8005`, czyli host komputera widziany z emulatora Androida. Po uruchomieniu można zmienić adres w ekranie Ustawienia.

Do wskazania serwera podczas kompilacji użyj:

```powershell
.\gradlew.bat installDebug -PparserServerUrl=http://localhost:8005
```

Na urządzeniu fizycznym podaj adres IP komputera w sieci lokalnej, np. `http://192.168.1.20:8005`.

### Backend i panel administracyjny

Backend wymaga Python 3.13 lub 3.14. Szczegóły zależności i instalacji dla systemów macOS znajdują się w [backend/README.md](backend/README.md).

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[pipeline,dev]"
.venv\Scripts\python -m admin
```

Panel administracyjny będzie dostępny pod `http://127.0.0.1:8001`. Jednocześnie uruchamia serwer API pod `0.0.0.0:8005`.

Z poziomu strony administracyjnej można:

- przesłać jeden lub wiele PDF-ów i uruchomić cały pipeline,
- obserwować postęp i pełny log kolejnego etapu,
- zmienić styl, język, długość i dodatkowe instrukcje przepisywania.

Serwer REST można uruchomić bez panelu administracyjnego:

```powershell
cd backend
.venv\Scripts\p-article-server --data-dir data
```

Serwer bez uwierzytelnienia nasłuchuje domyślnie na `127.0.0.1:8005`. Na telefonie w sieci lokalnej uruchom go z `--host 0.0.0.0`.

```powershell
.venv\Scripts\p-article-server --data-dir data --host 0.0.0.0 --port 8005
```

## Przepływ danych

```mermaid
flowchart LR
    PDF[Artykuł PDF] --> ADMIN[Panel administracyjny]
    ADMIN -->|pipeline| PARSE[Parser PDF → Markdown]
    PARSE --> SPLIT[Split na części]
    SPLIT --> REWRITE[Przepisanie LLM]
    REWRITE --> HEADERS[Nagłówki]
    HEADERS --> PANELS[Panele]
    PANELS --> EXPORT[Eksport do backend/data]
    EXPORT --> API[Serwer FastAPI]
    API --> SYNC[Aplikacja Android]
    SYNC --> ROOM[Baza Room i cache obrazów]
```

### Ekrany i lokalny stan

1. **Feed** — synchronizuje listę artykułów i pobiera brakujące particle’y do cache Room.
2. **Artykuł** — renderuje Markdown, obrazy i przycisk przejścia do następnej części.
3. **Historia** — pokazuje liczbę przeczytanych części i pozwala wrócić do artykułu.
4. **Ustawienia** — obsługuje tryb ciemny i adres serwera.

Stan czytania i dane synchronizowane z serwera są przechowywane lokalnie. Ustawienie trybu ciemnego i adres serwera są zapisywane w `SharedPreferences`.

## API backendu

- `GET /articles` — lista dostępnych artykułów i liczby particle’ów,
- `GET /articles/{article_id}` — metadane artykułu,
- `GET /articles/{article_id}/particles/{part_no}/panels` — nagłówki i obrazy paneli,
- `GET /articles/{article_id}/particles/{part_no}` — treść particle’a i obrazy zakodowane base64,
- `POST /recommendations` — rekomendacje na podstawie przeczytanych identyfikatorów.

API nie wymaga uwierzytelnienia i zwraca błędy jako `application/problem+json`. Szczegółowy format danych i założenia architektury opisano w [high-level-architecture-v2.md](high-level-architecture-v2.md).

## Testy

Backend:

```powershell
cd backend
.venv\Scripts\pytest
```

Aplikacja Android:

```powershell
.\gradlew.bat testDebugUnitTest
.\gradlew.bat connectedDebugAndroidTest
```

Testy urządzenia wymagają podłączonego emulatora lub telefonu z Androidem.


## Autorzy

- [Kinga Bunkowska](https://github.com/KingaBunkowska)
- [Maciej Nowakowski](https://github.com/MaciekBartoszNowakowski)
- [Albert Pęciak](https://github.com/AlbertPec)
