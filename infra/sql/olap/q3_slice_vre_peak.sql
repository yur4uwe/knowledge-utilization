-- Q3: SLICE Operational Analytics
-- Business Question: BQ2 - Slice analysis: What is the behavior and curtailment of VRE generation 
-- (Solar & Wind) specifically during the Evening Peak tariff zone?

SELECT 
    a.asset_name,
    t.class_name AS technology,
    l.region_name,
    ROUND(SUM(f.scheduled_mwh), 2) AS peak_scheduled_mwh,
    ROUND(SUM(f.actual_mwh), 2) AS peak_actual_mwh,
    ROUND(SUM(f.imbalance_mwh), 2) AS peak_imbalance_mwh,
    ROUND(SUM(f.curtailment_mwh), 2) AS peak_curtailment_mwh,
    ROUND(AVG(f.capacity_factor_pct), 2) AS avg_peak_capacity_factor_pct
FROM fact_dispatch_events f
JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
JOIN dim_asset a ON f.asset_key = a.asset_key
JOIN dim_location l ON f.location_key = l.location_key
JOIN dim_time tm ON f.time_key = tm.time_key
WHERE t.subclass_of_name = 'VREGeneration'
  AND tm.tariff_zone = 'EVENING_PEAK'
GROUP BY a.asset_name, t.class_name, l.region_name
ORDER BY peak_actual_mwh DESC;
