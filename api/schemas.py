"""
Pydantic v2 schemas for the Hybrid RAG REST API.
"""

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=3,
        max_length=1000,
        description="The technical engineering query for the energy system RAG.",
        examples=[
            "Яка номінальна частота синхронної зони ENTSO-E та діапазон нормального стану?"
        ],
    )
    include_graph: bool = Field(
        default=False,
        description="Whether to augment the prompt context with 1-2 hop knowledge graph subgraphs.",
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Number of document chunks to retrieve and feed to the reranker.",
    )


class SourceMetadata(BaseModel):
    id: str
    title: str
    section: str
    sensitivity: str
    score: float


class AskResponse(BaseModel):
    query: str
    response: str
    user_role: str
    sources: list[SourceMetadata]
    citations: list[str]
    valid_citations: list[str]
    hallucinated_citations: list[str]
    citation_accuracy: float
    is_abstention: bool
    latency_ms: float
    tokens: dict[str, int]


class HealthResponse(BaseModel):
    status: str
    timestamp: str
    corpus_chunks_indexed: int
    neo4j_connected: bool
    neo4j_nodes: int


class SourceDetailResponse(BaseModel):
    id: str
    doc_id: str | None = None
    title: str | None = None
    section: str | None = None
    sensitivity: str
    date: str | None = None
    source_url: str | None = None
    text: str | None = None
