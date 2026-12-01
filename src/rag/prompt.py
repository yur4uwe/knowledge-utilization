"""
Prompt loading and assembly utilities for grounded RAG.
"""

import logging
from pathlib import Path
from typing import Any

from src.rag.citations import CITATION_PATTERN

logger = logging.getLogger(__name__)

DEFAULT_FALLBACK_PROMPT = (
    "Відповідайте виключно на підставі наданого контексту. "
    "Цитуйте джерела у форматі [id]. "
    "Якщо відповіді немає, відповідайте: 'Недостатньо інформації у наданому контексті для відповіді на це запитання.'"
)


def load_prompt_template(path: Path = Path("src/rag/prompts/rag_v1.md")) -> str:
    """
    Loads prompt template from disk, with fallback upon missing file or read errors.
    """
    try:
        if path.exists():
            return path.read_text(encoding="utf-8")
        logger.warning("Prompt template file not found at %s. Using default fallback.", path)
    except OSError as exc:
        logger.error("Failed to read prompt template from %s: %s. Using fallback.", path, exc)
    return DEFAULT_FALLBACK_PROMPT


def assemble_prompt(
    prompt_template: str,
    query: str,
    text_chunks: list[dict[str, Any]],
    graph_context_text: str = "",
) -> tuple[str, set[str]]:
    """
    Assembles complete RAG prompt and collects the set of allowable context IDs.
    """
    context_parts: list[str] = []
    allowed_ids: set[str] = set()

    for chunk in text_chunks:
        cid = chunk.get("id")
        if not cid:
            continue
        allowed_ids.add(cid)
        title = chunk.get("title", "")
        section = chunk.get("section", "")
        text = chunk.get("text", "").strip()
        context_parts.append(f"Джерело [{cid}] ({title} / {section}):\n{text}")

    if graph_context_text:
        context_parts.append(f"\n{graph_context_text}")
        for gid in CITATION_PATTERN.findall(graph_context_text):
            allowed_ids.add(gid)

    context_str = "\n\n".join(context_parts)

    full_prompt = (
        f"[СИСТЕМНІ ІНСТРУКЦІЇ]\n{prompt_template}\n\n"
        f"[КОНТЕКСТ]\n{context_str}\n\n"
        f"[ЗАПИТ КОРИСТУВАЧА]\n{query}\n\n"
        f"[ВІДПОВІДЬ]\n"
    )
    return full_prompt, allowed_ids
