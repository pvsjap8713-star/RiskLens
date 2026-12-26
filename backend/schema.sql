-- RiskLens v2 PostgreSQL schema (Neon Postgres)
-- Idempotent: safe to re-run on existing databases.

CREATE TABLE IF NOT EXISTS symbols (
    symbol TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    asset_class TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS symbol_changes (
    id SERIAL PRIMARY KEY,
    old_symbol TEXT NOT NULL,
    new_symbol TEXT NOT NULL,
    change_date DATE NOT NULL,
    UNIQUE (old_symbol, new_symbol, change_date)
);

CREATE TABLE IF NOT EXISTS verified_closes (
    date DATE NOT NULL,
    ticker TEXT NOT NULL,
    nse_close DOUBLE PRECISION,
    nse_prev_close DOUBLE PRECISION,
    issue TEXT,
    reason TEXT,
    source TEXT,
    origin TEXT NOT NULL DEFAULT 'reference',
    PRIMARY KEY (date, ticker, origin)
);

CREATE TABLE IF NOT EXISTS data_versions (
    version_id TEXT PRIMARY KEY,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    end_exclusive DATE NOT NULL,
    provider TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    change_count INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS clean_prices (
    version_id TEXT NOT NULL REFERENCES data_versions(version_id) ON DELETE CASCADE,
    date DATE NOT NULL,
    ticker TEXT NOT NULL,
    adj_close DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (version_id, date, ticker)
);

CREATE INDEX IF NOT EXISTS idx_clean_prices_version_ticker
    ON clean_prices (version_id, ticker, date);

CREATE TABLE IF NOT EXISTS cleaning_log (
    id SERIAL PRIMARY KEY,
    version_id TEXT NOT NULL REFERENCES data_versions(version_id) ON DELETE CASCADE,
    date DATE,
    ticker TEXT,
    issue TEXT,
    raw_price DOUBLE PRECISION,
    clean_price DOUBLE PRECISION,
    treatment TEXT,
    reason TEXT,
    source TEXT
);

CREATE INDEX IF NOT EXISTS idx_cleaning_log_version
    ON cleaning_log (version_id, date);

CREATE TABLE IF NOT EXISTS custom_asset_cache (
    version_id TEXT NOT NULL REFERENCES data_versions(version_id) ON DELETE CASCADE,
    ticker TEXT NOT NULL,
    checked TEXT NOT NULL,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    log JSONB NOT NULL DEFAULT '[]'::jsonb,
    series JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (version_id, ticker)
);

CREATE TABLE IF NOT EXISTS computed_cache (
    cache_key TEXT PRIMARY KEY,
    version_id TEXT NOT NULL REFERENCES data_versions(version_id) ON DELETE CASCADE,
    endpoint TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_computed_cache_version
    ON computed_cache (version_id);

CREATE TABLE IF NOT EXISTS baseline_backtest (
    version_id TEXT PRIMARY KEY REFERENCES data_versions(version_id) ON DELETE CASCADE,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS verified_extreme_moves (
    ticker TEXT NOT NULL,
    date DATE NOT NULL,
    recorded_return DOUBLE PRECISION NOT NULL,
    nse_close DOUBLE PRECISION,
    nse_prev_close DOUBLE PRECISION,
    source TEXT NOT NULL,
    verification_result TEXT NOT NULL,
    corporate_action_assessment TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    reviewed_at DATE NOT NULL,
    PRIMARY KEY (ticker, date)
);
