"""
retrieve.py — BM25 (SQLite FTS5) + vector (ChromaDB) → RRF → cross-encoder reranker

Pipeline:
  bm25_search()  ─┐
                   ├─ reciprocal_rank_fusion() ─→ rerank() ─→ retrieve()
  vector_search() ─┘

retrieve() is the single public entry point used by api.py and run_eval.py.
"""

import re
import sqlite3
import os
from pathlib import Path
from typing import Optional

from sentence_transformers import SentenceTransformer, CrossEncoder

from ingest import get_embedder, get_collection, SQLITE_PATH
from persistence import using_supabase, get_pg_conn

# ── config ───────────────────────────────────────────────────────────────────
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# Retrieve more candidates than we need before reranking.
# BM25 and vector search each return TOP_K_RETRIEVAL results;
# RRF merges them, then the reranker picks the best TOP_K_FINAL.
TOP_K_RETRIEVAL = 20
TOP_K_FINAL = 5

# Cross-encoder scores are logits (unbounded). ms-marco-MiniLM scores typically
# range from about -10 to +10. A score below -10 means genuinely no relevant
# chunk was found. Tune this after Weekend 2 evals once you have real score distributions.
ABSTAIN_THRESHOLD = float(os.environ.get("ABSTAIN_THRESHOLD", "-10.0"))

_reranker: Optional[CrossEncoder] = None


def get_reranker() -> CrossEncoder:
    """Lazy-load the cross-encoder — it's ~90MB and slow to initialise."""
    global _reranker
    if _reranker is None:
        _reranker = CrossEncoder(RERANKER_MODEL)
    return _reranker


# ── BM25 via SQLite FTS5 ─────────────────────────────────────────────────────

def _sanitise_fts_query(query: str) -> str:
    """
    FTS5 MATCH syntax rejects special characters like '?', '(', '-', '@'.
    Strip everything except alphanumerics, then join words with OR so any
    matching word scores a hit. Falls back to '*' if the query is empty.
    """
    words = re.findall(r"[a-zA-Z0-9]+", query)
    return " OR ".join(words) if words else "*"


