CREATE TABLE dim_time (
    hour_start TIMESTAMP PRIMARY KEY CHECK (hour_start = date_trunc('hour', hour_start)),
    calendar_date DATE NOT NULL CHECK (calendar_date = CAST(hour_start AS DATE)),
    tariff_zone VARCHAR NOT NULL
);

CREATE TABLE dim_asset (
    asset_key INTEGER PRIMARY KEY,
    asset_id VARCHAR NOT NULL,
    asset_name VARCHAR NOT NULL,
    nominal_capacity_mw DECIMAL(12, 3) NOT NULL CHECK (nominal_capacity_mw >= 0),
    valid_from TIMESTAMP NOT NULL CHECK (valid_from = date_trunc('hour', valid_from)),
    valid_to TIMESTAMP CHECK (valid_to > valid_from AND valid_to = date_trunc('hour', valid_to)),
    UNIQUE (asset_id, valid_from),
    UNIQUE (asset_id, asset_key)
);

CREATE TABLE dim_taxonomy (
    taxonomy_key INTEGER PRIMARY KEY,
    category VARCHAR NOT NULL CHECK (category IN ('generation', 'consumption')),
    technology VARCHAR NOT NULL,
    UNIQUE (category, technology)
);

CREATE TABLE dim_location (
    location_key INTEGER PRIMARY KEY,
    control_area VARCHAR NOT NULL,
    region VARCHAR NOT NULL,
    UNIQUE (control_area, region)
);

CREATE TABLE dim_dispatch_status (
    status_key INTEGER PRIMARY KEY,
    status_code VARCHAR NOT NULL UNIQUE
);

CREATE TABLE fact_dispatch_hour (
    asset_id VARCHAR NOT NULL,
    hour_start TIMESTAMP NOT NULL REFERENCES dim_time(hour_start),
    asset_key INTEGER NOT NULL,
    taxonomy_key INTEGER NOT NULL REFERENCES dim_taxonomy(taxonomy_key),
    location_key INTEGER NOT NULL REFERENCES dim_location(location_key),
    status_key INTEGER NOT NULL REFERENCES dim_dispatch_status(status_key),
    scheduled_mwh DECIMAL(12, 3) NOT NULL CHECK (scheduled_mwh >= 0),
    actual_mwh DECIMAL(12, 3) NOT NULL CHECK (actual_mwh >= 0),
    curtailment_mwh DECIMAL(12, 3) NOT NULL CHECK (curtailment_mwh >= 0),
    settlement_eur DECIMAL(12, 2) NOT NULL,
    reserve_mw DECIMAL(12, 3) NOT NULL CHECK (reserve_mw >= 0),
    PRIMARY KEY (asset_id, hour_start),
    FOREIGN KEY (asset_id, asset_key) REFERENCES dim_asset(asset_id, asset_key)
);
