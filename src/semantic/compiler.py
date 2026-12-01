"""
Semantic Layer Metric Compiler (Lab 12, Result 4).
Parses infra/semantic/metrics.yml, generates optimized DuckDB SQL queries,
and verifies multi-path query consistency (Criterion C2, C3).
"""

import os
import sys

import duckdb
import numpy as np
import yaml

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
METRICS_FILE = os.path.join(PROJECT_ROOT, "infra", "semantic", "metrics.yml")
DB_PATH = os.path.join(
    PROJECT_ROOT,
    "data",
    "energy_hub_olap.duckdb",
)


def load_metrics_catalog():
    with open(METRICS_FILE, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return {m["id"]: m for m in data["metrics"]}


def compile_metric_sql(
    metric_id: str,
    group_by: list[str] | None = None,
    where_clauses: list[str] | None = None,
) -> str:
    """
    Compiles an executable DuckDB SQL query for a requested metric definition,
    automatically resolving necessary dimension joins, base filters, and grouping sets.
    """
    catalog = load_metrics_catalog()
    if metric_id not in catalog:
        raise ValueError(
            f"Metric '{metric_id}' not found in semantic catalog. Available: {list(catalog.keys())}"
        )

    m = catalog[metric_id]

    # Base tables and joins
    joins = set(m.get("sources", {}).get("joins", []))
    filters = list(m.get("filters", []))

    if where_clauses:
        filters.extend(where_clauses)

    # Check if dimensions require extra joins
    alias_to_join = {
        "t": "JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key",
        "dim_taxonomy": "JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key",
        "a": "JOIN dim_asset a ON f.asset_key = a.asset_key",
        "dim_asset": "JOIN dim_asset a ON f.asset_key = a.asset_key",
        "tm": "JOIN dim_time tm ON f.time_key = tm.time_key",
        "dim_time": "JOIN dim_time tm ON f.time_key = tm.time_key",
        "l": "JOIN dim_location l ON f.location_key = l.location_key",
        "dim_location": "JOIN dim_location l ON f.location_key = l.location_key",
        "e": "JOIN dim_event_type e ON f.event_type_key = e.event_type_key",
        "dim_event_type": "JOIN dim_event_type e ON f.event_type_key = e.event_type_key",
    }

    select_dims = []
    group_dims = []
    if group_by:
        for dim in group_by:
            select_dims.append(dim)
            group_dims.append(dim)
            prefix = dim.split(".")[0]
            if prefix in alias_to_join:
                join_stmt = alias_to_join[prefix]
                if not any(join_stmt.split()[2] == j.split()[2] for j in joins):
                    joins.add(join_stmt)

    select_items = []
    if select_dims:
        select_items.extend(select_dims)
    select_items.append(f"{m['formula']} AS {m['id']}")

    from_clause = m["sources"]["fact"]
    joins_clause = " \n    ".join(sorted(joins)) if joins else ""
    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""
    group_clause = f"GROUP BY {', '.join(group_dims)}" if group_dims else ""
    order_clause = (
        f"ORDER BY {group_dims[0]}" if group_dims else f"ORDER BY {m['id']} DESC"
    )

    sql = f"""SELECT 
    {", ".join(select_items)}
FROM {from_clause}
    {joins_clause}
{where_clause}
{group_clause}
{order_clause};"""
    return sql


def verify_consistency():
    """
    Executes Criterion C3:
    Demonstrates that >= 2 distinct analytical questions produce mathematically identical
    results through different query paths:
    Question 1: Total Generation by Region
      Path A: Direct manual ad-hoc SQL on fact table with raw joins.
      Path B: Semantic layer metric compilation of total_generation_mwh grouped by dim_location.region_name.
    Question 2: Total Net Imbalance by Technology Class
      Path A: Raw multi-table analytical query with manual arithmetic.
      Path B: Semantic layer metric compilation of net_imbalance_mwh grouped by dim_taxonomy.class_name.
    """
    con = duckdb.connect(DB_PATH, read_only=True)

    print("=== Testing Semantic Layer Multi-Path Consistency (Criterion C3) ===")

    # --- Question 1 Consistency ---
    # Path A: Direct ad-hoc query
    sql_q1_direct = """
        SELECT 
            l.region_name,
            ROUND(SUM(f.actual_mwh), 2) AS total_generation_mwh
        FROM fact_dispatch_events f
        JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
        JOIN dim_location l ON f.location_key = l.location_key
        WHERE t.domain_category = 'GenerationAsset'
        GROUP BY l.region_name
        ORDER BY l.region_name;
    """
    # Path B: Semantic Layer Generated SQL
    sql_q1_semantic = compile_metric_sql(
        "total_generation_mwh", group_by=["l.region_name"]
    )

    df_q1_direct = con.execute(sql_q1_direct).df()
    df_q1_semantic = con.execute(sql_q1_semantic).df()

    np.testing.assert_allclose(
        df_q1_direct["total_generation_mwh"],
        df_q1_semantic["total_generation_mwh"],
        rtol=1e-5,
    )
    assert (df_q1_direct["region_name"] == df_q1_semantic["region_name"]).all()
    print(
        "  [PASSED C3.1] Question 1 (Generation by Region): Direct vs Semantic Layer yields 100% identical results!"
    )
    print(df_q1_semantic.to_string(index=False))

    # --- Question 2 Consistency ---
    # Path A: Direct raw join with manual arithmetic
    sql_q2_direct = """
        SELECT 
            t.class_name,
            ROUND(SUM(f.actual_mwh - f.scheduled_mwh), 2) AS net_imbalance_mwh
        FROM fact_dispatch_events f
        JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
        GROUP BY t.class_name
        ORDER BY t.class_name;
    """
    # Path B: Semantic Layer Generated SQL
    sql_q2_semantic = compile_metric_sql("net_imbalance_mwh", group_by=["t.class_name"])

    df_q2_direct = con.execute(sql_q2_direct).df()
    df_q2_semantic = con.execute(sql_q2_semantic).df()

    np.testing.assert_allclose(
        df_q2_direct["net_imbalance_mwh"],
        df_q2_semantic["net_imbalance_mwh"],
        rtol=1e-5,
    )
    assert (df_q2_direct["class_name"] == df_q2_semantic["class_name"]).all()
    print(
        "\n  [PASSED C3.2] Question 2 (Net Imbalance by Class): Direct vs Semantic Layer yields 100% identical results!"
    )
    print(df_q2_semantic.to_string(index=False))

    con.close()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--verify":
        verify_consistency()
    elif len(sys.argv) > 1 and sys.argv[1] == "--compile":
        metric = sys.argv[2]
        dims = sys.argv[3].split(",") if len(sys.argv) > 3 else None
        print(compile_metric_sql(metric, group_by=dims))
    else:
        verify_consistency()
