"""Fact lookup and scheme-filtered vector search."""

from datetime import date, datetime, timezone
from pathlib import Path

import chromadb

from src.config_loader import load_config
from src.ingest.index import COLLECTION_NAME
from src.models import FactField, FactRecord
from src.retrieve.hybrid import lookup_fact, retrieve, search_chunks


def _fact(
    scheme_id: str,
    field: FactField,
    value: str,
    url: str,
    *,
    confidence: float = 1.0,
) -> FactRecord:
    return FactRecord(
        scheme_id=scheme_id,
        field=field,
        value_text=value,
        value_num=None,
        unit=None,
        source_url=url,
        source_date=date(2026, 10, 31),
        fetched_at=datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc),
        confidence=confidence,
    )


def test_lookup_prefers_official_and_filters_scheme(tmp_path: Path) -> None:
    config = load_config()
    mid = next(s for s in config.schemes if s.scheme_id == "hdfc-mid-cap-direct-growth")
    small = next(s for s in config.schemes if s.scheme_id == "hdfc-small-cap-direct-growth")
    facts = [
        _fact(mid.scheme_id, FactField.expense_ratio, "0.73%", str(mid.groww_url)),
        _fact(mid.scheme_id, FactField.expense_ratio, "0.73", str(mid.factsheet_url)),
        _fact(small.scheme_id, FactField.expense_ratio, "0.79%", str(small.groww_url)),
    ]
    found = lookup_fact(mid.scheme_id, FactField.expense_ratio, facts=facts, config=config)
    assert found is not None
    assert found.scheme_id == mid.scheme_id
    assert "hdfcfund.com" in str(found.source_url)
    assert found.value_text == "0.73"

    # Mid-cap query must not return the small-cap expense ratio.
    evidence = retrieve(
        message="expense ratio of hdfc mid cap",
        intent="factual",
        scheme_id=mid.scheme_id,
        field=FactField.expense_ratio,
        facts=facts,
        config=config,
        chroma_path=tmp_path / "empty-chroma",
        embedder=lambda texts: [[0.0, 1.0, 0.0] for _ in texts],
    )
    assert evidence is not None
    assert evidence.fact is not None
    assert evidence.fact.scheme_id == mid.scheme_id
    assert evidence.fact.value_text == "0.73"


def test_vector_search_scheme_filter_and_similarity_floor(tmp_path: Path) -> None:
    config = load_config()
    chroma_path = tmp_path / "chroma"
    client = chromadb.PersistentClient(path=str(chroma_path))
    collection = client.get_or_create_collection(name=COLLECTION_NAME, embedding_function=None)

    mid_id = "hdfc-mid-cap-direct-growth"
    small_id = "hdfc-small-cap-direct-growth"
    collection.upsert(
        ids=["mid-chunk", "small-chunk"],
        documents=[
            "How to invest in HDFC Mid Cap Fund offline or electronically.",
            "How to start investing in HDFC Small Cap Fund through the official channel.",
        ],
        embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        metadatas=[
            {
                "chunk_id": "mid-chunk",
                "scheme_id": mid_id,
                "topic": "general",
                "source_url": "https://www.hdfcfund.com/mid",
                "source_date": "2026-10-31",
                "fetched_at": "2026-12-04T00:00:00+00:00",
            },
            {
                "chunk_id": "small-chunk",
                "scheme_id": small_id,
                "topic": "general",
                "source_url": "https://www.hdfcfund.com/small",
                "source_date": "2026-10-31",
                "fetched_at": "2026-12-04T00:00:00+00:00",
            },
        ],
    )

    def embedder(texts: list[str]) -> list[list[float]]:
        # Query aligns with the mid-cap vector.
        return [[1.0, 0.0, 0.0] for _ in texts]

    hit = search_chunks(
        "How to invest in HDFC Mid Cap Fund?",
        scheme_id=mid_id,
        chroma_path=chroma_path,
        embedder=embedder,
        config=config,
    )
    assert hit is not None
    assert hit.scheme_id == mid_id
    assert hit.similarity == 1.0  # distance 0 → similarity 1
    assert "Mid Cap" in hit.text

    # Orthogonal query stays below the 0.55 floor (cosine distance ≈ 1 → sim 0).
    def bad_embedder(texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 1.0] for _ in texts]

    missed = search_chunks(
        "unrelated",
        scheme_id=mid_id,
        chroma_path=chroma_path,
        embedder=bad_embedder,
        config=config,
    )
    assert missed is None


def test_unknown_field_does_not_invent_from_other_scheme_facts(tmp_path: Path) -> None:
    config = load_config()
    mid = next(s for s in config.schemes if s.scheme_id == "hdfc-mid-cap-direct-growth")
    facts = [
        _fact(mid.scheme_id, FactField.expense_ratio, "0.73%", str(mid.groww_url)),
    ]
    evidence = retrieve(
        message="What is the ELSS lock-in for HDFC Mid Cap?",
        intent="factual",
        scheme_id=mid.scheme_id,
        field=FactField.elss_lockin,
        facts=facts,
        config=config,
        chroma_path=tmp_path / "empty-chroma",
        embedder=lambda texts: [[0.0, 1.0, 0.0] for _ in texts],
    )
    assert evidence is None
