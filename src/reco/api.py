"""Loopback demo API for document recommendations and the frozen Hub."""

import os
from contextlib import asynccontextmanager
from secrets import compare_digest
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request
from neo4j import GraphDatabase
from pydantic import BaseModel, ConfigDict, Field

from src.agent.tools import Hub
from src.reco.catalog import AS_OF, Catalog
from src.reco.graph import import_snapshot
from src.reco.recommend import Recommender


@asynccontextmanager
async def lifespan(app):
    catalog = Catalog()
    uri = os.environ.get("LAB16_NEO4J_URI")
    driver = GraphDatabase.driver(uri) if uri else None
    try:
        app.state.graph_counts = import_snapshot(driver, catalog) if driver else None
        app.state.recommender = Recommender(catalog, driver)
        hub = Hub()
        try:
            app.state.generation = hub.olap_metric("total_generation_mwh", "total")
        finally:
            hub.db.close()
        yield
    finally:
        if driver:
            driver.close()


app = FastAPI(title="Energy System Management Hub — Lab 16", lifespan=lifespan)


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(default="", max_length=240)
    topic: str | None = Field(default=None, max_length=30)
    top_k: int = Field(default=5, ge=1, le=10)


def role_for(key):
    if key is None:
        return "public"
    for role in ("operator", "admin"):
        configured = os.getenv(f"LAB16_{role.upper()}_KEY")
        if configured and compare_digest(configured.encode(), key.encode()):
            return role
    raise HTTPException(401, "Invalid demo key")


@app.get("/health")
def health(request: Request):
    recommender = request.app.state.recommender
    driver = recommender.ranker.driver
    if driver:
        driver.verify_connectivity()
    return {
        "status": "ok",
        "as_of": AS_OF.isoformat(),
        "graph": "neo4j" if driver else "local",
        "hub_nodes_and_edges": request.app.state.graph_counts,
        "public_documents": recommender.sensitivity_counts("public", AS_OF).get("public", 0),
    }


@app.post("/recommend")
def recommend(req: RecommendationRequest, request: Request, x_api_key: Annotated[str | None, Header()] = None):
    role = role_for(x_api_key)
    recommender = request.app.state.recommender
    if req.topic is not None and req.topic not in recommender.catalog.topics:
        raise HTTPException(422, "Unknown topic")
    if not req.query and not req.topic:
        raise HTTPException(422, "Provide query or topic")
    result = recommender.recommend(req.query, req.topic, role, AS_OF, req.top_k)
    if result["status"] == "unknown":
        result["message"] = "Не знаю: у доступному каталозі немає достатньо близького джерела."
    return result


@app.get("/sources/{doc_id}")
def source(doc_id: str, request: Request, x_api_key: Annotated[str | None, Header()] = None):
    role = role_for(x_api_key)
    doc = request.app.state.recommender.catalog.eligible(role, AS_OF).get(doc_id)
    if doc is None:
        raise HTTPException(404, "Source unavailable")
    return {"id": doc.id, "title": doc.title, "source": doc.url}


@app.get("/hub/generation")
def generation(request: Request):
    return request.app.state.generation
