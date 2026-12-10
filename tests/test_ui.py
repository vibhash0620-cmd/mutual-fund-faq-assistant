"""Phase 5 UI is static HTML/JS served by FastAPI when SERVE_UI is on."""

from fastapi.testclient import TestClient

from src.api.app import app
from src.config_loader import load_config

client = TestClient(app)


def test_index_serves_chat_shell() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert "Mutual Fund FAQ Assistant" in body
    assert "Facts-only. No investment advice." in body
    assert 'id="examples"' in body
    assert 'id="transcript"' in body
    assert 'id="welcome-strip"' in body
    assert 'id="char-count"' in body
    assert 'maxlength="500"' in body
    assert 'type="email"' not in body.lower()
    assert "localStorage" not in body
    assert 'name="pan"' not in body.lower()
    assert 'type="file"' not in body.lower()
    assert 'href="/styles.css"' in body
    assert 'src="/config.js"' in body
    assert 'src="/app.js"' in body


def test_static_assets_available() -> None:
    css = client.get("/styles.css")
    assert css.status_code == 200
    assert b"--accent" in css.content
    assert b"--kind-factual" in css.content
    assert b"--light-primary" in css.content
    assert b"Fraunces" in css.content
    assert b"Plus Jakarta Sans" in css.content

    config_js = client.get("/config.js")
    assert config_js.status_code == 200
    assert "apiBase" in config_js.text
    assert "APP_CONFIG" in config_js.text

    meta_json = client.get("/meta.json")
    assert meta_json.status_code == 200
    assert "example_questions" in meta_json.text
    assert "Facts-only. No investment advice." in meta_json.text

    js = client.get("/app.js")
    assert js.status_code == 200
    text = js.text
    assert "localStorage" not in text
    assert "API_BASE" in text
    assert "/meta" in text
    assert "/meta.json" in text
    assert "/chat" in text
    assert "citation_url" in text
    assert "footer" in text
    assert "kind-factual" in text
    assert "Checking curated scheme sources" in text
    assert "Unable to reach the FAQ service" in text

    # Local FastAPI also keeps the /static mount for compatibility.
    legacy_css = client.get("/static/styles.css")
    assert legacy_css.status_code == 200
    legacy_js = client.get("/static/app.js")
    assert legacy_js.status_code == 200


def test_meta_still_feeds_ui() -> None:
    response = client.get("/meta")
    assert response.status_code == 200
    payload = response.json()
    config = load_config()
    assert payload["disclaimer"] == config.policy.disclaimer
    assert payload["example_questions"] == list(config.policy.example_questions)
