"""Freeze the ranking policy on development data, then score held-out sessions."""

import argparse
import hashlib
import json
import math
from collections import defaultdict
from datetime import date
from itertools import product
from pathlib import Path

import matplotlib
import numpy as np

from src.quality.model import jsonl
from src.reco.catalog import DATA, EVIDENCE, HUB, Catalog
from src.reco.interactions import SEED, TEST, VALIDATION
from src.reco.rank import CONFIGURATIONS, MODEL, REVISION, Ranker, fusion

matplotlib.use("Agg")
from matplotlib import pyplot as plt


FROZEN = EVIDENCE / "frozen.json"
METRICS = ("precision@5", "recall@5", "nDCG@10", "coverage@5", "novelty@5")
REPEATS = 1000
OUT_OF_DOMAIN = (
    "Де знайти рецепт шоколадного торта?",
    "Який розклад сеансів у кінотеатрі?",
    "Як навчити папугу повторювати слова?",
    "Порадьте маршрути для мандрівки Ісландією",
)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def dcg(gains):
    return sum((2**gain - 1) / math.log2(i + 2) for i, gain in enumerate(gains))


def metrics(ranking, relevant, eligible, popularity):
    top = ranking[:5]
    hits = len(set(top) & relevant.keys())
    odds_base = sum(popularity[doc_id] + 1 for doc_id in eligible)
    novelty = sum(math.log2(odds_base / (popularity[doc_id] + 1)) for doc_id in top)
    ideal = dcg(sorted(relevant.values(), reverse=True)[:10])
    return [
        hits / 5, hits / len(relevant) if relevant else 0,
        dcg([relevant.get(doc_id, 0) for doc_id in ranking[:10]]) / ideal if ideal else 0,
        novelty / len(top) if top else 0,
    ]


