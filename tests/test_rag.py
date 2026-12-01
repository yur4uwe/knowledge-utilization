"""
Unit tests for modular RAG, Graph, and Evaluation components.
"""

from datetime import timedelta
from unittest.mock import MagicMock

import pytest

from src.api.security import SlidingWindowRateLimiter
from src.evaluation.metrics import (
    calculate_cohens_kappa,
    calculate_latency_percentiles,
    summarize_evaluation_metrics,
)
from src.graph.entity_linker import EntityLinker
from src.graph.formatter import GraphFormatter
from src.rag.citations import extract_citations, validate_citations
from src.rag.client import (
    CLIClient,
    HttpGeminiClient,
    HttpOpenAIClient,
    LLMClient,
    LLMClientProtocol,
)
from src.rag.prompt import assemble_prompt


def test_cohens_kappa_perfect_agreement():
    h = [1, 1, 0, 0, 1]
    j = [1, 1, 0, 0, 1]
    assert calculate_cohens_kappa(h, j) == 1.0


def test_cohens_kappa_partial_agreement():
    h = [1, 0, 1, 1, 0]
    j = [1, 1, 1, 0, 0]
    k = calculate_cohens_kappa(h, j)
    assert -1.0 <= k <= 1.0


def test_cohens_kappa_validation_errors():
    with pytest.raises(ValueError, match="cannot be empty"):
        calculate_cohens_kappa([], [])

    with pytest.raises(ValueError, match="Mismatched score lengths"):
        calculate_cohens_kappa([1, 0], [1])


def test_latency_percentiles():
    p50, p95 = calculate_latency_percentiles([10.0, 20.0, 30.0, 40.0, 50.0])
    assert p50 == 30.0
    assert p95 == 50.0

    p50_empty, p95_empty = calculate_latency_percentiles([])
    assert p50_empty == 0.0
    assert p95_empty == 0.0


def test_summarize_evaluation_metrics():
    summary = summarize_evaluation_metrics([], [], [])
    assert summary["total_cases"] == 0
    assert summary["faithfulness"] == 0.0

    cases = [
        {
            "category": "answerable",
            "faithfulness": 1,
            "context_recall": 1.0,
            "citation_accuracy": 1.0,
            "is_abstention": False,
        },
        {
            "category": "unanswerable",
            "faithfulness": 1,
            "context_recall": 1.0,
            "citation_accuracy": 1.0,
            "is_abstention": True,
        },
    ]
    res = summarize_evaluation_metrics(cases, [100.0, 200.0], [50, 60])
    assert res["total_cases"] == 2
    assert res["faithfulness"] == 1.0
    assert res["abstention_rate"] == 1.0


def test_citation_extraction_and_deduplication():
    text = "Based on [doc01] and [doc02] as well as [doc01], the frequency is 50 Hz [rel_3]."
    cits = extract_citations(text)
    assert cits == ["doc01", "doc02", "rel_3"]
    assert extract_citations("") == []


def test_citation_validation():
    allowed = {"doc01", "doc02", "Substation_Vinnytska"}
    eval_res = validate_citations(["doc01", "hallucinated_chunk"], allowed)
    assert eval_res["valid_citations"] == ["doc01"]
    assert eval_res["hallucinated_citations"] == ["hallucinated_chunk"]
    assert eval_res["citation_accuracy"] == 0.5
    assert not eval_res["is_fully_valid"]

    # Empty citations -> accuracy 1.0
    empty_res = validate_citations([], allowed)
    assert empty_res["citation_accuracy"] == 1.0
    assert empty_res["is_fully_valid"]


def test_entity_linker():
    nodes = {
        "Substation_Vinnytska_750kV": {"name": "ПС Вінницька 750 кВ", "type": "Substation"},
        "Transformer_T1": {"name": "Трансформатор Т-1", "type": "Transformer"},
    }
    linker = EntityLinker(nodes)
    linked = linker.link("Які лінії з'єднують ПС Вінницька?", top_k=2)
    assert "Substation_Vinnytska_750kV" in linked

    assert linker.link("", top_k=2) == []


