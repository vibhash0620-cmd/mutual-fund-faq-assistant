"""Structured-fact lookup, then scheme-filtered vector search.

Facts are never embedded. Chroma holds residual prose only. Query vectors use
the same MiniLM helper as ingest (`embed_texts`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import chromadb

from src.config_loader import load_config
from src.ingest.index import (
    CHROMA_PATH,
    COLLECTION_NAME,
    Embedder,
    embed_texts,
    read_facts,
)
from src.models import AppConfig, FactField, FactRecord, ProcessPage

DEFAULT_K = 3


@dataclass(frozen=True)
class ChunkHit:
    chunk_id: str
    text: str
    source_url: str
    source_date: date
    scheme_id: str | None
    similarity: float
    topic: str


@dataclass(frozen=True)
class Evidence:
    """Exactly one of fact or chunk is set."""

    fact: FactRecord | None = None
    chunk: ChunkHit | None = None
    process_page: ProcessPage | None = None

    def __post_init__(self) -> None:
        filled = sum(
            value is not None for value in (self.fact, self.chunk, self.process_page)
        )
        if filled != 1:
            raise ValueError("Evidence must hold exactly one of fact, chunk, or process_page")


def lookup_fact(
    scheme_id: str,
    field: FactField,
    *,
    facts: list[FactRecord] | None = None,
    facts_path: Path | None = None,
    min_confidence: float | None = None,
    config: AppConfig | None = None,
) -> FactRecord | None:
    """Return the preferred fact row for (scheme_id, field), or None."""

    config = config or load_config()
    threshold = (
        config.policy.thresholds.fact_confidence
        if min_confidence is None
        else min_confidence
    )
    rows = facts if facts is not None else read_facts(facts_path) if facts_path else read_facts()
    matches = [
        row
        for row in rows
        if row.scheme_id == scheme_id
        and row.field == field
        and row.confidence >= threshold
    ]
    if not matches:
        return None
    return _prefer_official(matches)


def search_chunks(
    query: str,
    *,
    scheme_id: str | None = None,
    topic: str | None = None,
    k: int = DEFAULT_K,
    min_similarity: float | None = None,
    chroma_path: Path | None = None,
    embedder: Embedder | None = None,
    config: AppConfig | None = None,
) -> ChunkHit | None:
    """Embed the query and return the single best chunk above the similarity floor."""

    config = config or load_config()
    floor = (
        config.policy.thresholds.chunk_similarity
        if min_similarity is None
        else min_similarity
    )
    where = _where_filter(scheme_id=scheme_id, topic=topic)
    vectors = embed_texts([query], embedder=embedder)
    if not vectors:
        return None

    collection = _open_collection(chroma_path or CHROMA_PATH)
    if collection.count() == 0:
        return None

    kwargs: dict[str, Any] = {
        "query_embeddings": vectors,
        "n_results": max(1, k),
        "include": ["documents", "metadatas", "distances"],
    }
    if where:
        kwargs["where"] = where

    try:
        result = collection.query(**kwargs)
    except Exception:
        return None

    ids = (result.get("ids") or [[]])[0]
    docs = (result.get("documents") or [[]])[0]
    metas = (result.get("metadatas") or [[]])[0]
    dists = (result.get("distances") or [[]])[0]
    if not ids:
        return None

    best: ChunkHit | None = None
    for chunk_id, doc, meta, dist in zip(ids, docs, metas, dists):
        similarity = 1.0 - float(dist)
        if similarity < floor:
            continue
        meta = meta or {}
        hit = ChunkHit(
            chunk_id=str(chunk_id),
            text=(doc or "").strip(),
            source_url=str(meta.get("source_url") or ""),
            source_date=_parse_date(meta.get("source_date")),
            scheme_id=(meta.get("scheme_id") or None) or None,
            similarity=similarity,
            topic=str(meta.get("topic") or ""),
        )
        if not hit.text or not hit.source_url:
            continue
        if best is None or hit.similarity > best.similarity:
            best = hit
    return best


def match_process_page(message: str, config: AppConfig | None = None) -> ProcessPage | None:
    """Map clear process questions to catalog URLs (no embedding)."""

    config = config or load_config()
    text = " ".join((message or "").lower().split())
    if not text:
        return None

    by_topic = {page.topic: page for page in config.policy.process_pages}
    if "capital gain" in text:
        return by_topic.get("capital_gains")
    if (
        "account statement" in text
        or "consolidated account" in text
        or "consolidated statement" in text
        or ("download" in text and "statement" in text and "capital" not in text)
    ):
        return by_topic.get("account_statement")
    return None


def retrieve(
    *,
    message: str,
    intent: str,
    scheme_id: str | None,
    field: FactField | None,
    config: AppConfig | None = None,
    facts: list[FactRecord] | None = None,
    facts_path: Path | None = None,
    chroma_path: Path | None = None,
    embedder: Embedder | None = None,
) -> Evidence | None:
    """Hybrid entry: facts first, then filtered vector search / process catalog."""

    config = config or load_config()

    if intent == "process":
        page = match_process_page(message, config)
        if page is not None:
            return Evidence(process_page=page)
        hit = search_chunks(
            message,
            topic="process",
            scheme_id=None,
            chroma_path=chroma_path,
            embedder=embedder,
            config=config,
        )
        return Evidence(chunk=hit) if hit else None

    if field is not None:
        if scheme_id is None:
            return None
        fact = lookup_fact(
            scheme_id,
            field,
            facts=facts,
            facts_path=facts_path,
            config=config,
        )
        if fact is not None:
            return Evidence(fact=fact)
        hit = search_chunks(
            message,
            scheme_id=scheme_id,
            chroma_path=chroma_path,
            embedder=embedder,
            config=config,
        )
        return Evidence(chunk=hit) if hit else None

    # Scheme residual / how-to without a structured field.
    if scheme_id is None:
        return None
    hit = search_chunks(
        message,
        scheme_id=scheme_id,
        chroma_path=chroma_path,
        embedder=embedder,
        config=config,
    )
    return Evidence(chunk=hit) if hit else None


def _prefer_official(rows: list[FactRecord]) -> FactRecord:
    def sort_key(row: FactRecord) -> tuple:
        host = str(row.source_url).lower()
        is_groww = 1 if "groww.in" in host else 0
        return (is_groww, -row.source_date.toordinal(), -row.confidence)

    return sorted(rows, key=sort_key)[0]


def _where_filter(*, scheme_id: str | None, topic: str | None) -> dict[str, Any] | None:
    clauses: list[dict[str, Any]] = []
    if scheme_id:
        clauses.append({"scheme_id": scheme_id})
    if topic:
        clauses.append({"topic": topic})
    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _open_collection(chroma_path: Path):
    client = chromadb.PersistentClient(path=str(chroma_path))
    return client.get_or_create_collection(name=COLLECTION_NAME, embedding_function=None)


def _parse_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if not text:
        return date.today()
    # Chroma may store ISO datetime; take the date part.
    return date.fromisoformat(text[:10])
