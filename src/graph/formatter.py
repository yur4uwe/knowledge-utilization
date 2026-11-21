"""
Linearization of extracted knowledge graph triples for LLM prompt context injection.
"""

from typing import Any


class GraphFormatter:
    """Formats subgraph nodes and relationships into cited textual context."""

    @staticmethod
    def linearize(triples: list[dict[str, Any]]) -> str:
        """
        Formats triples into clean text with [id] tags for reliable citation.
        """
        if not triples:
            return ""

        lines = ["Підграф зв'язків та топології онтології знань:"]
        seen_nodes: dict[str, tuple[str, str]] = {}

        for t in triples:
            seen_nodes[t["source_id"]] = (t["source_name"], t["source_label"])
            seen_nodes[t["target_id"]] = (t["target_name"], t["target_label"])

        lines.append("Сутності графа:")
        for nid, (name, lbl) in seen_nodes.items():
            lines.append(f"  - [{nid}] {name} ({lbl})")

        lines.append("Зв'язки між сутностями:")
        for i, t in enumerate(triples, 1):
            rel_label = t["rel_type"]
            props = ""
            rel_props = t.get("rel_props")
            if rel_props:
                active_props = [
                    f"{k}={v}"
                    for k, v in rel_props.items()
                    if v and k not in ("source", "confidence")
                ]
                if active_props:
                    props = f" ({', '.join(active_props)})"

            rel_id = t["rel_id"] if t.get("rel_id") else f"rel_{i}"
            lines.append(
                f"  - [{rel_id}] [{t['source_id']}] --(:{rel_label}{props})--> [{t['target_id']}]"
            )

        return "\n".join(lines)
