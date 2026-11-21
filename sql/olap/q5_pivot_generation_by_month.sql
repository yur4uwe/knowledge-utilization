-- Q5: PIVOT Cross-Tabulation
-- Business Question: BQ1/BQ3 - Pivot generation: Matrix of total actual generation (MWh) 
-- across generation technology classes (columns) by Ukrainian Grid Regions (rows).

PIVOT (
    SELECT 
        l.region_name,
        t.class_name AS technology,
        f.actual_mwh
    FROM fact_dispatch_events f
    JOIN dim_location l ON f.location_key = l.location_key
    JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
    WHERE t.domain_category = 'GenerationAsset'
)
ON technology IN (
    'NuclearPowerPlant', 
    'ThermalPowerPlant', 
    'HydroPowerPlant', 
    'SolarPowerPlant', 
    'WindPowerPlant'
)
USING ROUND(SUM(actual_mwh), 2)
GROUP BY region_name
ORDER BY region_name;
