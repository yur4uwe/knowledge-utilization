"""Lab 16 regression checks for freshness, verification, and access."""

from datetime import timedelta

from fastapi.testclient import TestClient

from src.reco.api import app
from src.reco.catalog import AS_OF, FRESHNESS_DAYS, Catalog
from src.reco.demo import demo
from src.reco.interactions import TEST
from src.reco.recommend import paraphrases


def test_catalog_filters():
    catalog = Catalog()
    restricted = "doc04_n_minus_one_criterion"
    pending = "doc20_black_start_procedures"
    new = "doc11_bess_frequency_response"
    assert restricted not in catalog.eligible("public", AS_OF)
    assert restricted in catalog.eligible("admin", AS_OF)
    assert pending not in catalog.eligible("admin", AS_OF)
    assert new not in catalog.eligible("public", TEST - timedelta(days=1))
    assert new in catalog.eligible("public", TEST)
    last_fresh_day = catalog.documents[restricted].date + timedelta(days=FRESHNESS_DAYS)
    assert restricted in catalog.eligible("admin", last_fresh_day)
    assert restricted not in catalog.eligible("admin", last_fresh_day + timedelta(days=1))


def test_reviewed_concepts():
    catalog = Catalog()
    public = catalog.eligible("public", AS_OF)
    assert catalog.concepts["Interconnector"][1] is None
    assert ("network", "Interconnector", "doc15_hvdc_interconnectors") in catalog.paths(
        ["network"], public,
    )
    assert public["doc05_substation_topologies"].concepts == ("TransmissionSubstation",)


def test_demo_and_authorization(monkeypatch):
    monkeypatch.delenv("LAB16_NEO4J_URI", raising=False)
    monkeypatch.setenv("LAB16_ADMIN_KEY", "test-fixture")
    with TestClient(app) as client:
        def send(method, path, payload):
            result = client.request(method, path, json=payload)
            return result.status_code, result.json()

        cases = list(demo(send))
        for _, _, result in cases[:2]:
            for item in result["items"]:
                assert item["explanation"] in paraphrases(item["path"])
        assert any(item["explanation_source"] == "validated_replay"
                   for _, _, result in cases[:2] for item in result["items"])
        admin_headers = {"X-API-Key": "test-fixture"}
        assert client.get("/sources/doc04_n_minus_one_criterion", headers=admin_headers).status_code == 200
        assert client.get("/sources/doc20_black_start_procedures", headers=admin_headers).status_code == 404
        assert client.get("/sources/doc04_n_minus_one_criterion", headers={"X-API-Key": "fake"}).status_code == 401