def test_graph_formatter():
    triples = [
        {
            "source_id": "Substation_Vinnytska",
            "source_name": "ПС Вінницька",
            "source_label": "Substation",
            "rel_type": "CONNECTED_TO",
            "rel_id": "rel_01",
            "rel_props": {"voltage": "750kV"},
            "target_id": "Kyivska_Substation",
            "target_name": "ПС Київська",
            "target_label": "Substation",
        }
    ]
    formatted = GraphFormatter.linearize(triples)
    assert "[Substation_Vinnytska]" in formatted
    assert "[Kyivska_Substation]" in formatted
    assert "CONNECTED_TO" in formatted
    assert GraphFormatter.linearize([]) == ""


def test_sliding_window_rate_limiter():
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=10.0)
    key = "test_key"
    ok1, _ = limiter.is_allowed(key)
    ok2, _ = limiter.is_allowed(key)
    ok3, retry_after = limiter.is_allowed(key)

    assert ok1 is True
    assert ok2 is True
    assert ok3 is False
    assert retry_after > 0


def test_prompt_assembly():
    template = "Answer only using context [id]."
    chunks = [
        {"id": "doc01_c1", "title": "Doc 1", "section": "Sec 1", "text": "Sample content"},
    ]
    graph_text = "[Substation_A] --(:CONNECTED_TO)--> [Substation_B]"

    prompt, allowed_ids = assemble_prompt(template, "What is connected?", chunks, graph_text)
    assert "doc01_c1" in allowed_ids
    assert "Substation_A" in allowed_ids
    assert "Substation_B" in allowed_ids
    assert "[СИСТЕМНІ ІНСТРУКЦІЇ]" in prompt
    assert "[КОНТЕКСТ]" in prompt
    assert "[ЗАПИТ КОРИСТУВАЧА]" in prompt


def test_pluggable_clients_satisfy_protocol():
    openai_client = HttpOpenAIClient(api_key="test-key")
    gemini_client = HttpGeminiClient(api_key="test-key")
    cli_client = CLIClient()

    assert isinstance(openai_client, LLMClientProtocol)
    assert isinstance(gemini_client, LLMClientProtocol)
    assert isinstance(cli_client, LLMClientProtocol)


def test_llm_client_explicit_constructors():
    c_openai = LLMClient.openai(api_key="sk-123", model="gpt-4o")
    assert isinstance(c_openai, HttpOpenAIClient)
    assert c_openai.api_key == "sk-123"
    assert c_openai.model == "gpt-4o"

    c_gemini = LLMClient.gemini(api_key="gm-123", model="gemini-2.0-flash")
    assert isinstance(c_gemini, HttpGeminiClient)
    assert c_gemini.api_key == "gm-123"
    assert c_gemini.model == "gemini-2.0-flash"

    c_cli = LLMClient.cli(effort="high")
    assert isinstance(c_cli, CLIClient)
    assert c_cli.effort == "high"

    c_env = LLMClient.from_env()
    assert isinstance(c_env, LLMClientProtocol)

    # Calling LLMClient() directly must raise TypeError
    with pytest.raises(TypeError, match="LLMClient cannot be directly instantiated"):
        LLMClient()


def test_http_openai_client_mock(monkeypatch):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": "Test response [doc01]"}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }
    monkeypatch.setattr("requests.post", lambda *args, **kwargs: mock_resp)

    client = HttpOpenAIClient(api_key="test-key")
    res = client.generate("Hello", timeout=timedelta(seconds=5))

    assert res["status"] == "SUCCESS"
    assert res["response"] == "Test response [doc01]"
    assert res["input_tokens"] == 10
    assert res["output_tokens"] == 5
    assert res["total_tokens"] == 15


def test_http_gemini_client_mock(monkeypatch):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": "Gemini answer [doc02]"}]}}],
        "usageMetadata": {"promptTokenCount": 8, "candidatesTokenCount": 4},
    }
    monkeypatch.setattr("requests.post", lambda *args, **kwargs: mock_resp)

    client = HttpGeminiClient(api_key="test-key")
    res = client.generate("Hello", timeout=timedelta(seconds=5))

    assert res["status"] == "SUCCESS"
    assert res["response"] == "Gemini answer [doc02]"
    assert res["input_tokens"] == 8
    assert res["output_tokens"] == 4
    assert res["total_tokens"] == 12
