"""End-to-end /chat coverage with fakes for LLM and embeddings."""

from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import chromadb
from fastapi.testclient import TestClient

from src.api.app import app
from src.api.chat import handle_chat
from src.config_loader import load_config
from src.generate.llm import LLMClient, LLMError
from src.ingest.index import COLLECTION_NAME, FACTS_PATH
from src.models import FactField, FactRecord
from src.retrieve.hybrid import retrieve

client = TestClient(app)


class RaisingLLM(LLMClient):
    def complete_json(self, *, system: str, user: str, max_tokens: int | None = None) -> dict:
        raise LLMError("forced failure")


def _fact_rows() -> list[FactRecord]:
    config = load_config()
    large = next(s for s in config.schemes if s.scheme_id == "hdfc-large-cap-direct-growth")
    return [
        FactRecord(
            scheme_id=large.scheme_id,
            field=FactField.expense_ratio,
            value_text="0.98%",
            value_num=0.98,
            unit="%",
            source_url=str(large.factsheet_url),
            source_date=date(2026, 10, 31),
            fetched_at=datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc),
            confidence=1.0,
        )
    ]


def test_health_and_meta() -> None:
    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["facts"] in {"readable", "missing"}

    meta = client.get("/meta")
    assert meta.status_code == 200
    payload = meta.json()
    assert payload["disclaimer"] == load_config().policy.disclaimer
    assert len(payload["example_questions"]) == 3
    assert len(payload["schemes"]) == 5


def test_factual_from_fact_store_skips_llm(tmp_path: Path) -> None:
    response = handle_chat(
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        llm=RaisingLLM(),
        use_env_llm=False,
        facts=_fact_rows(),
        chroma_path=tmp_path / "chroma",
        embedder=lambda texts: [[1.0, 0.0, 0.0] for _ in texts],
    )
    assert response.kind.value == "factual"
    assert "0.98%" in response.sentences[0]
    assert response.footer == "Last updated from sources: 2026-10-31"
    assert "hdfcfund.com" in str(response.citation_url)


def test_residual_how_to_uses_vector(tmp_path: Path) -> None:
    config = load_config()
    chroma_path = tmp_path / "chroma"
    scheme_id = "hdfc-small-cap-direct-growth"
    collection = chromadb.PersistentClient(path=str(chroma_path)).get_or_create_collection(
        name=COLLECTION_NAME, embedding_function=None
    )
    collection.upsert(
        ids=["small-how"],
        documents=[
            "How to start investing in HDFC Small Cap Fund? Investors can start investing "
            "through the AMC website or authorized distributors."
        ],
        embeddings=[[1.0, 0.0, 0.0]],
        metadatas=[
            {
                "chunk_id": "small-how",
                "scheme_id": scheme_id,
                "topic": "general",
                "source_url": "https://www.hdfcfund.com/explore/mutual-funds/hdfc-small-cap-fund/direct",
                "source_date": "2026-10-31",
                "fetched_at": "2026-12-04T00:00:00+00:00",
            }
        ],
    )
    response = handle_chat(
        "How do I start investing in HDFC Small Cap Fund?",
        llm=RaisingLLM(),
        use_env_llm=False,
        facts=[],
        chroma_path=chroma_path,
        embedder=lambda texts: [[1.0, 0.0, 0.0] for _ in texts],
    )
    assert response.kind.value == "factual"
    assert "Small Cap" in " ".join(response.sentences) or "investing" in " ".join(response.sentences).lower()
    assert "hdfcfund.com" in str(response.citation_url)
    scheme = next(s for s in config.schemes if s.scheme_id == scheme_id)
    assert scheme.display_name.split()[1]  # sanity


def test_refusal_skips_retriever() -> None:
    spy = MagicMock(wraps=retrieve)
    response = handle_chat(
        "Should I invest in HDFC Mid Cap?",
        use_env_llm=False,
        llm=None,
        retriever=spy,
    )
    assert response.kind.value == "refusal"
    spy.assert_not_called()


def test_performance_skips_retriever() -> None:
    spy = MagicMock(wraps=retrieve)
    response = handle_chat(
        "What is the 1 year return of HDFC Large Cap?",
        use_env_llm=False,
        llm=None,
        retriever=spy,
    )
    assert response.kind.value == "performance"
    spy.assert_not_called()


def test_pii_skips_retriever() -> None:
    spy = MagicMock(wraps=retrieve)
    response = handle_chat(
        "My PAN is ABCDE1234F what is the expense ratio?",
        use_env_llm=False,
        llm=None,
        retriever=spy,
    )
    assert response.kind.value == "pii"
    spy.assert_not_called()


def test_process_catalog_without_llm() -> None:
    response = handle_chat(
        "How do I download a capital gains statement?",
        use_env_llm=False,
        llm=RaisingLLM(),
    )
    assert response.kind.value == "process"
    assert "capital" in str(response.citation_url).lower() or "statement" in " ".join(response.sentences).lower()


def test_chat_http_factual_uses_live_facts_when_present() -> None:
    if not FACTS_PATH.is_file():
        return
    response = client.post(
        "/chat",
        json={"message": "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["kind"] == "factual"
    assert "0.98" in payload["sentences"][0]
