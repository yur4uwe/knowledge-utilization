"""
Citation extraction and validation against retrieved context identifiers.
"""

import re
from typing import Any, Final

CITATION_PATTERN: Final[re.Pattern] = re.compile(r"\[([a-zA-Z0-9_\-\.:]+)\]")


def extract_citations(text: str) -> list[str]:
    """
    Extracts all citation identifiers enclosed in square brackets.
    Preserves first-occurrence order and removes duplicates.
    """
    if not text:
        return []
    matches = CITATION_PATTERN.findall(text)
    return list(dict.fromkeys(matches))


def validate_citations(citations: list[str], allowed_ids: set[str]) -> dict[str, Any]:
    """
    Validates whether extracted citation IDs belong to the provided context IDs.
    Calculates accuracy and flags hallucinated citations.
    """
    if not citations:
        return {
            "all_citations": [],
            "valid_citations": [],
            "hallucinated_citations": [],
            "citation_accuracy": 1.0,
            "is_fully_valid": True,
        }

    valid = [c for c in citations if c in allowed_ids]
    hallucinated = [c for c in citations if c not in allowed_ids]
    accuracy = len(valid) / len(citations)

    return {
        "all_citations": citations,
        "valid_citations": valid,
        "hallucinated_citations": hallucinated,
        "citation_accuracy": accuracy,
        "is_fully_valid": len(hallucinated) == 0,
    }
