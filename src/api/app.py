"""FastAPI application: health, meta, chat, and optional local UI."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.api.chat import handle_chat
from src.config_loader import load_config
from src.ingest.index import FACTS_PATH
from src.models import ChatRequest, ChatResponse

ROOT = Path(__file__).resolve().parents[2]
UI_DIR = ROOT / "ui"

DEFAULT_CORS_ORIGINS = (
    "http://127.0.0.1:8000,"
    "http://localhost:8000,"
    "http://127.0.0.1:5500,"
    "http://localhost:5500,"
    "https://mutual-fund-faq-assistant-ui.vercel.app"
)

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", override=False)
except ImportError:  # pragma: no cover
    pass


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


app = FastAPI(title="Mutual Fund FAQ Assistant")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.get("/health")
def health() -> dict[str, str]:
    """Process up; facts file must be readable when present on disk."""

    if FACTS_PATH.is_file():
        FACTS_PATH.read_text(encoding="utf-8")
        return {"status": "ok", "facts": "readable"}
    return {"status": "ok", "facts": "missing"}


@app.get("/meta")
def meta() -> dict:
    """Public UI bootstrap. No secrets."""

    config = load_config()
    return {
        "disclaimer": config.policy.disclaimer,
        "example_questions": list(config.policy.example_questions),
        "schemes": [
            {"scheme_id": scheme.scheme_id, "display_name": scheme.display_name}
            for scheme in config.schemes
        ],
    }


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Policy → retrieve → generate → validate. No query logging."""

    return handle_chat(request.message)


@app.get("/api/health")
def api_health() -> dict[str, str]:
    """Alias for hosts that prefix routes with /api."""

    return health()


@app.get("/api/meta")
def api_meta() -> dict:
    """Alias for hosts that prefix routes with /api."""

    return meta()


@app.post("/api/chat", response_model=ChatResponse)
def api_chat(request: ChatRequest) -> ChatResponse:
    """Alias for hosts that prefix routes with /api."""

    return handle_chat(request.message)


# Local uvicorn serves the SPA; Render sets SERVE_UI=0 for an API-only process.
if _env_flag("SERVE_UI", default=True):

    @app.get("/")
    def index() -> FileResponse:
        """Single-page chat UI."""

        return FileResponse(UI_DIR / "index.html")

    @app.get("/styles.css")
    def styles_css() -> FileResponse:
        return FileResponse(UI_DIR / "styles.css")

    @app.get("/app.js")
    def app_js() -> FileResponse:
        return FileResponse(UI_DIR / "app.js")

    @app.get("/config.js")
    def config_js() -> FileResponse:
        return FileResponse(UI_DIR / "config.js")

    @app.get("/meta.json")
    def meta_json() -> FileResponse:
        return FileResponse(UI_DIR / "meta.json")

    # Keep /static/* for older bookmarks and local relative paths.
    app.mount("/static", StaticFiles(directory=str(UI_DIR)), name="static")
