"""Bounded, read-only adapters for the pinned Hub snapshots."""

from pathlib import Path
from typing import cast

import duckdb
from jsonschema import validate
from rdflib import Graph
from rdflib.query import ResultRow

from src.quality.model import jsonl
from src.semantic.compiler import compile_metric_sql, load_metrics_catalog

SNAPSHOT = Path("data/lab14/cleaned")
GRAPH_QUERIES = {
    "generation_by_substation": "q01_kq1_generation_by_substation.rq",
    "voltage_summary": "q02_kq2_high_voltage_summary.rq",
}
DIMENSIONS = {"region": "l.region_name", "technology": "t.class_name", "total": None}
METRICS = load_metrics_catalog()
TABLES = (
    "fact_dispatch_events",
    "dim_asset",
    "dim_event_type",
    "dim_location",
    "dim_taxonomy",
    "dim_time",
)


def arguments(required, **properties):
    return {
        "type": "object",
        "additionalProperties": False,
        "required": required,
        "properties": properties,
    }


TEXT = {"type": "string", "minLength": 1, "maxLength": 240}
TOOLS = {
    "graph_lookup": {
        "description": "Read demo graph tables or compare the RDF and old CSV values of a named entity.",
        "parameters": arguments(
            ["view"],
            view={"enum": [*GRAPH_QUERIES, "source_comparison"]},
            entity=TEXT,
        ),
    },
    "hybrid_search": {
        "description": "Search public text for definitions and descriptive evidence. Results may be irrelevant.",
        "parameters": arguments(["query"], query=TEXT),
    },
    "olap_metric": {
        "description": "Compute a named metric from the Lab 12 modeled dispatch dataset.",
        "parameters": arguments(
            ["metric", "group"],
            metric={"enum": list(METRICS)},
            group={"enum": list(DIMENSIONS)},
        ),
    },
}
CALL = arguments(["tool", "args"], tool={"enum": list(TOOLS)}, args={"type": "object"})


def evidence(ident, source, text, **extra):
    return {
        "id": ident,
        "source": str(source),
        "text": text,
        "visibility": "public",
        **extra,
    }


class Hub:
    def __init__(self):
        self.graph = Graph().parse(SNAPSHOT / "kb.ttl")
        self.alternatives = jsonl(SNAPSHOT / "alternatives.jsonl")
        self.search = None
        self.db = duckdb.connect(":memory:", config={"threads": 1})
        for table in TABLES:
            self.db.execute(
                f"CREATE TABLE {table} AS SELECT * FROM read_parquet(?)",
                [f"data/parquet/{table}.parquet"],
            )
        self.db.execute("SET enable_external_access = false")
        self.db.execute("SET lock_configuration = true")

    def call(self, call, *, compare_sources):
        validate(call, CALL)
        tool, args = call["tool"], call["args"]
        validate(args, TOOLS[tool]["parameters"])
        if tool == "graph_lookup":
            return self.graph_lookup(**args, compare_sources=compare_sources)
        if tool == "hybrid_search":
            return self.hybrid_search(**args)
        return self.olap_metric(**args)

    def graph_lookup(self, view, compare_sources, entity=None):
        if view == "source_comparison":
            rows = []
            for item in self.alternatives:
                if item["id"] != entity:
                    continue
                field = item["property"]
                rows.append(
                    evidence(
                        f"rdf:{entity}:{field}",
                        item["retained_source"],
                        f"{entity} {field} (retained): {item['retained']}",
                    )
                )
                if compare_sources:
                    rows.append(
                        evidence(
                            f"csv:{entity}:{field}",
                            item["previous_source"],
                            f"{entity} {field} (previous): {item['previous']}",
                        )
                    )
            return rows[:8]
        path = Path("infra/queries") / GRAPH_QUERIES[view]
        result = self.graph.query(path.read_text(encoding="utf-8"))
        rows = []
        for index, row in enumerate(result):
            if index == 12:
                break
            text = "; ".join(
                f"{key}: {str(value).split('#')[-1]}"
                for key, value in cast(ResultRow, row).asdict().items()
            )
            rows.append(
                evidence(
                    f"graph:{view}:{index}", SNAPSHOT / "kb.ttl", text, query=str(path)
                )
            )
        return rows

    def hybrid_search(self, query):
        if self.search is None:
            from src.retrieval.hybrid import HybridSearchEngine

            self.search = HybridSearchEngine(SNAPSHOT / "corpus.jsonl")
        return [
            evidence(f"chunk:{chunk['id']}", chunk["source_url"], chunk["text"][:900])
            for chunk, _ in self.search.search_hybrid_rrf(
                query,
                top_k=5,
                filter_dict={"sensitivity": "public"},
            )
        ]

    def olap_metric(self, metric, group):
        dimension = DIMENSIONS[group]
        if dimension:
            prefix, column = dimension.split(".")
            table = {"l": "dim_location", "t": "dim_taxonomy"}[prefix]
            if f"{table}.{column}" not in METRICS[metric]["dimensions_supported"]:
                return []
        sql = compile_metric_sql(metric, group_by=[dimension] if dimension else None)
        rows = self.db.execute(sql).fetchmany(12)
        return [
            evidence(
                f"olap:{metric}:{group}:{index}",
                f"infra/semantic/metrics.yml#{metric}",
                f"Lab 12 demo data — {row[0] if dimension else 'total'}: "
                f"{row[-1]} {METRICS[metric]['unit']}",
                dataset="data/parquet_manifest.json",
            )
            for index, row in enumerate(rows)
            if row[-1] is not None
        ]
