"""Scheme resolution and retrieval."""

from src.retrieve.hybrid import ChunkHit, Evidence, lookup_fact, match_process_page, retrieve, search_chunks
from src.retrieve.resolver import ResolveResult, detect_field, resolve, resolve_scheme

__all__ = [
    "ChunkHit",
    "Evidence",
    "ResolveResult",
    "detect_field",
    "lookup_fact",
    "match_process_page",
    "resolve",
    "resolve_scheme",
    "retrieve",
    "search_chunks",
]
