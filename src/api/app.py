"""FastAPI application: health, meta, chat, and the Phase 5 UI."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.api.chat import handle_chat
from src.config_loader import load_config
from src.ingest.index import FACTS_PATH
from src.models import ChatRequest, ChatResponse

ROOT = Path(__file__).resolve().parents[2]
UI_DIR = ROOT / "ui"

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", override=False)
except ImportError:  # pragma: no cover
    pass

app = FastAPI(title="Mutual Fund FAQ Assistant")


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


@app.get("/")
def index() -> FileResponse:
    """Single-page chat UI."""

    return FileResponse(UI_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(UI_DIR)), name="static")
