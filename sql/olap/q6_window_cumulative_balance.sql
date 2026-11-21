-- Q6: WINDOW Function - Cumulative Generation and Energy Tracking
-- Business Question: BQ1 - What is the daily total and progressive cumulative generation (MWh) 
-- and running net imbalance over time for each technology class?

WITH daily_tech_stats AS (
    SELECT 
        tm.date,
        t.class_name AS technology,
        ROUND(SUM(f.actual_mwh), 2) AS daily_actual_mwh,
        ROUND(SUM(f.imbalance_mwh), 2) AS daily_imbalance_mwh
    FROM fact_dispatch_events f
    JOIN dim_time tm ON f.time_key = tm.time_key
    JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
    WHERE t.domain_category = 'GenerationAsset'
    GROUP BY tm.date, t.class_name
)
SELECT 
    date,
    technology,
    daily_actual_mwh,
    ROUND(SUM(daily_actual_mwh) OVER (
        PARTITION BY technology 
        ORDER BY date 
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ), 2) AS cumulative_actual_mwh,
    daily_imbalance_mwh,
    ROUND(SUM(daily_imbalance_mwh) OVER (
        PARTITION BY technology 
        ORDER BY date 
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ), 2) AS cumulative_imbalance_mwh
FROM daily_tech_stats
ORDER BY technology, date;