def artifacts(catalog, develop):
    paths = [DATA / "catalog.json", HUB / "corpus.jsonl", HUB / "nodes.csv"]
    paths += [Path("data/kb") / f"{doc_id}.md" for doc_id in catalog.documents]
    hashes = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(paths)}
    hashes["development_sessions"] = hashlib.sha256(
        json.dumps(develop, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    return hashes


def prepare(ranker, row):
    return ranker.candidates(
        row["query"], row["topic"], row["user"], row["role"], date.fromisoformat(row["time"]),
    )


def freeze(catalog, train, validation, previous_policy=None):
    ranker = Ranker(catalog, train)
    prepared = [(row, prepare(ranker, row)) for row in validation]
    scores = {}
    for name, weight, k in [
        *((name, None, None) for name in CONFIGURATIONS[:-1]),
        *(("hybrid", weight, k) for weight, k in product((.25, .5, .75), (10, 60))),
    ]:
        values = []
        for row, result in prepared:
            ranking = fusion(result["graph"], result["dense"], weight, k) if name == "hybrid" else result[name]
            values.append(metrics(ranking, row["relevant"], result["eligible"], ranker.popularity)[2])
        key = f"hybrid:{weight}:{k}" if name == "hybrid" else name
        scores[key] = float(np.mean(values))
    best_hybrid = max((key for key in scores if key.startswith("hybrid:")), key=scores.get)
    _, weight, k = best_hybrid.split(":")
    known = [result["similarity"] for _, result in prepared]
    outside = [ranker.candidates(query, None, None, "public", VALIDATION)["similarity"]
               for query in OUT_OF_DOMAIN]
    thresholds = sorted(set(known + outside))
    thresholds = [(a + b) / 2 for a, b in zip(thresholds, thresholds[1:])]
    cutoff = max(thresholds, key=lambda value: (
        sum(score >= value for score in known) / len(known)
        + sum(score < value for score in outside) / len(outside),
        value,
    ))
    frozen = {
        "seed": SEED, "model": MODEL, "revision": REVISION,
        "validation_from": VALIDATION.isoformat(), "test_from": TEST.isoformat(),
        "validation_ndcg": scores, "deployment": max(scores, key=scores.get).split(":")[0],
        "graph_weight": float(weight), "rrf_k": int(k), "query_only_threshold": cutoff,
        "validation_max_similarity": [min(known), max(known)],
        "out_of_domain_validation": dict(zip(OUT_OF_DOMAIN, outside)),
        "hashes": artifacts(catalog, train + validation),
    }
    if previous_policy is not None:
        for key in ("deployment", "graph_weight", "rrf_k", "query_only_threshold"):
            frozen[key] = previous_policy[key]
        frozen["policy_origin_catalog_sha256"] = previous_policy.get(
            "policy_origin_catalog_sha256", previous_policy["hashes"][str(DATA / "catalog.json")],
        )
    write_json(FROZEN, frozen)
    return frozen


def summaries(rows, popularity):
    users = defaultdict(list)
    for i, row in enumerate(rows):
        users[row["user"]].append(i)
    rng = np.random.default_rng(SEED)
    groups = list(users.values())
    repeats = [np.concatenate([groups[i] for i in draw])
               for draw in rng.integers(0, len(groups), (REPEATS, len(groups)))]
    eligible = set().union(*(row["eligible"] for row in rows))
    summaries, bootstrap = {}, {}
    for name in CONFIGURATIONS:
        values = np.asarray([
            metrics(row["rankings"][name], row["relevant"], row["eligible"], popularity)
            for row in rows
        ])
        issued = [set(row["rankings"][name][:5]) for row in rows]

        def aggregate(indexes):
            averaged = values[indexes].mean(axis=0).tolist()
            coverage = len(set().union(*(issued[i] for i in indexes))) / len(eligible)
            return averaged[:3] + [coverage, averaged[3]]

        point = aggregate(list(range(len(rows))))
        draws = np.asarray([aggregate(indexes) for indexes in repeats])
        bootstrap[name] = draws
        low, high = np.percentile(draws, [2.5, 97.5], axis=0)
        summaries[name] = {
            key: {"value": value, "ci95": [float(a), float(b)]}
            for key, value, a, b in zip(METRICS, point, low, high)
        }
    paired = {
        name: np.percentile(bootstrap[name][:, 2] - bootstrap["popularity"][:, 2], (2.5, 97.5)).tolist()
        for name in CONFIGURATIONS[1:]
    }
    return {"sessions": len(rows), "eligible_documents": len(eligible), "rankers": summaries,
            "ndcg_delta_vs_popularity_ci95": paired}


def plot(result):
    fig, axes = plt.subplots(2, 3, figsize=(7, 4.4), layout="constrained")
    for ax, key in zip(axes.flat, METRICS):
        values = [result[name][key] for name in CONFIGURATIONS]
        means = [value["value"] for value in values]
        bounds = np.asarray([value["ci95"] for value in values])
        lower = np.maximum(0, np.array(means) - bounds[:, 0])
        upper = np.maximum(0, bounds[:, 1] - means)
        ax.bar(CONFIGURATIONS, means, yerr=[lower, upper], color="#176d81", capsize=3)
        ax.tick_params(axis="x", labelrotation=25, labelsize=8)
        ax.set_title(key)
        ax.set_ylim(0, 1.1 if key != "novelty@5" else max(upper + means) * 1.12)
    axes.flat[-1].set_axis_off()
    fig.savefig(EVIDENCE / "metrics.png", dpi=170)
    plt.close(fig)


def score(catalog, train, validation, held_out, frozen):
    if artifacts(catalog, train + validation) != frozen["hashes"]:
        raise ValueError("Development data or evidence changed after freeze")
    ranker = Ranker(catalog, train + validation)
    cohorts = defaultdict(list)
    cold_ids = {doc_id for doc_id, doc in catalog.documents.items() if doc.available == TEST}
    assert not cold_ids.intersection(ranker.popularity)
    for row in held_out:
        result = prepare(ranker, row)
        rankings = {name: result[name][:10] for name in CONFIGURATIONS[:-1]}
        rankings["hybrid"] = fusion(
            result["graph"], result["dense"], frozen["graph_weight"], frozen["rrf_k"],
        )[:10]
        assert row["relevant"] and set(row["relevant"]) <= result["eligible"].keys()
        assert all(set(ranking) <= result["eligible"].keys() for ranking in rankings.values())
        if row["cohort"] == "new_user":
            assert row["user"] not in ranker.history
        cohorts[row["cohort"]].append({
            **row, "eligible": sorted(result["eligible"]), "rankings": rankings,
        })

    results = {name: summaries(group, ranker.popularity) for name, group in cohorts.items()}
    results["new_document"]["targets"] = sorted(cold_ids)
    results["new_document"]["target_hit@5"] = {
        name: sum(bool(set(row["rankings"][name][:5]) & cold_ids & row["relevant"].keys())
                  for row in cohorts["new_document"]) / len(cohorts["new_document"])
        for name in CONFIGURATIONS
    }
    dataset_hash = hashlib.sha256((DATA / "interactions.jsonl").read_bytes()).hexdigest()
    write_json(EVIDENCE / "metrics.json", {
        "dataset_sha256": dataset_hash, "bootstrap_repeats": REPEATS,
        "n_train": len(train), "n_validation": len(validation), "cohorts": results,
    })
    with (EVIDENCE / "rankings.jsonl").open("w", encoding="utf-8") as stream:
        for group in cohorts.values():
            for row in group:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    plot(results["warm"]["rankers"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "test"))
    parser.add_argument("--keep-policy", action="store_true",
                        help="Refresh development evidence without retuning the previous deployment policy.")
    args = parser.parse_args()
    if args.keep_policy and args.stage != "freeze":
        parser.error("--keep-policy is only valid with freeze")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    catalog = Catalog()
    rows = jsonl(DATA / "interactions.jsonl")
    train = [row for row in rows if row["time"] < VALIDATION.isoformat()]
    validation = [row for row in rows if VALIDATION.isoformat() <= row["time"] < TEST.isoformat()]
    if args.stage == "freeze":
        previous_policy = json.loads(FROZEN.read_text()) if args.keep_policy else None
        frozen = freeze(catalog, train, validation, previous_policy)
        print(f"Frozen on {len(validation)} validation sessions: {frozen['deployment']}")
    else:
        frozen = json.loads(FROZEN.read_text())
        held_out = [row for row in rows if row["time"] >= TEST.isoformat()]
        score(catalog, train, validation, held_out, frozen)
        print(f"Scored {len(held_out)} held-out sessions.")


if __name__ == "__main__":
    main()
