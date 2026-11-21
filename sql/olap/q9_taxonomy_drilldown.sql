-- Q9: DRILL-DOWN Hierarchical Taxonomy Traversal
-- Business Question: BQ1 - Drill-down along the formal ontology taxonomy:
-- Level 1: Root Concept -> Level 2: Domain Category -> Level 3: Subclass -> Level 4: Class IRI -> Level 5: Concrete Asset

SELECT 
    t.root_concept,
    t.domain_category,
    t.subclass_of_name AS technology_group,
    t.class_name,
    t.class_iri,
    a.asset_name,
    COUNT(f.dispatch_event_id) AS intervals_count,
    ROUND(SUM(f.actual_mwh), 2) AS actual_energy_mwh,
    ROUND(SUM(f.imbalance_mwh), 2) AS net_imbalance_mwh,
    ROUND(AVG(f.capacity_factor_pct), 2) AS avg_capacity_factor_pct
FROM fact_dispatch_events f
JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
JOIN dim_asset a ON f.asset_key = a.asset_key
GROUP BY 
    t.root_concept,
    t.domain_category,
    t.subclass_of_name,
    t.class_name,
    t.class_iri,
    a.asset_name
ORDER BY 
    t.root_concept, 
    t.domain_category, 
    t.subclass_of_name, 
    t.class_name, 
    actual_energy_mwh DESC;
