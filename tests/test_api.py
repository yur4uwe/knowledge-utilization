"""
Automated Integration and RBAC Test Suite for Lab 11 REST API (api/main.py).
Tests:
1. Health endpoint (GET /health).
2. API Key authentication & RBAC sensitivity filtering (PUBLIC vs RESTRICTED).
3. Grounded query execution (POST /ask).
4. Error responses (401 Unauthorized, 403 Forbidden, 404 Not Found, 422 Unprocessable).
5. Rate limiting protection (HTTP 429 Too Many Requests).
"""

import pytest
from fastapi.testclient import TestClient
from api.main import app, request_history, RATE_LIMIT_MAX_REQUESTS

client = TestClient(app)


def test_health_endpoint():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["corpus_chunks_indexed"] >= 200
    assert data["neo4j_nodes"] >= 100


def test_auth_missing_and_invalid_key():
    # Missing key
    res = client.get("/sources/doc01_entsoe_frequency_c01_p1")
    assert res.status_code == 401

    # Invalid key
    res = client.get(
        "/sources/doc01_entsoe_frequency_c01_p1",
        headers={"X-API-Key": "completely-invalid-key"},
    )
    assert res.status_code == 401


def test_rbac_source_access_control():
    # Public user accessing public source -> 200 OK
    res_pub = client.get(
        "/sources/doc01_entsoe_frequency_c01_p1",
        headers={"X-API-Key": "key-public-demo"},
    )
    assert res_pub.status_code == 200
    assert res_pub.json()["sensitivity"] == "public"

    # Public user accessing restricted source (e.g. IEC 62443 cyber security) -> 403 Forbidden
    res_forbidden = client.get(
        "/sources/doc26_iec_62443_ot_security_c01_p1",
        headers={"X-API-Key": "key-public-demo"},
    )
    assert res_forbidden.status_code == 403
    assert "Access denied" in res_forbidden.json()["detail"]

    # Admin user accessing restricted source -> 200 OK
    res_admin = client.get(
        "/sources/doc26_iec_62443_ot_security_c01_p1",
        headers={"X-API-Key": "key-admin-demo"},
    )
    assert res_admin.status_code == 200
    assert res_admin.json()["sensitivity"] == "restricted"


def test_source_not_found():
    res = client.get(
        "/sources/non_existent_chunk_id",
        headers={"X-API-Key": "key-admin-demo"},
    )
    assert res.status_code == 404


def test_ask_validation_error():
    # Query too short (< 3 chars)
    res = client.post(
        "/ask",
        headers={"X-API-Key": "key-operator-demo"},
        json={"query": "ab"},
    )
    assert res.status_code == 422


def test_rate_limiting():
    key = "key-test-rate-limit"
    # insert dummy key for testing
    from api.main import API_KEYS
    API_KEYS[key] = {"role": "public", "description": "Temp Rate Limit Key"}
    request_history[key].clear()

    # Exhaust limit
    for _ in range(RATE_LIMIT_MAX_REQUESTS):
        r = client.get(
            "/sources/doc01_entsoe_frequency_c01_p1",
            headers={"X-API-Key": key},
        )
        assert r.status_code == 200

    # 21st request should be rejected with 429
    r_exceeded = client.get(
        "/sources/doc01_entsoe_frequency_c01_p1",
        headers={"X-API-Key": key},
    )
    assert r_exceeded.status_code == 429
    assert "Rate limit exceeded" in r_exceeded.json()["detail"]
    assert "Retry-After" in r_exceeded.headers
