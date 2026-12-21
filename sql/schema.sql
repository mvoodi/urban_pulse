-- UrbanPulse KG - database schema (SQLite)
-- Star schema: two fact tables (regional, national) + dimensions.
-- Long ("entity-attribute-value") facts are used because indicators have
-- different year coverage; new indicators are added as rows, not columns.

PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS v_panel_core;
DROP VIEW IF EXISTS v_regional_long;
DROP TABLE IF EXISTS fact_regional;
DROP TABLE IF EXISTS fact_national;
DROP TABLE IF EXISTS raw_file;
DROP TABLE IF EXISTS dim_indicator;
DROP TABLE IF EXISTS dim_region;
DROP TABLE IF EXISTS dim_source;

CREATE TABLE dim_source (
    source_id     INTEGER PRIMARY KEY,
    code          TEXT NOT NULL UNIQUE,          -- NSC_XLSX, NSC_OPENDATA, WORLDBANK, GEOBOUNDARIES, DERIVED
    name          TEXT NOT NULL,
    url_template  TEXT,
    format        TEXT,
    license       TEXT
);

CREATE TABLE dim_region (
    region_id     INTEGER PRIMARY KEY,
    code          TEXT NOT NULL UNIQUE,          -- BAT, JAL, ... , KGZ (country total)
    name_en       TEXT NOT NULL,
    name_ru       TEXT NOT NULL,
    region_type   TEXT NOT NULL CHECK (region_type IN ('oblast', 'city', 'country')),
    iso_3166_2    TEXT                           -- links to the GeoJSON polygons
);

CREATE TABLE dim_indicator (
    indicator_id  INTEGER PRIMARY KEY,
    code          TEXT NOT NULL UNIQUE,          -- poverty_rate, avg_wage, ...
    name_en       TEXT NOT NULL,
    name_ru       TEXT,
    unit          TEXT,
    category      TEXT,                          -- social, labour, economy, ...
    level         TEXT NOT NULL CHECK (level IN ('regional', 'national')),
    source_id     INTEGER NOT NULL REFERENCES dim_source(source_id),
    source_table  TEXT,                          -- NSC table id / WB code
    formula       TEXT                           -- for DERIVED indicators
);

CREATE TABLE fact_regional (
    region_id      INTEGER NOT NULL REFERENCES dim_region(region_id),
    year           INTEGER NOT NULL CHECK (year BETWEEN 1990 AND 2030),
    indicator_id   INTEGER NOT NULL REFERENCES dim_indicator(indicator_id),
    value          REAL    NOT NULL,
    is_preliminary INTEGER NOT NULL DEFAULT 0 CHECK (is_preliminary IN (0, 1)),
    PRIMARY KEY (region_id, year, indicator_id)
);
CREATE INDEX ix_fact_regional_ind_year ON fact_regional(indicator_id, year);

CREATE TABLE fact_national (
    year           INTEGER NOT NULL,
    indicator_id   INTEGER NOT NULL REFERENCES dim_indicator(indicator_id),
    value          REAL    NOT NULL,
    PRIMARY KEY (year, indicator_id)
);

-- provenance: every raw file that was downloaded (from data/raw/manifest.csv)
CREATE TABLE raw_file (
    file_id        INTEGER PRIMARY KEY,
    source_id      INTEGER NOT NULL REFERENCES dim_source(source_id),
    url            TEXT,
    path           TEXT NOT NULL,
    bytes          INTEGER,
    sha256         TEXT NOT NULL,
    downloaded_utc TEXT
);

-- readable long view
CREATE VIEW v_regional_long AS
SELECT r.code AS region_code, r.name_en AS region, r.region_type,
       f.year, i.code AS indicator, i.name_en AS indicator_name, i.unit,
       f.value, f.is_preliminary, s.code AS source
FROM fact_regional f
JOIN dim_region    r ON r.region_id = f.region_id
JOIN dim_indicator i ON i.indicator_id = f.indicator_id
JOIN dim_source    s ON s.source_id = i.source_id;

-- wide panel of the core indicators (one row = region-year), used by the app
CREATE VIEW v_panel_core AS
SELECT region_code, region, region_type, year,
       MAX(CASE WHEN indicator = 'poverty_rate'      THEN value END) AS poverty_rate,
       MAX(CASE WHEN indicator = 'unemployment_rate' THEN value END) AS unemployment_rate,
       MAX(CASE WHEN indicator = 'grp_per_capita'    THEN value END) AS grp_per_capita,
       MAX(CASE WHEN indicator = 'avg_wage'          THEN value END) AS avg_wage,
       MAX(CASE WHEN indicator = 'population'        THEN value END) AS population,
       MAX(CASE WHEN indicator = 'income_ratio'      THEN value END) AS income_ratio,
       MAX(CASE WHEN indicator = 'investment_per_capita' THEN value END) AS investment_per_capita,
       MAX(CASE WHEN indicator = 'grp_share_agri'    THEN value END) AS grp_share_agri
FROM v_regional_long
WHERE region_type <> 'country'
GROUP BY region_code, region, region_type, year;
