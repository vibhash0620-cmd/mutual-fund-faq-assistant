"""Rebuild the local Chroma index when it is missing or empty.

Render Free has no persistent disk, so `data/chroma/` is wiped on spin-down.
Call this before uvicorn on start:

    python scripts/ensure_index.py && uvicorn src.api.app:app --host 0.0.0.0 --port $PORT

Set REBUILD_INDEX_ON_START=0 to skip (useful locally when the index already exists).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ingest.index import CHROMA_PATH, COLLECTION_NAME  # noqa: E402
from src.ingest.pipeline import run_ingest  # noqa: E402


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def chroma_needs_rebuild(chroma_path: Path = CHROMA_PATH) -> bool:
    if not chroma_path.exists():
        return True
    try:
        import chromadb

        client = chromadb.PersistentClient(path=str(chroma_path))
        collection = client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=None,
        )
        return int(collection.count()) == 0
    except Exception as exc:  # pragma: no cover - defensive for corrupt index dirs
        print(f"chroma unreadable ({exc}); rebuilding")
        return True


def main() -> int:
    # Default on for deploy hosts; local .env can set REBUILD_INDEX_ON_START=0.
    if not _env_flag("REBUILD_INDEX_ON_START", default=True):
        print("REBUILD_INDEX_ON_START disabled; skipping index check")
        return 0
    if not chroma_needs_rebuild():
        print(f"chroma ready at {CHROMA_PATH}")
        return 0
    print(f"chroma missing/empty at {CHROMA_PATH}; running ingest")
    result = run_ingest(schemes=None)
    failures = [record for record in result.fetches if not record.ok]
    print(
        f"ingest done: urls {len(result.fetches)}, failures {len(failures)}, "
        f"facts {len(result.facts)}, chunks {len(result.chunks)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
