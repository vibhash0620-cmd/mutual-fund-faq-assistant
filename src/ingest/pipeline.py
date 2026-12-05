"""Run fetch, parse, extract, chunk, and index for the configured corpus."""

from pathlib import Path

import httpx

from src.config_loader import load_config
from src.ingest.chunk import chunk_document
from src.ingest.extract import FactSource, extract_scheme_facts
from src.ingest.fetch import MANIFEST_PATH, RAW_ROOT, FetchRecord, fetch_corpus
from src.ingest.index import (
    CHROMA_PATH,
    FACTS_PATH,
    annotate_manifest,
    upsert_chunks,
    upsert_facts,
)
from src.ingest.parse import parse_fetched
from src.models import AppConfig, ChunkRecord, FactRecord


class IngestResult:
    def __init__(
        self,
        fetches: list[FetchRecord],
        facts: list[FactRecord],
        chunks: list[ChunkRecord],
    ) -> None:
        self.fetches = fetches
        self.facts = facts
        self.chunks = chunks


def run_ingest(
    schemes: list[str] | None = None,
    *,
    config: AppConfig | None = None,
    client: httpx.Client | None = None,
    raw_root: Path | None = None,
    manifest_path: Path | None = None,
    facts_path: Path | None = None,
    chroma_path: Path | None = None,
    embedder=None,
) -> IngestResult:
    """Ingest the corpus. A failed URL is recorded and the other URLs continue."""

    config = config or load_config()
    raw_root = raw_root or RAW_ROOT
    manifest_path = manifest_path or MANIFEST_PATH
    facts_path = facts_path or FACTS_PATH
    chroma_path = chroma_path or CHROMA_PATH

    fetches = fetch_corpus(
        config,
        raw_root=raw_root,
        manifest_path=manifest_path,
        client=client,
        schemes=schemes,
    )
    sources: list[FactSource] = []
    parse_errors: dict[str, str] = {}
    for record in fetches:
        if not record.ok or not record.path:
            continue
        try:
            document = parse_fetched(record, (raw_root / record.path).read_bytes())
        except Exception as exc:
            parse_errors[record.requested_url] = f"{exc.__class__.__name__}: {exc}"
            continue
        sources.append(FactSource(document=document, fetched_at=record.fetched_at))

    parsed_urls = {str(source.document.source_url) for source in sources}
    fresh_facts = extract_scheme_facts(sources)
    stored_facts = upsert_facts(fresh_facts, facts_path, replace_urls=parsed_urls)
    # Chunk residual prose only. Facts are not embedded. Groww pages often
    # yield zero chunks after holdings/returns are stripped; AMC + process remain.
    chunks: list[ChunkRecord] = []
    for source in sources:
        scheme_facts = [
            row
            for row in fresh_facts
            if row.scheme_id == source.document.scheme_id
            and str(row.source_url) == str(source.document.source_url)
        ]
        chunks.extend(
            chunk_document(
                source.document,
                fetched_at=source.fetched_at,
                facts=scheme_facts,
            )
        )
    upsert_chunks(
        chunks,
        chroma_path=chroma_path,
        embedder=embedder,
        replace_urls=parsed_urls,
    )
    annotate_manifest(
        manifest_path,
        facts=stored_facts,
        chunks=chunks,
        parse_errors=parse_errors,
    )
    return IngestResult(fetches=fetches, facts=stored_facts, chunks=chunks)
