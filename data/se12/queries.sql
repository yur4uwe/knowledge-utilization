-- Q1. Monthly signed net imbalance and signed settlement by generation technology.
SELECT t.technology,
       SUM(f.actual_mwh - f.scheduled_mwh) AS net_imbalance_mwh,
       SUM(f.settlement_eur) AS net_settlement_eur
FROM fact_dispatch_hour f
JOIN dim_taxonomy t USING (taxonomy_key)
WHERE t.category = 'generation'
  AND f.hour_start >= TIMESTAMP '2026-10-01'
  AND f.hour_start < TIMESTAMP '2026-11-01'
GROUP BY t.technology
ORDER BY t.technology;

-- Q2. Capacity factor and curtailment by renewable technology and tariff zone.
-- For each observed one-hour row, capacity in MW × 1 h gives potential MWh.
SELECT t.technology, d.tariff_zone,
       ROUND(100 * SUM(f.actual_mwh) / NULLIF(SUM(a.nominal_capacity_mw), 0), 2)
           AS capacity_factor_pct,
       SUM(f.curtailment_mwh) AS curtailed_mwh
FROM fact_dispatch_hour f
JOIN dim_taxonomy t USING (taxonomy_key)
JOIN dim_time d USING (hour_start)
JOIN dim_asset a USING (asset_id, asset_key)
WHERE t.category = 'generation' AND t.technology IN ('Solar', 'Wind')
GROUP BY t.technology, d.tariff_zone
ORDER BY t.technology, d.tariff_zone;

-- Q3. Observed generation, consumption and their difference by region.
SELECT l.control_area, l.region,
       SUM(CASE WHEN t.category = 'generation' THEN f.actual_mwh ELSE 0 END)
           AS generation_mwh,
       SUM(CASE WHEN t.category = 'consumption' THEN f.actual_mwh ELSE 0 END)
           AS consumption_mwh,
       SUM(CASE WHEN t.category = 'generation' THEN f.actual_mwh ELSE -f.actual_mwh END)
           AS balance_mwh
FROM fact_dispatch_hour f
JOIN dim_taxonomy t USING (taxonomy_key)
JOIN dim_location l USING (location_key)
GROUP BY l.control_area, l.region
ORDER BY l.control_area, l.region;

-- Q4. Mean of the regional reserve totals over observed region-hours.
WITH hourly AS (
    SELECT l.control_area, l.region, f.hour_start, SUM(f.reserve_mw) AS reserve_mw
    FROM fact_dispatch_hour f
    JOIN dim_location l USING (location_key)
    GROUP BY l.control_area, l.region, f.hour_start
)
SELECT control_area, region, COUNT(*) AS observed_hours,
       ROUND(AVG(reserve_mw), 2) AS mean_hourly_reserve_mw
FROM hourly
GROUP BY control_area, region
ORDER BY control_area, region;

-- Q5. Smallest descending list reaching 80% of October gross settlement magnitude.
WITH by_asset AS (
    SELECT f.asset_id, SUM(ABS(f.settlement_eur)) AS gross_eur
    FROM fact_dispatch_hour f
    JOIN dim_taxonomy t USING (taxonomy_key)
    WHERE t.category = 'generation'
      AND f.hour_start >= TIMESTAMP '2026-10-01'
      AND f.hour_start < TIMESTAMP '2026-11-01'
    GROUP BY f.asset_id
    HAVING SUM(ABS(f.settlement_eur)) > 0
), ranked AS (
    SELECT asset_id, gross_eur, SUM(gross_eur) OVER () AS total_eur,
           SUM(gross_eur) OVER (ORDER BY gross_eur DESC, asset_id ROWS UNBOUNDED PRECEDING)
               AS cumulative_eur
    FROM by_asset
)
SELECT asset_id, gross_eur, ROUND(100 * cumulative_eur / total_eur, 2) AS cumulative_pct
FROM ranked
WHERE cumulative_eur - gross_eur < 0.80 * total_eur
ORDER BY gross_eur DESC, asset_id;
