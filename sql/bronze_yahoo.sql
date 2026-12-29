-- Financial Markets | 6.3.5 | Yahoo Finance z Volume do tabeli Bronze
-- W Databricks SQL Editor uruchom kolejno trzy instrukcje lub wybierz Run all.
-- Kontrolę z części 3 można później uruchamiać samodzielnie.

-- 1. Zachowujemy 12 kolumn CSV jako tekst. Dopiero w Silver zmienimy typy.
-- Dwie ostatnie kolumny wskazują plik źródłowy i czas załadowania do tabeli.
CREATE TABLE IF NOT EXISTS financial_markets.bronze.yahoo_etfs_raw (
    `date`              STRING,
    ticker              STRING,
    eodhd_ticker        STRING,
    `exchange`          STRING,
    currency            STRING,
    `open`              STRING,
    high                STRING,
    low                 STRING,
    `close`             STRING,
    `volume`            STRING,
    adj_close           STRING,
    `source`            STRING,
    source_file         STRING,
    ingestion_timestamp TIMESTAMP
)
USING DELTA;

-- 2. Ładujemy wyłącznie pięć sprawdzonych CSV. Bez filtrowania cen i wolumenu.
-- force = false pozwala pominąć pliki już załadowane do tej tabeli przez COPY INTO.
COPY INTO financial_markets.bronze.yahoo_etfs_raw
FROM (
    SELECT
        `date`, ticker, eodhd_ticker, `exchange`, currency,
        `open`, high, low, `close`, `volume`, adj_close, `source`,
        _metadata.file_name AS source_file,
        current_timestamp() AS ingestion_timestamp
    FROM '/Volumes/financial_markets/bronze/yahoo_landing/'
)
FILEFORMAT = CSV
FILES = (
    'CNDX_AS.csv',
    'EMIM_AS.csv',
    'ETFBM40TR_WAR.csv',
    'ETFBW20TR_WAR.csv',
    'SXR8_XETRA.csv'
)
FORMAT_OPTIONS ('header' = 'true', 'inferSchema' = 'false', 'mode' = 'FAILFAST')
COPY_OPTIONS ('force' = 'false');

-- 3. Kontrola danych w tabeli Delta. Wzorzec pochodzi z kroku 6.3.4.
-- Oczekujemy 5 wyników OK, łącznie 11 985 wierszy i 0 duplikatów.
-- Dla każdego ETF-u jedna data oznacza jedną sesję. Błędne daty liczymy osobno.
WITH wzorzec (symbol, yahoo, plik, oczekiwane, od_dnia) AS (
    VALUES
        ('CNDX.AS',       'CNDX.AS',      'CNDX_AS.csv',       2756, DATE '2016-01-04'),
        ('EMIM.AS',       'EMIM.AS',      'EMIM_AS.csv',       2761, DATE '2016-01-04'),
        ('ETFBM40TR.WAR', 'ETFBM40TR.WA', 'ETFBM40TR_WAR.csv', 1780, DATE '2019-09-05'),
        ('ETFBW20TR.WAR', 'ETFBW20TR.WA', 'ETFBW20TR_WAR.csv', 1946, DATE '2019-01-07'),
        ('SXR8.XETRA',    'SXR8.DE',      'SXR8_XETRA.csv',    2742, DATE '2016-01-04')
),
notowania AS (
    SELECT
        eodhd_ticker AS symbol,
        ticker, source_file, ingestion_timestamp,
        TRY_CAST(`date` AS DATE) AS dzien
    FROM financial_markets.bronze.yahoo_etfs_raw
),
kontrola AS (
    SELECT
        n.symbol,
        COUNT(*) AS wiersze,
        COUNT(DISTINCT n.dzien) AS sesje,
        COUNT(n.dzien) - COUNT(DISTINCT n.dzien) AS duplikaty,
        COUNT(*) - COUNT(n.dzien) AS bledne_daty,
        MIN(n.dzien) AS pierwsza_data,
        MAX(n.dzien) AS ostatnia_data,
        SUM(CASE WHEN n.ticker = w.yahoo AND n.source_file = w.plik
                      AND n.ingestion_timestamp IS NOT NULL
                 THEN 0 ELSE 1 END) AS bledy_pochodzenia
    FROM notowania n
    LEFT JOIN wzorzec w ON n.symbol = w.symbol
    GROUP BY n.symbol
)
SELECT
    COALESCE(w.symbol, k.symbol, '(brak symbolu)') AS symbol,
    w.oczekiwane,
    COALESCE(k.wiersze, 0) AS wiersze,
    COALESCE(k.sesje, 0) AS sesje,
    k.duplikaty,
    k.bledne_daty,
    k.bledy_pochodzenia,
    k.pierwsza_data,
    k.ostatnia_data,
    CASE
        WHEN w.symbol IS NULL THEN 'NIEOCZEKIWANY SYMBOL'
        WHEN k.wiersze IS NULL THEN 'BRAK DANYCH'
        WHEN k.wiersze = w.oczekiwane AND k.sesje = w.oczekiwane
             AND k.pierwsza_data = w.od_dnia AND k.ostatnia_data = DATE '2026-10-16'
             AND k.bledy_pochodzenia = 0 THEN 'OK'
        ELSE 'DO SPRAWDZENIA'
    END AS status
FROM wzorzec w
FULL OUTER JOIN kontrola k ON w.symbol = k.symbol
ORDER BY 1;
