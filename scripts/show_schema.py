#!/usr/bin/env python3
"""
Inspects and visualizes the DuckDB OLAP Star Schema directly via Python.
Useful for capturing schema and table structure screenshots without standalone DuckDB CLI.
"""

import duckdb

DB_PATH = "data/energy_hub_olap.duckdb"

def inspect_schema():
    con = duckdb.connect(DB_PATH, read_only=True)
    
    print("\n" + "="*60)
    print("DUCKDB OLAP STAR SCHEMA: TABLES & ROW COUNTS")
    print("="*60)
    con.sql("""
        SELECT table_name AS "Table Name", estimated_size AS "Rows"
        FROM duckdb_tables() 
        WHERE schema_name = 'main'
        ORDER BY table_name;
    """).show()

    print("="*60)
    print("TAXONOMY DIMENSION SAMPLE (dim_taxonomy)")
    print("="*60)
    con.sql("""
        SELECT taxonomy_key, class_name, cim_mapping, domain_category 
        FROM dim_taxonomy 
        ORDER BY taxonomy_key 
        LIMIT 5;
    """).show()

    print("="*60)
    print("FACT DISPATCH EVENTS: GRAIN, KEYS & MEASURES")
    print("="*60)
    con.sql("DESCRIBE fact_dispatch_events;").show()

    con.close()

if __name__ == "__main__":
    inspect_schema()
