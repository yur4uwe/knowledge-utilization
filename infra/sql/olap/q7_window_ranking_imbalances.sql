-- Q7: WINDOW Function - Pareto Ranking of Financial Imbalances
-- Business Question: BQ5 - Pareto analysis: Which assets cause the largest financial settlement 
-- penalties, and what is their cumulative contribution share?

WITH asset_costs AS (
    SELECT 
        a.asset_name,
        t.class_name AS technology,
        l.region_name,
        ROUND(SUM(f.imbalance_mwh), 2) AS net_imbalance_mwh,
        ROUND(SUM(ABS(f.imbalance_settlement_cost_eur)), 2) AS abs_settlement_cost_eur
    FROM fact_dispatch_events f
    JOIN dim_asset a ON f.asset_key = a.asset_key
    JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
    JOIN dim_location l ON f.location_key = l.location_key
    GROUP BY a.asset_name, t.class_name, l.region_name
),
ranked_costs AS (
    SELECT 
        asset_name,
        technology,
        region_name,
        net_imbalance_mwh,
        abs_settlement_cost_eur,
        DENSE_RANK() OVER (ORDER BY abs_settlement_cost_eur DESC) AS cost_rank,
        ROUND(SUM(abs_settlement_cost_eur) OVER (
            ORDER BY abs_settlement_cost_eur DESC 
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ), 2) AS running_total_cost_eur,
        ROUND(SUM(abs_settlement_cost_eur) OVER (), 2) AS grand_total_cost_eur
    FROM asset_costs
)
SELECT 
    cost_rank,
    asset_name,
    technology,
    region_name,
    net_imbalance_mwh,
    abs_settlement_cost_eur,
    running_total_cost_eur,
    ROUND((running_total_cost_eur / grand_total_cost_eur) * 100.0, 2) AS cumulative_cost_share_pct
FROM ranked_costs
ORDER BY cost_rank;
