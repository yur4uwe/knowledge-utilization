-- Q1: ROLLUP Hierarchical Aggregation on Taxonomy
-- Business Question: BQ1 - What is the total generation, scheduled energy, and net imbalance
-- across the taxonomy hierarchy (Root -> Domain -> Class -> Asset)?

SELECT 
    COALESCE(t.domain_category, 'ALL DOMAINS') AS domain_category,
    COALESCE(t.class_name, 'ALL CLASSES') AS class_name,
    COALESCE(a.asset_name, 'ALL ASSETS') AS asset_name,
    ROUND(SUM(f.scheduled_mwh), 2) AS total_scheduled_mwh,
    ROUND(SUM(f.actual_mwh), 2) AS total_actual_mwh,
    ROUND(SUM(f.imbalance_mwh), 2) AS total_imbalance_mwh,
    ROUND(SUM(f.imbalance_settlement_cost_eur), 2) AS total_settlement_cost_eur
FROM fact_dispatch_events f
JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
JOIN dim_asset a ON f.asset_key = a.asset_key
GROUP BY ROLLUP(t.domain_category, t.class_name, a.asset_name)
ORDER BY 
    t.domain_category NULLS LAST, 
    t.class_name NULLS LAST, 
    total_actual_mwh DESC;
