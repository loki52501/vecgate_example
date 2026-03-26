"""Fan-out-and-merge vector search engine.

Issues one ANN query per authorized facet (hitting partial HNSW indexes),
merges results by cosine distance, trims to requested top_k.

CRITICAL: SQLAlchemy AsyncSession is NOT safe for concurrent use across
multiple coroutines.  All facet queries run SEQUENTIALLY on the same
session to avoid race conditions and undefined behavior.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def _search_single_facet(
    session: AsyncSession,
    facet_id: int,
    embedding: list[float],
    top_k: int,
) -> list[dict]:
    """Run cosine similarity search against a single facet's partial index.

    Uses pgvector's ``<=>`` (cosine distance) operator so results are
    sorted ascending — lower distance means higher similarity.

    Parameters
    ----------
    session : AsyncSession
        An active database session (must be within a transaction).
    facet_id : int
        The facet to search within.
    embedding : list[float]
        The query embedding vector.
    top_k : int
        Maximum number of results to return from this facet.

    Returns
    -------
    list[dict]
        Rows containing id, facet_id, facet_name, content_text,
        source_label, and distance.
    """
    query = text("""
        SELECT v.id, v.facet_id, f.name AS facet_name, v.content_text,
               v.source_label, v.embedding <=> CAST(:embedding AS vector) AS distance
        FROM vectors v
        JOIN facets f ON f.id = v.facet_id
        WHERE v.facet_id = :facet_id
        ORDER BY v.embedding <=> CAST(:embedding AS vector)
        LIMIT :top_k
    """)
    result = await session.execute(query, {
        "embedding": str(embedding),
        "facet_id": facet_id,
        "top_k": top_k,
    })
    return [dict(row._mapping) for row in result.fetchall()]


async def fan_out_search(
    session: AsyncSession,
    facet_ids: list[int],
    embedding: list[float],
    top_k: int,
) -> list[dict]:
    """Search across multiple facets SEQUENTIALLY, merge by distance.

    Each facet gets its own query (fan-out) and the combined results are
    sorted by cosine distance and trimmed to the requested top_k (merge).

    NOTE: AsyncSession is NOT safe for concurrent use — we iterate
    sequentially rather than using asyncio.gather().

    Parameters
    ----------
    session : AsyncSession
        An active database session (must be within a transaction).
    facet_ids : list[int]
        The facets the current user is authorised to search.
    embedding : list[float]
        The query embedding vector.
    top_k : int
        Maximum total results to return after merging.

    Returns
    -------
    list[dict]
        The top_k nearest results across all authorised facets,
        sorted by ascending cosine distance.
    """
    all_results: list[dict] = []

    # Fan-out: query each facet one at a time (session safety).
    for fid in facet_ids:
        results = await _search_single_facet(session, fid, embedding, top_k)
        all_results.extend(results)

    # Merge: sort all results by distance and trim to top_k.
    all_results.sort(key=lambda x: x["distance"])
    return all_results[:top_k]
