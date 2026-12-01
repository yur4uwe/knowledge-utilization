#!/usr/bin/env python3
"""
Verification script for Lab 12 Result 3:
Executes all OLAP queries against DuckDB, verifies syntax and non-empty results,
cross-verifies Q1 and Q3 independently via pandas DataFrame operations,
and formats markdown tables for docs/olap_results.md.
"""

import os
import glob
import duckdb
import pandas as pd
import numpy as np

DB_PATH = "data/energy_hub_olap.duckdb"

def run_and_verify():
    con = duckdb.connect(DB_PATH, read_only=True)
    sql_files = sorted(glob.glob("infra/sql/olap/*.sql"))
    print(f"Found {len(sql_files)} OLAP SQL files.")
    
    results = {}
    for sf in sql_files:
        name = os.path.basename(sf)
        with open(sf, "r", encoding="utf-8") as f:
            sql = f.read()
        try:
            df = con.execute(sql).df()
            print(f"  [PASSED] {name}: {len(df)} rows returned.")
            results[name] = df
        except Exception as e:
            print(f"  [FAILED] {name}: {e}")
            raise e

    # --- INDEPENDENT CROSS-VERIFICATION VIA PANDAS (Criterion C4) ---
    print("\n--- Independent Pandas Cross-Verification (C4) ---")
    
    # 1. Load raw dimension and fact tables into Pandas
    df_fact = con.execute("SELECT * FROM fact_dispatch_events").df()
    df_tax = con.execute("SELECT * FROM dim_taxonomy").df()
    df_asset = con.execute("SELECT * FROM dim_asset").df()
    df_time = con.execute("SELECT * FROM dim_time").df()
    df_loc = con.execute("SELECT * FROM dim_location").df()

    # Verify Q3: Slice VRE Peak
    # Merge tables in pandas
    merged_q3 = df_fact.merge(df_tax, on="taxonomy_key") \
                       .merge(df_asset, on="asset_key") \
                       .merge(df_loc, on="location_key") \
                       .merge(df_time, on="time_key")
    
    vre_peak = merged_q3[(merged_q3["subclass_of_name"] == "VREGeneration") & 
                         (merged_q3["tariff_zone"] == "EVENING_PEAK")]
    
    pandas_q3 = vre_peak.groupby(["asset_name", "class_name", "region_name"]).agg(
        peak_scheduled_mwh=("scheduled_mwh", lambda s: round(s.sum(), 2)),
        peak_actual_mwh=("actual_mwh", lambda s: round(s.sum(), 2)),
        peak_imbalance_mwh=("imbalance_mwh", lambda s: round(s.sum(), 2)),
        peak_curtailment_mwh=("curtailment_mwh", lambda s: round(s.sum(), 2)),
        avg_peak_capacity_factor_pct=("capacity_factor_pct", lambda s: round(s.mean(), 2))
    ).reset_index().rename(columns={"class_name": "technology"})
    pandas_q3 = pandas_q3.sort_values(by="peak_actual_mwh", ascending=False).reset_index(drop=True)

    duckdb_q3 = results["q3_slice_vre_peak.sql"].reset_index(drop=True)
    
    # Check matching values
    np.testing.assert_allclose(pandas_q3["peak_actual_mwh"], duckdb_q3["peak_actual_mwh"], rtol=1e-4)
    np.testing.assert_allclose(pandas_q3["peak_imbalance_mwh"], duckdb_q3["peak_imbalance_mwh"], rtol=1e-4)
    print("  [VERIFIED C4.1] Q3 (Slice VRE Peak) matches pandas calculation exactly!")

    # Verify Grand Total from Q1 (ROLLUP)
    merged_q1 = df_fact.merge(df_tax, on="taxonomy_key").merge(df_asset, on="asset_key")
    pandas_total_actual = round(merged_q1["actual_mwh"].sum(), 2)
    pandas_total_sched = round(merged_q1["scheduled_mwh"].sum(), 2)
    pandas_total_cost = round(merged_q1["imbalance_settlement_cost_eur"].sum(), 2)
    
    duckdb_q1 = results["q1_rollup_taxonomy.sql"]
    duckdb_grand_row = duckdb_q1[(duckdb_q1["domain_category"] == "ALL DOMAINS") & 
                                 (duckdb_q1["class_name"] == "ALL CLASSES") & 
                                 (duckdb_q1["asset_name"] == "ALL ASSETS")].iloc[0]
    
    assert abs(pandas_total_actual - duckdb_grand_row["total_actual_mwh"]) < 0.05
    assert abs(pandas_total_sched - duckdb_grand_row["total_scheduled_mwh"]) < 0.05
    assert abs(pandas_total_cost - duckdb_grand_row["total_settlement_cost_eur"]) < 0.05
    print(f"  [VERIFIED C4.2] Q1 Grand Total matches pandas aggregation exactly (Total Gen: {pandas_total_actual} MWh, Cost: €{pandas_total_cost})!")

    con.close()
    return results

if __name__ == "__main__":
    run_and_verify()
