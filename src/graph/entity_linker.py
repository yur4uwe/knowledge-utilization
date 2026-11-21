"""
Entity linking from unstructured text query to knowledge graph node identifiers.
"""

import re
from typing import Any, Final

SCORE_WEIGHTS: Final[dict[str, int]] = {
    "id_exact": 10,
    "name_exact": 8,
    "token_overlap_unit": 2,
}
MIN_TOKEN_LENGTH: Final[int] = 4


class EntityLinker:
    """Links query phrases to knowledge graph node entities."""

    def __init__(self, nodes: dict[str, dict[str, Any]]):
        self.nodes = nodes

    def link(self, query: str, top_k: int = 3) -> list[str]:
        """
        Calculates relevance scores for each graph entity against query string.
        Returns top_k matching entity identifiers.
        """
        if not query or not self.nodes:
            return []

        q_lower = query.lower()
        matched: list[tuple[str, int]] = []

        for nid, node in self.nodes.items():
            name = (node.get("name") or "").lower()
            score = 0

            # Dictionary-based scoring dispatch
            if nid.lower() in q_lower:
                score += SCORE_WEIGHTS["id_exact"]

            if name and name in q_lower:
                score += SCORE_WEIGHTS["name_exact"]
            elif name:
                tokens = [t for t in re.findall(r"\w+", name) if len(t) >= MIN_TOKEN_LENGTH]
                overlap = sum(1 for t in tokens if t in q_lower)
                score += overlap * SCORE_WEIGHTS["token_overlap_unit"]

            if score > 0:
                matched.append((nid, score))

        matched.sort(key=lambda x: x[1], reverse=True)
        return [nid for nid, _ in matched[:top_k]]
