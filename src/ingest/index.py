"""Write facts, chunk embeddings, and manifest counts.

Facts are keyed by (scheme_id, field, source_url). A second write updates
that citation. Facts are not embedded. Cleaned residual chunks are embedded
with all-MiniLM-L6-v2 and upserted into the local Chroma collection.
"""

from collections import Counter
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import chromadb

from src.ingest.fetch import DATA_DIR, MANIFEST_PATH, _read_manifest, _write_manifest
from src.models import ChunkRecord, FactRecord

FACTS_PATH = DATA_DIR / "processed" / "facts.jsonl"
CHROMA_PATH = DATA_DIR / "chroma"
COLLECTION_NAME = "chunks"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"

Embedder = Callable[[list[str]], list[list[float]]]


def read_facts(path: Path = FACTS_PATH) -> list[FactRecord]:
    if not path.is_file():
        return []
    rows: list[FactRecord] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(FactRecord.model_validate_json(line))
    return rows


def upsert_facts(
    rows: list[FactRecord],
    path: Path = FACTS_PATH,
    *,
    replace_urls: set[str] | None = None,
) -> list[FactRecord]:
    """Insert or replace fact citations. Other URLs already on disk stay."""

    kept = read_facts(path)
    if replace_urls:
        kept = [row for row in kept if str(row.source_url) not in replace_urls]
    by_key: dict[tuple[str, str, str], FactRecord] = {}
    for row in kept:
        by_key[_fact_key(row)] = row
    for row in rows:
        by_key[_fact_key(row)] = row
    merged = sorted(by_key.values(), key=_fact_sort)
    _write_facts(merged, path)
    return merged


def embed_texts(texts: list[str], embedder: Embedder | None = None) -> list[list[float]]:
    if not texts:
        return []
    if embedder is None:
        embedder = default_embedder
    return embedder(texts)


def default_embedder(texts: list[str]) -> list[list[float]]:
    """Local MiniLM embeddings. The model is downloaded once during ingest."""

    model = _sentence_model()
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return [[float(item) for item in row] for row in vectors]


def upsert_chunks(
    chunks: list[ChunkRecord],
    *,
    chroma_path: Path = CHROMA_PATH,
    embedder: Embedder | None = None,
    replace_urls: set[str] | None = None,
) -> None:
    """Replace chunks for the given URLs, then upsert the new ones."""

    client = chromadb.PersistentClient(path=str(chroma_path))
    collection = client.get_or_create_collection(name=COLLECTION_NAME, embedding_function=None)
    urls = set(replace_urls or [])
    urls.update(str(chunk.source_url) for chunk in chunks)
    for url in sorted(urls):
        _delete_url(collection, url)
    if not chunks:
        return
    vectors = embed_texts([chunk.text for chunk in chunks], embedder)
    collection.upsert(
        ids=[chunk.chunk_id for chunk in chunks],
        documents=[chunk.text for chunk in chunks],
        embeddings=vectors,
        metadatas=[_chunk_metadata(chunk) for chunk in chunks],
    )


def annotate_manifest(
    path: Path = MANIFEST_PATH,
    *,
    facts: list[FactRecord],
    chunks: list[ChunkRecord],
    parse_errors: dict[str, str] | None = None,
) -> None:
    """Add per-URL fact and chunk counts. Fetch rows already in the file stay."""

    manifest = _read_manifest(path)
    sources = manifest.get("sources")
    if not isinstance(sources, list):
        raise ValueError(f"{path} sources must be a list")
    facts_by_url = Counter(str(row.source_url) for row in facts)
    chunks_by_url = Counter(str(row.source_url) for row in chunks)
    facts_by_scheme = Counter(row.scheme_id for row in facts)
    chunks_by_scheme: Counter[str] = Counter()
    for chunk in chunks:
        chunks_by_scheme[chunk.scheme_id or "process"] += 1
    errors = parse_errors or {}
    for source in sources:
        if not isinstance(source, dict):
            continue
        url = source.get("final_url") or source.get("requested_url") or ""
        source["fact_count"] = facts_by_url.get(url, 0)
        source["chunk_count"] = chunks_by_url.get(url, 0)
        requested = source.get("requested_url") or ""
        if requested in errors:
            source["parse_error"] = errors[requested]
        else:
            source.pop("parse_error", None)
    manifest["fact_counts"] = dict(sorted(facts_by_scheme.items()))
    manifest["chunk_counts"] = dict(sorted(chunks_by_scheme.items()))
    _write_manifest(path, manifest)


def _fact_key(row: FactRecord) -> tuple[str, str, str]:
    return (row.scheme_id, row.field.value, str(row.source_url))


def _fact_sort(row: FactRecord) -> tuple:
    return (row.scheme_id, row.field.value, str(row.source_url))


def _write_facts(rows: list[FactRecord], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [row.model_dump_json() for row in rows]
    text = "\n".join(lines)
    if text:
        text += "\n"
    path.write_text(text, encoding="utf-8")


def _chunk_metadata(chunk: ChunkRecord) -> dict[str, str]:
    return {
        "chunk_id": chunk.chunk_id,
        "scheme_id": chunk.scheme_id or "",
        "topic": chunk.topic.value,
        "source_url": str(chunk.source_url),
        "source_date": chunk.source_date.isoformat(),
        "fetched_at": chunk.fetched_at.isoformat(),
    }


def _delete_url(collection, url: str) -> None:
    found = collection.get(where={"source_url": url}, include=[])
    ids = found.get("ids") or []
    if ids:
        collection.delete(ids=ids)


@lru_cache(maxsize=1)
def _sentence_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL)
