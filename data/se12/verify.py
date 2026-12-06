"""Execute the SE12 star schema and compare results with a hand-calculated fixture."""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent
EXPECTED = (
    [("Solar", -10, -120), ("Thermal", -3, -10), ("Wind", 3, 20)],
    [
        ("Solar", "DAY", 43.33, 15),
        ("Solar", "PEAK", 50, 4),
        ("Wind", "DAY", 50, 2),
        ("Wind", "PEAK", 40, 1),
    ],
    [("UA", "East", 110, 0, 110), ("UA", "West", 275, 145, 130)],
    [("UA", "East", 2, 22.5), ("UA", "West", 3, 22)],
    [("S1", 200, 74.07), ("W1", 40, 88.89)],
)


def check_rejected(db, label, values, constraint):
    try:
        db.execute(
            "INSERT INTO fact_dispatch_hour VALUES (?, ?, ?, ?, ?, ?, 0, 0, 0, 0, 0)",
            values,
        )
    except duckdb.ConstraintException as error:
        if constraint not in str(error):
            raise
        print(f"PASS {label}: {error}")
    else:
        raise AssertionError(f"Accepted invalid fact: {label}")


def main():
    with duckdb.connect() as db:
        db.execute((ROOT / "schema.sql").read_text())
        print(f"DuckDB {duckdb.__version__}: DDL OK")
        db.execute((ROOT / "fixture.sql").read_text())
        [(count,)] = db.sql("SELECT COUNT(*) FROM fact_dispatch_hour").fetchall()
        assert count == 10, count
        print(f"PASS fixture: {count} facts")

        versions = db.sql("""
            SELECT asset_key FROM fact_dispatch_hour
            WHERE asset_id = 'S1' ORDER BY hour_start
        """).fetchall()
        assert versions == [(1,), (2,), (2,)], versions
        overlaps = db.sql("""
            SELECT COUNT(*) FROM dim_asset earlier
            JOIN dim_asset later
              ON earlier.asset_id = later.asset_id AND earlier.valid_from < later.valid_from
            WHERE earlier.valid_to IS NULL OR earlier.valid_to > later.valid_from
        """).fetchall()
        assert overlaps == [(0,)], overlaps
        print("PASS SCD2: versions 1, 2, 2 across the boundary; no overlaps")

        check_rejected(
            db,
            "duplicate asset-hour with another version",
            ("S1", "2026-10-01 13:00:00", 2, 1, 1, 1),
            "primary key",
        )
        check_rejected(
            db,
            "version belongs to another asset",
            ("W1", "2026-10-01 14:00:00", 1, 2, 1, 1),
            "foreign key",
        )
        check_rejected(
            db,
            "unknown hour",
            ("W1", "2026-10-01 16:00:00", 3, 2, 1, 1),
            "foreign key",
        )

        queries = db.extract_statements((ROOT / "queries.sql").read_text())
        for number, (query, expected) in enumerate(
            zip(queries, EXPECTED, strict=True), 1
        ):
            result = db.execute(query)
            columns = [column[0] for column in result.description]
            rows = result.fetchall()
            assert rows == expected, (number, rows, expected)
            print(f"\nPASS Q{number}: {' | '.join(columns)}")
            for row in rows:
                print(" | ".join(map(str, row)))


if __name__ == "__main__":
    main()
