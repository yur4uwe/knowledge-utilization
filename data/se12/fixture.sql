-- Synthetic observations. Times are UTC; tariff labels are supplied by the calendar.
INSERT INTO dim_time VALUES
    ('2026-10-01 13:00:00', '2026-10-01', 'DAY'),
    ('2026-10-01 14:00:00', '2026-10-01', 'DAY'),
    ('2026-10-01 15:00:00', '2026-10-01', 'PEAK');

INSERT INTO dim_asset VALUES
    (1, 'S1', 'Solar 1',   100, '2026-01-01', '2026-10-01 14:00:00'),
    (2, 'S1', 'Solar 1',   200, '2026-10-01 14:00:00', NULL),
    (3, 'W1', 'Wind 1',     50, '2026-01-01', NULL),
    (4, 'T1', 'Thermal 1', 100, '2026-01-01', NULL),
    (5, 'L1', 'Load 1',      0, '2026-01-01', NULL);

INSERT INTO dim_taxonomy VALUES
    (1, 'generation', 'Solar'),
    (2, 'generation', 'Wind'),
    (3, 'generation', 'Thermal'),
    (4, 'consumption', 'Industrial load');

INSERT INTO dim_location VALUES (1, 'UA', 'West'), (2, 'UA', 'East');
INSERT INTO dim_dispatch_status VALUES (1, 'NORMAL'), (2, 'CURTAILED');

-- The loader resolves the SCD2 key by natural ID and half-open validity interval.
WITH observations(
    asset_id, hour_start, taxonomy_key, location_key, status_key,
    scheduled_mwh, actual_mwh, curtailment_mwh, settlement_eur, reserve_mw
) AS (
    VALUES
        ('S1', TIMESTAMP '2026-10-01 13:00:00', 1, 1, 2,  60,  50,  5, -100, 10),
        ('W1', TIMESTAMP '2026-10-01 13:00:00', 2, 1, 2,  20,  25,  2,   30,  5),
        ('L1', TIMESTAMP '2026-10-01 13:00:00', 4, 1, 1,  38,  40,  0,    0,  0),
        ('S1', TIMESTAMP '2026-10-01 14:00:00', 1, 1, 2,  70,  80, 10,   40, 20),
        ('T1', TIMESTAMP '2026-10-01 14:00:00', 3, 2, 1,  65,  60,  0,  -20, 30),
        ('L1', TIMESTAMP '2026-10-01 14:00:00', 4, 1, 1,  48,  50,  0,    0,  0),
        ('S1', TIMESTAMP '2026-10-01 15:00:00', 1, 1, 2, 110, 100,  4,  -60, 25),
        ('W1', TIMESTAMP '2026-10-01 15:00:00', 2, 1, 2,  22,  20,  1,  -10,  6),
        ('T1', TIMESTAMP '2026-10-01 15:00:00', 3, 2, 1,  48,  50,  0,   10, 15),
        ('L1', TIMESTAMP '2026-10-01 15:00:00', 4, 1, 1,  55,  55,  0,    0,  0)
)
INSERT INTO fact_dispatch_hour
SELECT o.asset_id, o.hour_start, a.asset_key, o.taxonomy_key, o.location_key, o.status_key,
       o.scheduled_mwh, o.actual_mwh, o.curtailment_mwh, o.settlement_eur, o.reserve_mw
FROM observations o
LEFT JOIN dim_asset a
    ON o.asset_id = a.asset_id
   AND o.hour_start >= a.valid_from
   AND (a.valid_to IS NULL OR o.hour_start < a.valid_to);
