-- Financial Markets | 6.3.6 | Yahoo Finance z Bronze do Silver
-- Uruchom cały plik w Databricks SQL Editor. Ostatni wynik to kontrola importu.
-- Skrypt tworzy lub zastępuje wyłącznie widok yahoo_etfs_quality i tabelę
-- yahoo_etfs_clean w Silver. Pozostawia Bronze, EODHD i NBP bez zmian.

-- 1. Widok zachowuje wszystkie wiersze z Bronze oraz wynik kontroli każdego wiersza.
-- Dane z kroku 6.3.5 pochodzą z pięciu znanych plików. Zachowujemy oba symbole.
CREATE OR REPLACE VIEW financial_markets.silver.yahoo_etfs_quality AS
WITH instrumenty (symbol, yahoo, rynek, waluta, plik) AS (
    VALUES
        ('CNDX.AS',       'CNDX.AS',      'EURONEXT_AMSTERDAM', 'EUR', 'CNDX_AS.csv'),
        ('EMIM.AS',       'EMIM.AS',      'EURONEXT_AMSTERDAM', 'EUR', 'EMIM_AS.csv'),
        ('ETFBM40TR.WAR', 'ETFBM40TR.WA', 'GPW',                'PLN', 'ETFBM40TR_WAR.csv'),
        ('ETFBW20TR.WAR', 'ETFBW20TR.WA', 'GPW',                'PLN', 'ETFBW20TR_WAR.csv'),
        ('SXR8.XETRA',    'SXR8.DE',      'XETRA',              'EUR', 'SXR8_XETRA.csv')
),
typy AS (
    SELECT
        UPPER(TRIM(eodhd_ticker)) AS symbol,
        UPPER(TRIM(ticker)) AS yahoo_ticker,
        UPPER(TRIM(`exchange`)) AS market,
        UPPER(TRIM(currency)) AS currency,
        `date` AS raw_date,
        TRY_CAST(TRIM(`date`) AS DATE) AS `date`,
        TRY_CAST(TRIM(`open`) AS DOUBLE) AS `open`,
        TRY_CAST(TRIM(high) AS DOUBLE) AS high,
        TRY_CAST(TRIM(low) AS DOUBLE) AS low,
        TRY_CAST(TRIM(`close`) AS DOUBLE) AS `close`,
        TRY_CAST(TRIM(adj_close) AS DOUBLE) AS adjusted_close,
        `volume` AS raw_volume,
        -- CSV zawiera np. 11912.0. Usuwamy tylko ułamki złożone z samych zer.
        CASE WHEN TRIM(`volume`) RLIKE '^[0-9]+([.]0+)?$'
             THEN TRY_CAST(REGEXP_REPLACE(TRIM(`volume`), '[.]0+$', '') AS BIGINT)
        END AS `volume`,
        TRIM(`source`) AS raw_source,
        source_file,
        ingestion_timestamp
    FROM financial_markets.bronze.yahoo_etfs_raw
),
klucze AS (
    SELECT t.*, COUNT(*) OVER (PARTITION BY t.symbol, t.`date`) AS key_count
    FROM typy t
)
SELECT
    k.*,
    CASE
        WHEN i.symbol IS NULL OR k.ingestion_timestamp IS NULL
          OR COALESCE(k.raw_source, '') <> 'yahoo_finance_via_yfinance_unofficial'
            THEN 'CHECK_SOURCE'
        WHEN k.`date` IS NULL OR k.`date` > CURRENT_DATE() THEN 'INVALID_DATE'
        WHEN k.key_count > 1 THEN 'DUPLICATE_KEY'
        WHEN k.`open` IS NULL OR k.high IS NULL OR k.low IS NULL
          OR k.`close` IS NULL OR k.adjusted_close IS NULL
          OR ISNAN(k.`open`) OR ISNAN(k.high) OR ISNAN(k.low)
          OR ISNAN(k.`close`) OR ISNAN(k.adjusted_close)
          OR LEAST(k.`open`, k.high, k.low, k.`close`, k.adjusted_close) <= 0
          OR GREATEST(k.`open`, k.high, k.low, k.`close`, k.adjusted_close) = CAST('Infinity' AS DOUBLE)
            THEN 'INVALID_PRICE'
        WHEN k.low > k.high THEN 'INVALID_RANGE'
        WHEN k.`open` < k.low OR k.`open` > k.high THEN 'OPEN_OUTSIDE_RANGE'
        WHEN k.`close` < k.low OR k.`close` > k.high THEN 'CLOSE_OUTSIDE_RANGE'
        WHEN k.`volume` IS NULL THEN 'INVALID_VOLUME'
        WHEN k.`volume` = 0 THEN 'ZERO_VOLUME'
        ELSE 'OK'
    END AS quality_status
