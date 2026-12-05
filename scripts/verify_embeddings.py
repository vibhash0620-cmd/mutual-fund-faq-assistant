"""Quick sanity check for Chroma chunk embeddings.

Facts live in facts.jsonl and are NOT embedded. Only residual prose chunks
are in Chroma (all-MiniLM-L6-v2, 384-d, L2-normalized). This script:

1. Prints a few stored chunk texts and a short slice of their vectors.
2. Embeds sample questions with the same model.
3. Runs cosine kNN against Chroma and checks whether the top hit looks right.

Run from the repo root:
    .venv\\Scripts\\python.exe scripts\\verify_embeddings.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chromadb

from src.ingest.index import (
    CHROMA_PATH,
    COLLECTION_NAME,
    EMBEDDING_MODEL,
    embed_texts,
)

# (question, expected substring in top document, optional scheme_id filter)
PROBE_QUESTIONS: list[tuple[str, str, str | None]] = [
    (
        "How do I start investing in HDFC Small Cap Fund?",
        "start investing",
        "hdfc-small-cap-direct-growth",
    ),
    (
        "Can I invest via SIP and lump sum in HDFC Mid Cap Fund?",
        "SIP",
        "hdfc-mid-cap-direct-growth",
    ),
    (
        "What is HDFC Small Cap Fund?",
        "Small Cap Fund",
        "hdfc-small-cap-direct-growth",
    ),
    (
        "How to invest in HDFC Mid Cap Fund offline or electronically?",
        "Invest",
        "hdfc-mid-cap-direct-growth",
    ),
    (
        "Who is this product suitable for?",
        "suitable",
        None,
    ),
]


def _preview_vector(vec: list[float], n: int = 8) -> str:
    head = ", ".join(f"{x:.4f}" for x in vec[:n])
    return f"[{head}, ...]  dim={len(vec)}  L2={math.sqrt(sum(x * x for x in vec)):.4f}"


def _open_collection():
    client = chromadb.PersistentClient(path=str(CHROMA_PATH))
    return client.get_or_create_collection(name=COLLECTION_NAME, embedding_function=None)


def show_stored_samples(collection, limit: int = 3) -> None:
    total = collection.count()
    print("=" * 72)
    print(f"Chroma collection '{COLLECTION_NAME}' at {CHROMA_PATH}")
    print(f"Model: {EMBEDDING_MODEL}  |  chunk count: {total}")
    print("=" * 72)

    if total == 0:
        print("No chunks indexed. Run ingest first.")
        return

    rows = collection.get(include=["documents", "metadatas", "embeddings"], limit=limit)
    docs = rows.get("documents") or []
    metas = rows.get("metadatas") or []
    embeddings = rows.get("embeddings")
    if embeddings is None:
        embeddings = []

    for i, chunk_id in enumerate(rows["ids"]):
        doc = docs[i] if i < len(docs) else ""
        meta = metas[i] if i < len(metas) else {}
        emb = list(map(float, embeddings[i])) if i < len(embeddings) else []
        print(f"\n[{i + 1}] id={chunk_id}")
        print(f"    scheme_id={(meta or {}).get('scheme_id')!r}  topic={(meta or {}).get('topic')!r}")
        print(f"    text: {(doc or '')[:160].replace(chr(10), ' ')}...")
        print(f"    emb:  {_preview_vector(emb)}")


def run_probe_queries(collection, k: int = 3) -> int:
    print("\n" + "=" * 72)
    print("Question → embedding match checks")
    print("=" * 72)

    questions = [q for q, _, _ in PROBE_QUESTIONS]
    query_vecs = embed_texts(questions)
    passed = 0

    for (question, expected, scheme_id), qvec in zip(PROBE_QUESTIONS, query_vecs):
        where = {"scheme_id": scheme_id} if scheme_id else None
        kwargs = {
            "query_embeddings": [qvec],
            "n_results": k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        result = collection.query(**kwargs)
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]
        ids = (result.get("ids") or [[]])[0]

        print(f"\nQ: {question}")
        if scheme_id:
            print(f"   filter scheme_id={scheme_id}")
        print(f"   query emb: {_preview_vector(qvec)}")

        if not docs:
            print("   FAIL  no hits")
            continue

        top_doc = docs[0] or ""
        ok = expected.lower() in top_doc.lower()
        if ok:
            passed += 1
            verdict = "PASS"
        else:
            verdict = "FAIL"

        # Chroma cosine space: distance = 1 - cosine_similarity for normalized vectors
        for rank, (hit_id, doc, meta, dist) in enumerate(zip(ids, docs, metas, dists), start=1):
            sim = 1.0 - float(dist)
            snippet = (doc or "")[:120].replace("\n", " ")
            marker = " <-- top" if rank == 1 else ""
            print(
                f"   #{rank} sim={sim:.4f} scheme={meta.get('scheme_id')!r} "
                f"id={hit_id}{marker}"
            )
            print(f"       {snippet}...")

        print(f"   {verdict}  expected top hit to contain {expected!r}")

    print("\n" + "-" * 72)
    print(f"Result: {passed}/{len(PROBE_QUESTIONS)} probes matched expected text in top hit")
    return 0 if passed == len(PROBE_QUESTIONS) else 1


def main() -> int:
    if not CHROMA_PATH.exists():
        print(f"Missing Chroma path: {CHROMA_PATH}")
        return 1

    collection = _open_collection()
    show_stored_samples(collection, limit=3)
    if collection.count() == 0:
        return 1
    return run_probe_queries(collection, k=3)


if __name__ == "__main__":
    raise SystemExit(main())
