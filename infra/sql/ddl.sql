-- DDL for OLAP Star Schema in DuckDB
-- Domain: Energy System Management (Domain Knowledge Hub)
-- Reference: Lab 12 (Kimball Dimensional Modeling)

-- Clean up existing tables if recreating schema
DROP TABLE IF EXISTS fact_dispatch_events;
DROP TABLE IF EXISTS dim_taxonomy;
DROP TABLE IF EXISTS dim_asset;
DROP TABLE IF EXISTS dim_time;
DROP TABLE IF EXISTS dim_location;
DROP TABLE IF EXISTS dim_event_type;

-- 1. Taxonomy Dimension (uses OWL 2 / IEC CIM ontology IRIs from Lab 08 / Lab 05)
CREATE TABLE dim_taxonomy (
    taxonomy_key        INTEGER PRIMARY KEY,
    class_iri           VARCHAR NOT NULL,
    class_name          VARCHAR NOT NULL,
    subclass_of_iri     VARCHAR,
    subclass_of_name    VARCHAR,
    domain_category     VARCHAR NOT NULL,
    root_concept        VARCHAR NOT NULL,
    cim_mapping         VARCHAR,
    is_dispatchable     BOOLEAN NOT NULL
);

-- 2. Grid Asset Dimension (with SCD Type 2 tracking support)
CREATE TABLE dim_asset (
    asset_key               INTEGER PRIMARY KEY,
    asset_id                VARCHAR NOT NULL,
    asset_name              VARCHAR NOT NULL,
    nominal_capacity_mw     DOUBLE NOT NULL,
    voltage_kv              DOUBLE NOT NULL,
    connection_substation   VARCHAR NOT NULL,
    dispatch_profile        VARCHAR NOT NULL,
    commissioning_year      INTEGER,
    scd_version             INTEGER NOT NULL DEFAULT 1,
    scd_valid_from          TIMESTAMP NOT NULL,
    scd_valid_to            TIMESTAMP,
    scd_is_current          BOOLEAN NOT NULL DEFAULT TRUE
);

-- 3. Temporal Dimension (Hourly grain with tariff zones)
CREATE TABLE dim_time (
    time_key        INTEGER PRIMARY KEY, -- Format: YYYYMMDDHH
    timestamp       TIMESTAMP NOT NULL,
    date            DATE NOT NULL,
    year            INTEGER NOT NULL,
    quarter         INTEGER NOT NULL,
    month           INTEGER NOT NULL,
    month_name      VARCHAR NOT NULL,
    day             INTEGER NOT NULL,
    hour            INTEGER NOT NULL,
    day_of_week     INTEGER NOT NULL,
    day_name        VARCHAR NOT NULL,
    is_weekend      BOOLEAN NOT NULL,
    tariff_zone     VARCHAR NOT NULL     -- NIGHT_OFFPEAK, DAY_SHOULDER, EVENING_PEAK
);

-- 4. Regional Grid Location Dimension
CREATE TABLE dim_location (
    location_key            INTEGER PRIMARY KEY,
    region_code             VARCHAR NOT NULL,
    region_name             VARCHAR NOT NULL,
    control_area            VARCHAR NOT NULL,
    interconnection_zone    VARCHAR NOT NULL,
    substation_hub          VARCHAR NOT NULL
);

-- 5. Event and Dispatch Status Dimension
CREATE TABLE dim_event_type (
    event_type_key      INTEGER PRIMARY KEY,
    event_code          VARCHAR NOT NULL,
    event_category      VARCHAR NOT NULL,
    severity_level      VARCHAR NOT NULL,
    settlement_rule     VARCHAR NOT NULL
);

-- Fact Table: Hourly Grid Dispatch and Balancing Telemetry
CREATE TABLE fact_dispatch_events (
    dispatch_event_id               BIGINT PRIMARY KEY,
    time_key                        INTEGER NOT NULL REFERENCES dim_time(time_key),
    asset_key                       INTEGER NOT NULL REFERENCES dim_asset(asset_key),
    taxonomy_key                    INTEGER NOT NULL REFERENCES dim_taxonomy(taxonomy_key),
    location_key                    INTEGER NOT NULL REFERENCES dim_location(location_key),
    event_type_key                  INTEGER NOT NULL REFERENCES dim_event_type(event_type_key),
    
    -- Additive Measures
    scheduled_mwh                   DOUBLE NOT NULL,
    actual_mwh                      DOUBLE NOT NULL,
    imbalance_mwh                   DOUBLE NOT NULL,
    curtailment_mwh                 DOUBLE NOT NULL,
    imbalance_settlement_cost_eur   DOUBLE NOT NULL,
    
    -- Semi-Additive Measures (additive across assets/regions, non-additive across time)
    reserve_capacity_available_mw   DOUBLE NOT NULL,
    
    -- Non-Additive Measures (intensive / computed ratios)
    capacity_factor_pct             DOUBLE NOT NULL,
    avg_grid_frequency_hz           DOUBLE NOT NULL
);

-- Indexes for dimensional query optimization
CREATE INDEX idx_fact_time ON fact_dispatch_events(time_key);
CREATE INDEX idx_fact_asset ON fact_dispatch_events(asset_key);
CREATE INDEX idx_fact_taxonomy ON fact_dispatch_events(taxonomy_key);
CREATE INDEX idx_fact_location ON fact_dispatch_events(location_key);
CREATE INDEX idx_fact_event_type ON fact_dispatch_events(event_type_key);
