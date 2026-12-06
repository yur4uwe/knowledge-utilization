"""Load a shared graph projection and verify timed queries against CSV data."""

import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.parse import quote

import requests
from neo4j import GraphDatabase
from rdflib import Graph, Literal, Namespace

from .queries import ASSET_ID, PREFIX, QUERIES

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "data" / "lab14" / "cleaned"
NS = Namespace("urn:se09:")
BOLT = {"neo4j": "bolt://127.0.0.1:17687", "memgraph": "bolt://127.0.0.1:17688"}
GRAPHDB = "http://127.0.0.1:17200"
WARMUPS = 3
REPEATS = 15
NUMERIC_FIELDS = {"voltage", "units", "capacity", "total"}


def load_csv(filename):
    with (SOURCE / filename).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def dataset():
    assets = load_csv("nodes.csv")
    links = load_csv("relationships.csv")
    nodes = {
        f"r{copy}_{row['id']}": {
            "id": f"r{copy}_{row['id']}",
            "category": row["label"],
            "name": row["name"],
            "technology": row["type"],
            "voltageKV": float(row["voltageKV"]),
            "capacityMW": float(row["capacityMW"]),
        }
        for copy in range(1, 5)
        for row in assets
    }
    edges = defaultdict(list)
    seen = set()
    for copy in range(1, 5):
        for row in links:
            source = f"r{copy}_{row['start_id']}"
            target = f"r{copy}_{row['end_id']}"
            kind = row["type"]
            key = (source, target, kind)
            if source not in nodes or target not in nodes or key in seen:
                raise ValueError(f"Invalid edge: {key}")
            if not re.fullmatch(r"[A-Z_]+", kind):
                raise ValueError(f"Invalid edge type: {kind}")
            seen.add(key)
            edges[kind].append({"source": source, "target": target})
    if len(nodes) != 4 * len(assets) or len(nodes) < 500:
        raise ValueError("Expected at least 500 nodes with unique IDs")
    return nodes, edges


def reference(nodes, edges):
    asset = nodes[ASSET_ID]
    groups = defaultdict(list)
    for row in nodes.values():
        if row["category"] == "GeneratingUnit":
            groups[row["technology"]].append(Decimal(str(row["capacityMW"])))
    neighbors = defaultdict(set)
    for row in edges["CONNECTED_TO"]:
        neighbors[row["source"]].add(row["target"])
    two_hops = {end for mid in neighbors[ASSET_ID] for end in neighbors[mid]}
    return {
        "Q1": [{"id": ASSET_ID, "name": asset["name"], "voltage": asset["voltageKV"]}],
        "Q2": [
            {"id": row["id"], "voltage": row["voltageKV"]}
            for row in nodes.values()
            if row["category"] == "Substation" and row["voltageKV"] >= 330
        ],
        "Q3": [
            {"technology": kind, "units": len(values), "capacity": sum(values)}
            for kind, values in groups.items()
        ],
        "Q4": [{"id": node} for node in neighbors[ASSET_ID]],
        "Q5": [{"id": node} for node in two_hops - {ASSET_ID}],
    }


def normalize(rows):
    return sorted(
        [
            {
                key: format(Decimal(str(value)).normalize(), "f") if key in NUMERIC_FIELDS else value
                for key, value in row.items()
            }
            for row in rows
        ],
        key=lambda row: json.dumps(row, ensure_ascii=False, sort_keys=True),
    )


def load_lpg(query, engine, nodes, edges):
    if query("MATCH (n) RETURN count(n) AS total") != [{"total": 0}]:
        raise ValueError("Start with an empty SE09 database")
    statement = (
        "CREATE INDEX se09_asset_id FOR (n:Asset) ON (n.id)"
        if engine == "neo4j"
        else "CREATE INDEX ON :Asset(id)"
    )
    query(statement)
    query("UNWIND $rows AS row CREATE (n:Asset) SET n = row", rows=list(nodes.values()))
    for kind, rows in edges.items():
        query(
            "UNWIND $rows AS row "
            "MATCH (a:Asset {id: row.source}), (b:Asset {id: row.target}) "
            f"CREATE (a)-[:{kind}]->(b)",
            rows=rows,
        )
    if engine == "neo4j":
        query("CALL db.awaitIndexes()")