def bm25_search(query: str, top_k: int = TOP_K_RETRIEVAL) -> list[dict]:
    """
    FTS5 built-in BM25 ranking via the `rank` column.
    rank is negative (lower = better match), so ORDER BY rank ASC = best first.

    Why BM25 alongside vectors?
    Vectors miss exact keyword matches (e.g. "NDCG@10", "XGBoost", company names).
    BM25 catches these precisely. Hybrid search beats either alone.
    """
    if using_supabase():
        words = re.findall(r"[a-zA-Z0-9]+", query)
        if not words:
            return []
        search_query = " OR ".join(words)
        conn = get_pg_conn()
        rows = conn.execute(
            """SELECT chunk_id,text,doc_id,section,
                      ts_rank(search_vector, websearch_to_tsquery('english', %s)) AS rank
               FROM public.chunks
               WHERE search_vector @@ websearch_to_tsquery('english', %s)
               ORDER BY rank DESC LIMIT %s""",
            (search_query, search_query, top_k),
        ).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    conn = sqlite3.connect(str(SQLITE_PATH))
    conn.row_factory = sqlite3.Row
    fts_query = _sanitise_fts_query(query)
    rows = conn.execute(
        """
        SELECT f.chunk_id, f.text, f.doc_id, f.section, f.rank
        FROM chunks_fts f
        WHERE chunks_fts MATCH ?
        ORDER BY rank
        LIMIT ?
        """,
        (fts_query, top_k),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Vector search via ChromaDB ───────────────────────────────────────────────

def vector_search(query: str, top_k: int = TOP_K_RETRIEVAL) -> list[dict]:
    """
    Embed the query with the same model used at ingest time, then query ChromaDB.
    normalize_embeddings=True is required — cosine similarity only works correctly
    on unit-norm vectors.

    distance here is cosine distance (0 = identical, 2 = opposite).
    Lower distance = more similar.
    """
    embedder = get_embedder()
    query_emb = embedder.encode([query], normalize_embeddings=True).tolist()

    if using_supabase():
        from pgvector import Vector

        conn = get_pg_conn()
        rows = conn.execute(
            """SELECT chunk_id,text,doc_id,section,embedding <=> %s AS distance
               FROM public.chunks ORDER BY embedding <=> %s LIMIT %s""",
            (Vector(query_emb[0]), Vector(query_emb[0]), top_k),
        ).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    collection = get_collection()
    # Guard: can't request more results than documents in the collection
    results = collection.query(
        query_embeddings=query_emb,
        n_results=min(top_k, collection.count() or 1),
        include=["documents", "metadatas", "distances"],
    )

    chunks = []
    for i, chunk_id in enumerate(results["ids"][0]):
        chunks.append({
            "chunk_id": chunk_id,
            "text":     results["documents"][0][i],
            "doc_id":   results["metadatas"][0][i]["doc_id"],
            "section":  results["metadatas"][0][i]["section"],
            "distance": results["distances"][0][i],
        })
    return chunks


# ── Reciprocal Rank Fusion ───────────────────────────────────────────────────

def reciprocal_rank_fusion(
    bm25_results: list[dict],
    vector_results: list[dict],
    k: int = 60,
) -> list[dict]:
    """
    RRF score = Σ 1 / (k + rank_i) across all result lists.
    k=60 is the standard default from the original RRF paper (Cormack 2009).
    It dampens the impact of very high ranks without ignoring lower ones.

    A chunk appearing in both BM25 and vector results gets contributions from
    both lists — this is the core benefit of hybrid search.
    """
    scores: dict[str, float] = {}
    all_chunks: dict[str, dict] = {}

    # Accumulate RRF scores from BM25 results
    for rank, chunk in enumerate(bm25_results):
        cid = chunk["chunk_id"]
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
        all_chunks[cid] = chunk

    # Accumulate RRF scores from vector results
    for rank, chunk in enumerate(vector_results):
        cid = chunk["chunk_id"]
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
        all_chunks[cid] = chunk

    # Sort by combined RRF score descending
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [
        {**all_chunks[cid], "rrf_score": score}
        for cid, score in ranked
    ]


# ── Cross-encoder reranker ───────────────────────────────────────────────────

def rerank(query: str, chunks: list[dict], top_k: int = TOP_K_FINAL) -> list[dict]:
    """
    Cross-encoder reranking: score every (query, chunk) pair jointly.

    Why rerank after RRF instead of just using RRF scores?
    Bi-encoders (used for vector search) encode query and chunk independently —
    they're fast but miss fine-grained query-chunk interactions.
    Cross-encoders see both together, giving much better relevance scores,
    but are too slow to run on the full corpus (hence the two-stage approach).

    ms-marco-MiniLM-L-6-v2: trained on MS MARCO passage ranking, 22M params,
    fast on CPU (~50ms for 20 pairs), strong out-of-the-box.
    """
    if not chunks:
        return []
    reranker = get_reranker()

    # Build (query, passage) pairs for the cross-encoder
    pairs = [(query, c["text"]) for c in chunks]
    scores = reranker.predict(pairs).tolist()

    # Attach scores back to chunk dicts
    for chunk, score in zip(chunks, scores):
        chunk["rerank_score"] = score

    ranked = sorted(chunks, key=lambda x: x["rerank_score"], reverse=True)
    return ranked[:top_k]


# ── Public API ───────────────────────────────────────────────────────────────

def retrieve(
    query: str,
    top_k: int = TOP_K_FINAL,
    use_reranker: bool = True,
    abstain_threshold: float | None = None,
) -> dict:
    """
    Full retrieval pipeline. Called by api.py for live queries and by
    run_eval.py for offline evaluation — same code path, same results.

    Returns:
        {
            "chunks": list[dict],     # top-k chunks with scores
            "low_confidence": bool,   # True → LLM should abstain
        }
    """
    # Stage 1: retrieve candidates from both indexes
    bm25 = bm25_search(query, top_k=TOP_K_RETRIEVAL)
    vec = vector_search(query, top_k=TOP_K_RETRIEVAL)

    # Stage 2: fuse rankings
    fused = reciprocal_rank_fusion(bm25, vec)

    # Stage 3: rerank (or just truncate if reranker is off — useful for ablation)
    if use_reranker:
        final = rerank(query, fused, top_k=top_k)
    else:
        final = fused[:top_k]

    confidence_method = "reranker" if use_reranker else "rrf"
    confidence_score = None
    if final:
        confidence_score = final[0].get("rerank_score" if use_reranker else "rrf_score")

    # An explicit argument overrides the environment. The reranker default is
    # retained for existing deployments; the no-reranker ablation has no
    # confidence threshold unless one is explicitly supplied.
    threshold = abstain_threshold
    if threshold is None and use_reranker:
        threshold = ABSTAIN_THRESHOLD
    low_confidence = not final or (
        threshold is not None and confidence_score is not None and confidence_score < threshold
    )

    return {
        "chunks": final,
        "low_confidence": low_confidence,
        "confidence_score": confidence_score,
        "confidence_method": confidence_method,
        "abstain_threshold": threshold,
    }


# ── CLI ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "What ML projects has Alex worked on?"
    print(f"Query: {query}\n")
    result = retrieve(query)
    for i, chunk in enumerate(result["chunks"], 1):
        score = chunk.get("rerank_score", chunk.get("rrf_score", 0))
        print(f"[{i}] {chunk['doc_id']} > {chunk['section']}  (score: {score:.4f})")
        print(f"    {chunk['text'][:200].replace(chr(10), ' ')}")
        print()
    if result["low_confidence"]:
        print("[low confidence] consider abstaining.")
