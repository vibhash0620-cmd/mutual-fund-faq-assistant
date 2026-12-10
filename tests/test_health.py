from fastapi.testclient import TestClient

from src.api.app import app

client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["facts"] in {"readable", "missing"}


def test_api_health_alias_matches_health() -> None:
    primary = client.get("/health")
    aliased = client.get("/api/health")
    assert aliased.status_code == 200
    assert aliased.json() == primary.json()


def test_api_meta_alias_matches_meta() -> None:
    primary = client.get("/meta")
    aliased = client.get("/api/meta")
    assert aliased.status_code == 200
    assert aliased.json() == primary.json()
