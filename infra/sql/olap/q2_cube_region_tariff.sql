-- Q2: CUBE Multidimensional Aggregation on Region and Tariff Zone
-- Business Question: BQ3 - What is the multidimensional distribution of actual generation,
-- reserves, and curtailment across regions and tariff zones?

SELECT 
    COALESCE(l.region_name, 'ALL REGIONS') AS region_name,
    COALESCE(tm.tariff_zone, 'ALL TARIFF ZONES') AS tariff_zone,
    ROUND(SUM(f.actual_mwh), 2) AS total_actual_mwh,
    ROUND(AVG(f.reserve_capacity_available_mw), 2) AS avg_available_reserve_mw,
    ROUND(SUM(f.curtailment_mwh), 2) AS total_curtailment_mwh,
    COUNT(*) AS total_dispatch_intervals
FROM fact_dispatch_events f
JOIN dim_location l ON f.location_key = l.location_key
JOIN dim_time tm ON f.time_key = tm.time_key
GROUP BY CUBE(l.region_name, tm.tariff_zone)
ORDER BY l.region_name NULLS LAST, tm.tariff_zone NULLS LAST;
