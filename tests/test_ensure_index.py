"""ensure_index rebuilds Chroma only when the local collection is empty."""

from pathlib import Path

import chromadb

from scripts.ensure_index import chroma_needs_rebuild
from src.ingest.index import COLLECTION_NAME


def test_chroma_needs_rebuild_when_missing(tmp_path: Path) -> None:
    assert chroma_needs_rebuild(tmp_path / "missing-chroma") is True


def test_chroma_needs_rebuild_when_empty(tmp_path: Path) -> None:
    chroma_path = tmp_path / "empty-chroma"
    client = chromadb.PersistentClient(path=str(chroma_path))
    client.get_or_create_collection(name=COLLECTION_NAME, embedding_function=None)
    assert chroma_needs_rebuild(chroma_path) is True


def test_chroma_ready_when_populated(tmp_path: Path) -> None:
    chroma_path = tmp_path / "ready-chroma"
    client = chromadb.PersistentClient(path=str(chroma_path))
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=None,
    )
    collection.add(
        ids=["chunk-1"],
        documents=["sample residual prose"],
        embeddings=[[0.1, 0.2, 0.3]],
        metadatas=[{"source_url": "https://example.com"}],
    )
    assert chroma_needs_rebuild(chroma_path) is False