FROM klucze k
LEFT JOIN instrumenty i ON k.symbol = i.symbol AND k.yahoo_ticker = i.yahoo
    AND k.market = i.rynek AND k.currency = i.waluta AND k.source_file = i.plik;

-- 2. Pełne odtworzenie odrębnej tabeli historycznej z zaakceptowanych wierszy.
-- Układ i typy kolumn są zgodne z silver.eodhd_etfs_clean.
-- Nazwy CSV nie zawierają czasu pozyskania danych. Nie zastępujemy go czasem importu.
CREATE OR REPLACE TABLE financial_markets.silver.yahoo_etfs_clean
USING DELTA AS
SELECT
    symbol, `date`, `open`, high, low, `close`, adjusted_close, `volume`,
    'YAHOO_FINANCE' AS `source`,
    source_file,
    CAST(NULL AS TIMESTAMP) AS source_file_timestamp,
    ingestion_timestamp,
    CURRENT_TIMESTAMP() AS silver_updated_at
FROM financial_markets.silver.yahoo_etfs_quality
WHERE quality_status = 'OK';

-- 3. Lista do weryfikacji. Ten SELECT można uruchamiać również osobno.
-- Nie zmieniamy historycznych cen i nie zastępujemy wolumenu średnią.
SELECT symbol, raw_date, `open`, high, low, `close`, raw_volume,
       quality_status, source_file
FROM financial_markets.silver.yahoo_etfs_quality
WHERE quality_status <> 'OK'
ORDER BY symbol, raw_date;

-- 4. Porównanie wyniku z audytem CSV i liczbą sesji w nowej tabeli.
-- OK oznacza zgodność z audytem. Wiersze do wyjaśnienia pozostają w widoku.
WITH wzorzec (symbol, oczekiwane, otwarcia, zamkniecia, zera) AS (
    VALUES
        ('CNDX.AS',       2756, 3, 27, 1),
        ('EMIM.AS',       2761, 0,  0, 0),
        ('ETFBM40TR.WAR', 1780, 0,  0, 0),
        ('ETFBW20TR.WAR', 1946, 0,  0, 0),
        ('SXR8.XETRA',    2742, 0,  0, 7)
),
ocena AS (
    SELECT
        COALESCE(symbol, '(brak symbolu)') AS symbol,
        COUNT(*) AS bronze,
        SUM(CASE WHEN quality_status = 'OPEN_OUTSIDE_RANGE' THEN 1 ELSE 0 END) AS open_poza,
        SUM(CASE WHEN quality_status = 'CLOSE_OUTSIDE_RANGE' THEN 1 ELSE 0 END) AS close_poza,
        SUM(CASE WHEN quality_status = 'ZERO_VOLUME' THEN 1 ELSE 0 END) AS wolumen_0,
        SUM(CASE WHEN quality_status <> 'OK' THEN 1 ELSE 0 END) AS do_sprawdzenia
    FROM financial_markets.silver.yahoo_etfs_quality
    GROUP BY COALESCE(symbol, '(brak symbolu)')
),
wynik AS (
    SELECT symbol, COUNT(*) AS silver, COUNT(DISTINCT `date`) AS sesje
    FROM financial_markets.silver.yahoo_etfs_clean
    GROUP BY symbol
)
SELECT
    COALESCE(w.symbol, o.symbol, s.symbol) AS symbol,
    o.bronze, o.open_poza, o.close_poza, o.wolumen_0, o.do_sprawdzenia,
    COALESCE(s.silver, 0) AS silver,
    s.silver - s.sesje AS duplikaty,
    CASE WHEN o.bronze = w.oczekiwane
              AND o.open_poza = w.otwarcia AND o.close_poza = w.zamkniecia
              AND o.wolumen_0 = w.zera
              AND o.do_sprawdzenia = w.otwarcia + w.zamkniecia + w.zera
              AND s.silver + o.do_sprawdzenia = o.bronze
              AND s.sesje = s.silver
         THEN 'OK' ELSE 'DO SPRAWDZENIA' END AS status
FROM wzorzec w
FULL OUTER JOIN ocena o ON w.symbol = o.symbol
FULL OUTER JOIN wynik s ON s.symbol = COALESCE(w.symbol, o.symbol)
ORDER BY 1;
