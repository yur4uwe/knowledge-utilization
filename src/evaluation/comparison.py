"""
Comparative testing for Text-Only vs Text + Knowledge Graph Subgraph.
"""

from typing import Any, Final

from src.rag.pipeline import RAGPipeline

QUERIES_RELATIONSHIPS: Final[list[dict[str, str]]] = [
    {
        "id": "rel_q01",
        "query": "Які підстанції 750 кВ безпосередньо з'єднані лініями електропередачі з ПС 750 кВ Вінницька?",
        "focus": "Топологічні сусіди (Connected substations)",
    },
    {
        "id": "rel_q02",
        "query": "Які трансформатори та автотрансформатори встановлені на ПС Київська 750 кВ і яка їхня напруга?",
        "focus": "Склад обладнання підстанції (Substation assets)",
    },
    {
        "id": "rel_q03",
        "query": "Які лінії електропередачі відходять від ПС 750 кВ Західноукраїнська?",
        "focus": "Інфраструктура ліній (Outgoing lines)",
    },
    {
        "id": "rel_q04",
        "query": "Які пристрої автоматики чи захисту активуються при аварійному зниженні частоти мережі?",
        "focus": "Ланцюг подія -> реакція автоматики (Event-Action cascade)",
    },
    {
        "id": "rel_q05",
        "query": "Які споживачі або промислові навантаження живляться від ПС 330 кВ Дніпровська чи підпорядкованих ліній?",
        "focus": "Живлення споживачів (FEEDS_LOAD topology)",
    },
    {
        "id": "rel_q06",
        "query": "З якими підстанціями та лініями зв'язана Хмельницька АЕС (ХАЕС)?",
        "focus": "Видача потужності генерації (Generating unit interconnects)",
    },
    {
        "id": "rel_q07",
        "query": "Які акумуляторні накопичувачі енергії (BESS) прив'язані до енерговузлів для первинного регулювання частоти FCR?",
        "focus": "Зв'язок накопичувачів з вузлами регулювання (ACTIVATES_STORAGE)",
    },
    {
        "id": "rel_q08",
        "query": "Які пристрої захисту (диференційний, дистанційний) захищають трансформаторні агрегати ПС Київська?",
        "focus": "Відношення захисту обладнання (PROTECTS)",
    },
    {
        "id": "rel_q09",
        "query": "Через які проміжні підстанції пролягає зв'язок від ПС Західноукраїнська до ПС Київська?",
        "focus": "Шлях передачі потужності (Multi-hop path)",
    },
    {
        "id": "rel_q10",
        "query": "Які аварійні події (FaultEvent) спричиняють активацію спеціальної автоматики ЧРП / САВН?",
        "focus": "Причинно-наслідкові зв'язки аварій (Fault cascading triggers)",
    },
]


def run_comparative_benchmark(pipeline: RAGPipeline | None = None) -> list[dict[str, Any]]:
    """Runs comparative evaluation across 10 relationship queries in both modes."""
    pipe = pipeline or RAGPipeline(top_k=4)
    results: list[dict[str, Any]] = []

    for item in QUERIES_RELATIONSHIPS:
        qid = item["id"]
        q = item["query"]
        focus = item["focus"]
        print(f"Processing [{qid}]: {q[:60]}...")

        # Mode A: Text Only
        res_text = pipe.run(q, include_graph=False, user_role="admin")

        # Mode B: Text + Subgraph
        res_graph = pipe.run(q, include_graph=True, user_role="admin")

        has_graph_citations = any(
            not c.startswith("doc") for c in res_graph.get("valid_citations", [])
        )

        results.append(
            {
                "id": qid,
                "query": q,
                "focus": focus,
                "text_only": {
                    "response": res_text.get("response", ""),
                    "citations": res_text.get("citations", []),
                    "valid_citations": res_text.get("valid_citations", []),
                    "tokens": res_text.get("tokens", {}),
                    "latency_ms": res_text.get("latency_ms", 0.0),
                    "is_abstention": res_text.get("is_abstention", False),
                },
                "text_and_graph": {
                    "response": res_graph.get("response", ""),
                    "citations": res_graph.get("citations", []),
                    "valid_citations": res_graph.get("valid_citations", []),
                    "tokens": res_graph.get("tokens", {}),
                    "latency_ms": res_graph.get("latency_ms", 0.0),
                    "is_abstention": res_graph.get("is_abstention", False),
                    "graph_triples": res_graph.get("graph_triples_count", 0),
                    "has_graph_citations": has_graph_citations,
                },
            }
        )

    return results
