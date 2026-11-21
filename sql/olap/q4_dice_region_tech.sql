-- Q4: DICE Multi-Dimensional Subcube Analytics
-- Business Question: BQ2/BQ3 - Dice analysis: Subcube isolating Southern and Eastern regions 
-- for Solar and Wind technologies during daytime hours (10:00 - 16:00).

SELECT 
    l.region_name,
    t.class_name AS technology,
    tm.hour,
    ROUND(SUM(f.actual_mwh), 2) AS actual_generation_mwh,
    ROUND(SUM(f.curtailment_mwh), 2) AS curtailed_mwh,
    ROUND(AVG(f.capacity_factor_pct), 2) AS avg_capacity_factor_pct,
    ROUND(SUM(f.imbalance_settlement_cost_eur), 2) AS imbalance_cost_eur
FROM fact_dispatch_events f
JOIN dim_location l ON f.location_key = l.location_key
JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
JOIN dim_time tm ON f.time_key = tm.time_key
WHERE l.region_name IN ('Східний', 'Південний')
  AND t.class_name IN ('SolarPowerPlant', 'WindPowerPlant')
  AND tm.hour BETWEEN 10 AND 16
GROUP BY l.region_name, t.class_name, tm.hour
ORDER BY tm.hour, l.region_name, t.class_name;
