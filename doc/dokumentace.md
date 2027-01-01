# Dokumentace: Plánování směn v malé nemocnici

- **Projekt:** Plánování směn v malé nemocnici (`hospital_scheduler`) – školní projekt
- **Autor:** Marek Sedláček (`<doplň e-mail>`)
- **Škola:** SPŠE Ječná | **Datum:** 1. 1. 2027 | **Verze:** 1.0

## 1. Požadavky (Use Case)
- Univerzální plánování 12h denních a nočních směn z externího JSONu (bez zásahu do kódu).
- Skutečně paralelní vyhledávání (`multiprocessing`) bez duplikování práce v režimech `ALL`, `LIMIT`, `TIMEOUT`.
- Žádný automatický výpočet po startu; interaktivní příkazy `start`, `status` (detail procesů), `pause`, `resume`, `restart` a `exit`.
- Průběžné logování každého procesu zvlášť na disk (`flush()`) pro zpětnou analýzu i při pádu PC.
- **Funkce navíc:** export přehledného rozpisu do HTML tabulky pro lékaře (barvy, tisk, souhrn směn a preferencí) a vstupní kontrola proveditelnosti před spuštěním procesů.
- **Případy užití:** uživatel vybírá/upravuje JSON, spouští či restartuje výpočet, sleduje stav procesů, pozastavuje/obnovuje běh, exportuje HTML a kontroluje logy.

## 2. Architektura aplikace
Aplikace používá vzor **Master–Worker**:
- `main.py` – konzolové menu.
- `coordinator.py` (`SchedulerCoordinator` + `worker_process`) – rozdělí začátky rozpisů (prefixy) do sdílené fronty `task_queue` a zakončí je značkou `None` pro každý proces. Pauzu a zastavení řídí `mp.Event` (`run_event`, `stop_event`), režim `LIMIT` chrání zámek `shared_found.get_lock()`. Pomocné vlákno sbírá stav z `result_queue` a hlídá `TIMEOUT`.
- `config_loader.py` – načtení JSONu, výchozí hodnoty a `check_feasibility()`.
- `solver.py` – generování unikátních prefixů a backtracking s prořezáváním (`minimums_possible`).
- `html_export.py` – vygeneruje HTML rozpis po dnech a souhrn na lékaře (`html.escape`, `@media print`).

```mermaid
flowchart LR
    M[main.py - CLI] --> C[coordinator.py]
    M --> H[html_export.py]
    C --> L[config_loader.py]
    C --> S[solver.py]
    C --> Q[task_queue + result_queue]
    Q --> W[worker_process 1..N]
    W --> S
    W --> D[logs/worker_N.log]
