-- Run once in a Unity Catalog workspace with a managed storage location.
-- Skip CREATE CATALOG if the catalog already exists and is managed by an administrator.
CREATE CATALOG IF NOT EXISTS financial_markets;

CREATE SCHEMA IF NOT EXISTS financial_markets.bronze;
CREATE SCHEMA IF NOT EXISTS financial_markets.silver;

CREATE VOLUME IF NOT EXISTS financial_markets.bronze.eodhd_landing;
CREATE VOLUME IF NOT EXISTS financial_markets.bronze.nbp_landing;
