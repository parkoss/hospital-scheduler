# Plánování směn v malé nemocnici

Školní projekt – paralelní generování rozpisů 12hodinových směn lékařů (denní a noční).

- **Autor:** Marek Sedláček
- **Škola:** SPŠE Ječná
- **Rok:** 2026/2027

## Spuštění bez IDE
Vyžaduje pouze Python 3 (bez externích knihoven).
- Poklikáním na `bin/spustit.bat`, nebo v kořeni projektu: `python src/main.py`
- Po spuštění neběží žádný výpočet, program čeká na příkaz.

## Příkazy
`start` (spustí), `status` (stav procesů), `pause` / `resume`, `restart` (znovu načte JSON), `export` (HTML rozpis pro lékaře do `output/`), `config` (výběr JSONu), `exit` (ukončí aplikaci i procesy).

## Složky a testy
- `src/` kód | `config/` scénáře `vo1`–`r5x` | `test/` testy | `doc/` dokumentace | `bin/` spouštěč | `logs/`, `output/` běhové výstupy (mimo Git)
- Testy: `python test/test_scheduler.py`
