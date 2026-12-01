"""Use the frozen ranking policy and return graph-grounded recommendations."""

import json
from collections import Counter

from src.quality.model import jsonl
from src.reco.catalog import DATA, EVIDENCE
from src.reco.rank import Ranker, fusion


def evidence_path(catalog, doc, match):
    if match is None:
        return {"document": doc.id, "concept": catalog.concepts[doc.concepts[0]][0]}
    topic, concept = match
    return {"document": doc.id, "concept": catalog.concepts[concept][0], "topic": topic}


def paraphrases(path):
    document, concept = path["document"], path["concept"]
    subject = (
        f'Документ «{document}» описує поняття «{concept}».',
        f'Поняття «{concept}» розглянуто в документі «{document}».',
    )
    if "topic" not in path:
        return subject
    topic = path["topic"]
    return (
        f'Тема «{topic}» охоплює поняття «{concept}», яке описано в документі «{document}».',
        f'Документ «{document}» розглядає поняття «{concept}» з теми «{topic}».',
    )


class Recommender:
    def __init__(self, catalog, driver=None):
        self.catalog = catalog
        self.policy = json.loads((EVIDENCE / "frozen.json").read_text())
        train = [row for row in jsonl(DATA / "interactions.jsonl") if row["time"] < self.policy["test_from"]]
        self.ranker = Ranker(catalog, train, driver)
        audit_results = EVIDENCE / "explanations.jsonl"
        self.replay = {
            tuple(sorted(row["path"].items())): row["explanation"]
            for row in jsonl(audit_results) if row["accepted"]
        } if audit_results.exists() else {}

    def recommend(self, query, topic, role, as_of, top_k):
        result = self.ranker.candidates(query, topic, None, role, as_of)
        if query and (result["similarity"] is None
                      or result["similarity"] < self.policy["query_only_threshold"]):
            return {"status": "unknown", "items": []}
        if self.policy["deployment"] == "hybrid":
            ranking = fusion(
                result["graph"], result["dense"], self.policy["graph_weight"], self.policy["rrf_k"],
            )
        else:
            ranking = result[self.policy["deployment"]]
        if query and not topic and not result["graph"]:
            ranking = result["dense"]
        if topic and not query:
            ranking = result["graph"]

        items = []
        for doc_id in ranking[:top_k]:
            doc = result["eligible"][doc_id]
            path = evidence_path(self.catalog, doc, result["paths"].get(doc_id))
            allowed = paraphrases(path)
            replay = self.replay.get(tuple(sorted(path.items()))) if doc.sensitivity == "public" else None
            hosted = replay in allowed
            items.append({
                "id": doc.id, "title": doc.title, "source": doc.url, "path": path,
                "explanation": replay if hosted else allowed[0],
                "explanation_source": "validated_replay" if hosted else "local_template",
            })
        return {"status": "ok" if items else "unknown", "items": items}

    def sensitivity_counts(self, role, as_of):
        return dict(Counter(doc.sensitivity for doc in self.catalog.eligible(role, as_of).values()))
