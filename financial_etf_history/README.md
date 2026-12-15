# Historyczne dane 5 ETF-ów – OHLCV

**Cel:** wygenerować 5 oddzielnych plików CSV z rzeczywistymi dziennymi cenami otwarcia i zamknięcia (oraz OHLCV), na użytek prywatnego projektu edukacyjnego.

## Źródło i ograniczenia

Dane pochodzą z Yahoo Finance przez nieoficjalną bibliotekę `yfinance` (brak gwarancji dostępności wszystkich instrumentów, niezawodności ani uprawnień do redystrybucji). **Ten pakiet nie zawiera cen historycznych**, ponieważ na etapie tworzenia nie można było ich wiarygodnie pobrać. Nie zawiera żadnych fikcyjnych notowań.

| Ticker Yahoo | Ticker EODHD | Start próby | Oczekiwany CSV |
| --- | --- | --- | --- |
| SXR8.DE | SXR8.XETRA | 2016-01-01 | SXR8_XETRA.csv |
| CNDX.AS | CNDX.AS | 2016-01-01 | CNDX_AS.csv |
| EMIM.AS | EMIM.AS | 2016-01-01 | EMIM_AS.csv |
| ETFBW20TR.WA | ETFBW20TR.WAR | 2019-01-07 | ETFBW20TR_WAR.csv |
| ETFBM40TR.WA | ETFBM40TR.WAR | 2019-09-05 | ETFBM40TR_WAR.csv |

Oba polskie ETF-y zadebiutowały dopiero w 2019 r.

## Instalacja (Windows / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python download_etf_history.py
```

Wyniki: `data/historical_etfs/*.csv` oraz `download_report.csv`.

W CSV znajdują się kolumny:
`date,ticker,eodhd_ticker,exchange,currency,open,high,low,close,volume,adj_close,source`.

## Weryfikacja

- Sprawdź `download_report.csv`. `ERROR` oznacza brak pliku danego symbolu; `PARTIAL` – ostrzeżenie o dacie startowej, świeżości lub odrzuconych rekordach.
- Nie wszystkie symbole GPW muszą mieć wieloletnią historię w Yahoo. Jeśli źródło nie zwróci danych, **nie uzupełniaj ich wymyślonymi cenami**.
- Porównaj nachodzący okres z już pobranymi CSV z darmowego EODHD (2025-10-20 do 2026-10-16). Weryfikuj daty, `open`, `close`, walutę, korekty splitów i źródła przed scaleniem.
- Sposób użycia danych w publicznie dostępnej aplikacji Streamlit podlega prawom/licencjom dostawcy – prywatny projekt edukacyjny nie oznacza prawa do publicznej redystrybucji.

## Powiązanie z codziennym zasilaniem

Ten skrypt służy do pobrania historii z Yahoo Finance. [Osobny DAG EODHD](../dags/eodhd_daily_pipeline.py) pobiera bieżące notowania w dni robocze. Zanim połączysz dane z obu źródeł, porównaj symbole, waluty, daty i sposób korygowania cen. Pliki CSV z tej części projektu nie są automatycznie dołączane do tabeli Bronze.
