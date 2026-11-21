-- Q8: WINDOW Function - Moving Average of Frequency & Redispatch Smoothing
-- Business Question: BQ4 - What is the 4-hour centered/trailing moving average of synchronous 
-- grid frequency and total dispatch output to detect multi-hour inertia and reserve drifts?

WITH hourly_system_telemetry AS (
    SELECT 
        tm.time_key,
        tm.timestamp,
        tm.tariff_zone,
        ROUND(AVG(f.avg_grid_frequency_hz), 4) AS hourly_avg_freq_hz,
        ROUND(SUM(f.actual_mwh), 2) AS total_generation_mwh,
        ROUND(SUM(f.reserve_capacity_available_mw), 2) AS total_reserve_mw
    FROM fact_dispatch_events f
    JOIN dim_time tm ON f.time_key = tm.time_key
    JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
    WHERE t.domain_category = 'GenerationAsset'
    GROUP BY tm.time_key, tm.timestamp, tm.tariff_zone
)
SELECT 
    time_key,
    timestamp,
    tariff_zone,
    hourly_avg_freq_hz,
    ROUND(AVG(hourly_avg_freq_hz) OVER (
        ORDER BY time_key 
        ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
    ), 4) AS moving_avg_freq_4h_hz,
    total_generation_mwh,
    ROUND(AVG(total_generation_mwh) OVER (
        ORDER BY time_key 
        ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
    ), 2) AS moving_avg_gen_4h_mwh,
    total_reserve_mw
FROM hourly_system_telemetry
ORDER BY time_key
LIMIT 48;
