"""CORS allowlist for the split Vercel + Railway deploy."""

from fastapi.testclient import TestClient

from src.api.app import app

client = TestClient(app)


def test_cors_preflight_allows_configured_origin() -> None:
    response = client.options(
        "/meta",
        headers={
            "Origin": "http://127.0.0.1:8000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://127.0.0.1:8000"
    allow_methods = response.headers.get("access-control-allow-methods", "")
    assert "GET" in allow_methods
    assert "POST" in allow_methods


def test_cors_headers_on_get_meta() -> None:
    response = client.get("/meta", headers={"Origin": "http://localhost:8000"})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:8000"