def rdf_bytes(nodes, edges):
    graph = Graph()
    subjects = {node_id: NS[f"asset:{quote(node_id, safe='')}"] for node_id in nodes}
    for node_id, row in nodes.items():
        for key, value in row.items():
            graph.add((subjects[node_id], NS[key], Literal(value)))
    for kind, rows in edges.items():
        for row in rows:
            graph.add((subjects[row["source"]], NS[kind], subjects[row["target"]]))
    return graph.serialize(format="turtle", encoding="utf-8")


def load_rdf(http, nodes, edges):
    url = f"{GRAPHDB}/repositories"
    with (HERE / "graphdb.ttl").open("rb") as config:
        response = http.post(
            f"{GRAPHDB}/rest/repositories",
            files={"config": ("graphdb.ttl", config, "text/turtle")},
            timeout=30,
        )
    if not response.ok:
        raise RuntimeError(f"GraphDB repository creation failed: {response.status_code} {response.text}")
    http.post(
        f"{url}/se09/statements", data=rdf_bytes(nodes, edges),
        headers={"Content-Type": "text/turtle"}, timeout=30,
    ).raise_for_status()


def measure(query, engine, nodes, edges, report, save):
    if engine == "graphdb":
        checks = (
            "SELECT (COUNT(?n) AS ?total) WHERE { ?n se:id ?id }",
            "SELECT (COUNT(*) AS ?total) WHERE { ?a se:id ?i ; ?edge ?b . ?b se:id ?j }",
        )
    else:
        checks = (
            "MATCH (n:Asset) RETURN count(n) AS total",
            "MATCH (:Asset)-[r]->(:Asset) RETURN count(r) AS total",
        )
    for key, statement, expected in zip(
        ("nodes", "edges"), checks, (len(nodes), sum(map(len, edges.values()))), strict=True
    ):
        rows = normalize(query(statement))
        report[key] = rows
        save()
        if rows != [{"total": str(expected)}]:
            raise ValueError(f"{engine} {key}: expected {expected}, got {rows}")

    expected = reference(nodes, edges)
    for name, (cypher, sparql) in QUERIES.items():
        statement = sparql if engine == "graphdb" else cypher
        expected_rows = normalize(expected[name])
        result = {"expected": expected_rows, "warmup_ms": [], "samples_ms": []}
        report["queries"][name] = result
        for run in range(WARMUPS + REPEATS):
            start = perf_counter()
            rows = query(statement)
            elapsed_ms = (perf_counter() - start) * 1000
            rows = normalize(rows)
            result["actual"] = rows
            result["matches"] = rows == expected_rows
            result["warmup_ms" if run < WARMUPS else "samples_ms"].append(elapsed_ms)
            if not result["matches"]:
                save()
                raise ValueError(f"{engine} {name} run {run + 1} differed from the CSV reference")
        result["median_ms"] = median(result["samples_ms"])
        save()
        print(f"{engine:8} {name}: {len(rows):3} rows, {result['median_ms']:.3f} ms")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=(*BOLT, "graphdb"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    engine = args.engine
    output = args.output or HERE / "evidence" / f"{engine}.json"
    nodes, edges = dataset()
    report = {
        "engine": engine,
        "input_sha256": {
            file: hashlib.sha256((SOURCE / file).read_bytes()).hexdigest()
            for file in ("nodes.csv", "relationships.csv")
        },
        "queries": {},
    }

    def save():
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temporary.replace(output)

    if engine == "graphdb":
        with requests.Session() as http:
            def query(statement):
                response = http.post(
                    f"{GRAPHDB}/repositories/se09",
                    data={"query": PREFIX + statement, "infer": "false"},
                    headers={"Accept": "application/sparql-results+json"},
                    timeout=30,
                )
                response.raise_for_status()
                return [
                    {name: term["value"] for name, term in row.items()}
                    for row in response.json()["results"]["bindings"]
                ]

            load_rdf(http, nodes, edges)
            measure(query, engine, nodes, edges, report, save)
    else:
        with GraphDatabase.driver(BOLT[engine], connection_timeout=5) as driver, driver.session() as session:
            def query(statement, **params):
                return [record.data() for record in session.run(statement, params)]

            load_lpg(query, engine, nodes, edges)
            measure(query, engine, nodes, edges, report, save)


if __name__ == "__main__":
    main()
