"""Tools available to the Product Search agent."""

from __future__ import annotations

import json
import pathlib
from typing import Optional

from langchain_core.tools import tool

from connections.sync_elastic_connection import get_sync_elasticsearch_client
from config import get_embedding_model
from chat_engine.utils.product_search import iterative_hybrid_search, format_product

_SCHEMA_PATH = pathlib.Path(__file__).resolve().parents[2] / "schemas" / "product.json"


@tool
def load_product_schema() -> dict:
    """Load and return the product JSON schema from ``schemas/product.json``.

    The schema describes which fields exist in a product document (title,
    description, variants, options, etc.) and is used by the Product Search
    agent to understand result structure.
    """
    with open(_SCHEMA_PATH, "r") as f:
        return json.load(f)


@tool
def search_products(
    rewritten_query: str,
    catalog_index_name: str,
    description_index_name: str,
) -> dict:
    """Perform iterative hybrid search (text + similarity + RRF).

    Args:
        rewritten_query: A search-optimised query string.
        catalog_index_name: Elasticsearch product catalog index.
        description_index_name: Elasticsearch product description index.

    Returns:
        ``{"results": [...ranked products...], "debug": [...iteration log...]}``
    """
    es = get_sync_elasticsearch_client()
    embedding_model = get_embedding_model()

    return iterative_hybrid_search(
        es_client=es,
        catalog_index=catalog_index_name,
        description_index=description_index_name,
        query_str=rewritten_query,
        embedding_model=embedding_model,
    )


@tool
def get_product_details(product_id: str, catalog_index_name: str) -> dict:
    """Fetch the full details of a single product by its Elasticsearch document ID.

    Args:
        product_id: The ES document ``_id``.
        catalog_index_name: The catalog index to query.

    Returns:
        A formatted product dict, or an error dict if not found.
    """
    es = get_sync_elasticsearch_client()
    try:
        resp = es.get(index=catalog_index_name, id=product_id)
        source = resp.get("_source", {})
        return format_product(source)
    except Exception as exc:
        return {"error": f"Product {product_id} not found: {exc}"}
