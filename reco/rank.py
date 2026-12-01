"""Popularity, graph paths, exact FAISS kNN and weighted RRF."""

from collections import Counter, defaultdict
from functools import lru_cache

import faiss
import numpy as np
import torch
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer
from transformers import AutoModel


MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
CONFIGURATIONS = ("popularity", "graph", "dense", "hybrid")


def fusion(graph, dense, weight, k):
    scores = defaultdict(float)
    for ranking, factor in ((graph, weight), (dense, 1 - weight)):
        for rank, doc_id in enumerate(ranking, 1):
            scores[doc_id] += factor / (k + rank)
    return sorted(scores, key=lambda doc_id: (-scores[doc_id], doc_id))


class Ranker:
    def __init__(self, catalog, train, driver=None):
        self.catalog = catalog
        self.driver = driver
        self.popularity = Counter(row["clicked"] for row in train)
        self.history = defaultdict(list)
        for row in train:
            self.history[row["user"]].append(row["clicked"])
        tokenizer_file = hf_hub_download(MODEL, "tokenizer.json", revision=REVISION, local_files_only=True)
        self.tokenizer = Tokenizer.from_file(tokenizer_file)
        self.tokenizer.enable_truncation(max_length=512)
        self.model = AutoModel.from_pretrained(MODEL, revision=REVISION, local_files_only=True).eval()

    @torch.inference_mode()
    def _encode(self, text):
        # Single sequences have no padding, so E5's masked mean is the token mean.
        tokens = torch.tensor([self.tokenizer.encode(text).ids])
        pooled = self.model(tokens).last_hidden_state.mean(dim=1)
        return torch.nn.functional.normalize(pooled).numpy()

    @lru_cache(maxsize=256)
    def _queries(self, query):
        return self._encode(f"query: {query}")

    @lru_cache(maxsize=128)
    def _document_vector(self, doc_id):
        # Encode one document only once but build the index from eligible IDs.
        text = " ".join(self.catalog.documents[doc_id].passages[:3])
        return self._encode(f"passage: {text}")[0]

    @lru_cache(maxsize=64)
    def _index(self, doc_ids):
        # Exact neighbors are inexpensive at this catalog size.
        vectors = np.stack([self._document_vector(doc_id) for doc_id in doc_ids])
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        return index

    def candidates(self, query, topic, user, role, as_of):
        eligible = self.catalog.eligible(role, as_of)
        weights = Counter({topic: 3}) if topic else Counter()
        for clicked in self.history.get(user, ()):
            if clicked not in eligible:
                continue
            for interest, concepts in self.catalog.topics.items():
                if set(concepts).intersection(eligible[clicked].concepts):
                    weights[interest] += 0.25

        paths = defaultdict(list)
        graph_scores = Counter()
        for topic_id, concept, doc_id in self.catalog.paths(weights, eligible, self.driver):
            paths[doc_id].append((topic_id, concept))
            graph_scores[doc_id] += weights[topic_id] / len(self.catalog.topics[topic_id])
        graph = sorted(graph_scores, key=lambda doc_id: (-graph_scores[doc_id], doc_id))
        strongest = {
            doc_id: min(options, key=lambda path: (-weights[path[0]], path))
            for doc_id, options in paths.items()
        }

        dense, similarity = [], None
        if query and eligible:
            doc_ids = tuple(sorted(eligible))
            scores, indexes = self._index(doc_ids).search(self._queries(query), len(doc_ids))
            ranked = sorted(
                zip(scores[0].tolist(), (doc_ids[i] for i in indexes[0])),
                key=lambda hit: (-hit[0], hit[1]),
            )
            similarity = ranked[0][0]
            dense = [doc_id for _, doc_id in ranked]

        return {
            "eligible": eligible,
            "popularity": sorted(eligible, key=lambda doc_id: (-self.popularity[doc_id], doc_id)),
            "graph": graph, "dense": dense, "paths": strongest, "similarity": similarity,
        }
