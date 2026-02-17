"""Hybrid search utilities for Elasticsearch.

All functions are pure helpers — no LLM calls, no state management.
They are called by the product search tools.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Fields inside the ``product`` object to target with multi-match text search.
_TEXT_SEARCH_FIELDS = [
    "product.title^3",
    "product.description^2",
    "product.tags^2",
    "product.product_type",
    "product.vendor",
]


def build_text_query(query_str: str) -> dict:
    """Build an Elasticsearch multi-match query for the catalog index.

    Args:
        query_str: The search string (already rewritten by the Manager).

    Returns:
        An ES query body dict.
    """
    return {
        "query": {
            "bool": {
                "must": [
                    {
                        "multi_match": {
                            "query": query_str,
                            "fields": _TEXT_SEARCH_FIELDS,
                            "type": "best_fields",
                            "fuzziness": "AUTO",
                        }
                    }
                ],
                "filter": [
                    {"term": {"is_deleted": False}},
                ],
            }
        }
    }


def build_similarity_query(query_embedding: list[float], k: int = 10) -> dict:
    """Build an Elasticsearch kNN query for the description index.

    Args:
        query_embedding: A 1536-dimensional embedding vector.
        k: Number of nearest neighbours to retrieve.

    Returns:
        An ES query body dict using the ``knn`` top-level key.
    """
    return {
        "knn": {
            "field": "embedding",
            "query_vector": query_embedding,
            "k": k,
            "num_candidates": k * 10,
            "filter": {"term": {"is_deleted": False}},
        },
    }


def custom_rrf(
    text_hits: list[dict],
    similarity_hits: list[dict],
    k: int = 60,
) -> list[dict]:
    """Merge two ranked result lists using Reciprocal Rank Fusion.

    ``score(doc) = sum( 1 / (k + rank) )`` for each list the doc appears in.

    For catalog hits the document identity is ``_id``.  For description hits
    the identity is ``_product_id`` (stored inside ``_source``).

    Args:
        text_hits: Hits from the catalog text search (ES ``hits.hits``).
        similarity_hits: Hits from the description similarity search.
        k: RRF constant (default 60).

    Returns:
        A single merged list of ``(doc_id, rrf_score, source_dict)`` tuples,
        sorted by descending RRF score.  Each entry is a dict with keys
        ``_id``, ``score``, and ``_source``.
    """
    scores: dict[str, float] = {}
    sources: dict[str, dict] = {}

    # Text hits — _id is the ES document id
    for rank, hit in enumerate(text_hits, start=1):
        doc_id = hit["_id"]
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
        sources.setdefault(doc_id, hit.get("_source", {}))

    # Similarity hits — identity is _product_id inside _source
    for rank, hit in enumerate(similarity_hits, start=1):
        src = hit.get("_source", {})
        doc_id = src.get("_product_id") or src.get("_catalog_id") or hit["_id"]
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
        # Don't overwrite a richer catalog source with description source
        sources.setdefault(doc_id, src)

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [
        {"_id": doc_id, "score": score, "_source": sources[doc_id]}
        for doc_id, score in ranked
    ]


def format_product(es_hit: dict, product_schema: dict | None = None) -> dict:
    """Normalise a raw ES ``_source`` dict into the product.json shape.

    The catalog index stores the product fields under a ``product`` key.
    This function lifts them to the top level and ensures all expected
    fields are present (falling back to empty defaults).

    Args:
        es_hit: A raw ``_source`` dict from Elasticsearch.
        product_schema: The parsed ``schemas/product.json`` template.

    Returns:
        A clean product dict matching the product schema.
    """
    # The catalog stores data as {product: {title: …, …}, product_id: …, …}
    product_data = es_hit.get("product", es_hit)

    defaults = {
        "id": 0,
        "title": "",
        "description": "",
        "vendor": "",
        "product_type": "",
        "tags": "",
        "product_variants": [],
        "product_url": "",
        "status": "",
        "options": [],
        "image": [],
        "currency": "",
        "variants": [],
    }

    result = {}
    for key, default in defaults.items():
        result[key] = product_data.get(key, default)

    # Carry over the ES document / product id for cart reference
    if not result["id"]:
        result["id"] = es_hit.get("product_id") or es_hit.get("_id", 0)

    return result


def hybrid_search(
    es_client,
    catalog_index: str,
    description_index: str,
    query_str: str,
    embedding_model,
    top_n: int = 10,
) -> list[dict]:
    """Run a single-pass hybrid search (text + similarity + RRF).

    Args:
        es_client: An initialised ``Elasticsearch`` client.
        catalog_index: Name of the product catalog ES index.
        description_index: Name of the product description ES index.
        query_str: The search-optimised query string.
        embedding_model: LangChain embedding model with ``embed_query``.
        product_schema: Parsed product schema for formatting.
        top_n: Max results to return.

    Returns:
        A list of formatted product dicts, ranked by RRF score.
    """
    # 1. Generate embedding
    query_embedding = embedding_model.embed_query(query_str)

    # 2. Text search against catalog
    text_query = build_text_query(query_str)
    text_resp = es_client.search(index=catalog_index, body=text_query, size=top_n)
    text_hits = text_resp.get("hits", {}).get("hits", [])

    # 3. Similarity search against description index
    sim_query = build_similarity_query(query_embedding, k=top_n)
    sim_resp = es_client.search(index=description_index, **sim_query)
    sim_hits = sim_resp.get("hits", {}).get("hits", [])

    # 4. Merge with RRF
    merged = custom_rrf(text_hits, sim_hits)

    # 5. For description-only hits we need to fetch the full catalog document
    enriched: list[dict] = []
    for item in merged[:top_n]:
        source = item["_source"]
        # If the source came from the description index it won't have product data
        if "product" not in source and "title" not in source:
            catalog_id = source.get("_catalog_id") or item["_id"]
            try:
                full_doc = es_client.get(index=catalog_index, id=catalog_id)
                source = full_doc.get("_source", source)
            except Exception:
                logger.debug("Could not enrich doc %s from catalog", catalog_id)

        # 6. Filter deleted
        if source.get("is_deleted"):
            continue
        
        # 7. Format and append the product
        formatted = format_product(source)
        enriched.append(formatted)

    return enriched


def iterative_hybrid_search(
    es_client,
    catalog_index: str,
    description_index: str,
    query_str: str,
    embedding_model,
    top_n: int = 3,
    max_iterations: int = 1,
) -> dict:
    """Run hybrid search iteratively, refining the query when results are poor.

    The refinement logic is lightweight heuristic-based (append category terms,
    broaden fuzzy matching).  The LLM-based refinement is handled at the
    agent/tool layer if needed.

    Args:
        es_client: Elasticsearch client.
        catalog_index: Catalog index name.
        description_index: Description index name.
        query_str: Initial search query.
        embedding_model: Embedding model.
        top_n: Number of results to return.
        max_iterations: Maximum search iterations.

    Returns:
        ``{"results": [...], "debug": [...]}``.
    """
    debug_log: list[dict] = []
    current_query = query_str
    best_results: list[dict] = []

    for iteration in range(1, max_iterations + 1):
        results = hybrid_search(
            es_client,
            catalog_index,
            description_index,
            current_query,
            embedding_model,
            top_n=top_n * 2,  # fetch extra, then trim
        )

        debug_entry = {
            "iteration": iteration,
            "query": current_query,
            "result_count": len(results),
            "refinement_reason": None,
        }

        if results:
            best_results = results[:top_n]
            debug_entry["refinement_reason"] = "results found"
            debug_log.append(debug_entry)
            break

        # No results — try broadening the query
        debug_entry["refinement_reason"] = "no results, broadening query"
        debug_log.append(debug_entry)

        # Simple broadening: drop the last word each iteration
        words = current_query.split()
        if len(words) > 1:
            current_query = " ".join(words[:-1])
        else:
            break

    return {"results": best_results, "debug": debug_log}
