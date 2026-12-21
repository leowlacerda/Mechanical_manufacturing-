PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS materials (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    grade TEXT NOT NULL,
    form TEXT NOT NULL,
    unit TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS price_indexes (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    frequency TEXT NOT NULL CHECK (frequency = 'monthly'),
    unit TEXT NOT NULL,
    query_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS index_observations (
    index_code TEXT NOT NULL REFERENCES price_indexes(code),
    period TEXT NOT NULL CHECK (length(period) = 6),
    value REAL NOT NULL CHECK (value > 0),
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (index_code, period)
);

CREATE TABLE IF NOT EXISTS material_index_links (
    material_code TEXT PRIMARY KEY REFERENCES materials(code),
    index_code TEXT NOT NULL REFERENCES price_indexes(code)
);

CREATE TABLE IF NOT EXISTS price_observations (
    id INTEGER PRIMARY KEY,
    material_code TEXT NOT NULL REFERENCES materials(code),
    unit_price REAL NOT NULL CHECK (unit_price > 0),
    currency TEXT NOT NULL CHECK (currency = 'BRL'),
    observed_on TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_reference TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    UNIQUE (material_code, observed_on, source_reference)
);

CREATE INDEX IF NOT EXISTS price_observations_material_date
    ON price_observations(material_code, observed_on);
