"""Tools available to the Product Search agent."""

from __future__ import annotations

import json
import pathlib
from typing import Optional

from langchain_core.tools import tool

from connections.sync_elastic_connection import get_sync_elasticsearch_client
from config import get_embedding_model
from chat_engine.utils.product_search import format_product
from chat_engine.utils.rrf_search import RRFProductSearch

_SCHEMA_PATH = pathlib.Path(__file__).resolve().parents[2] / "schemas" / "product.json"

import logging
logger = logging.getLogger(__name__)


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
    user_message: str,
    catalog_index_name: str,
    description_index_name: str,
) -> dict:
    """Perform hybrid search using RRFProductSearch (text + semantic + RRF).

    Args:
        user_message: A search query string.
        catalog_index_name: Elasticsearch product catalog index.
        description_index_name: Elasticsearch product description index.

    Returns:
        ``{"results": [...ranked products...], "debug": [...]}``
    """
    logger.info(f"="*80)
    logger.info(f"SEARCH_PRODUCTS TOOL CALLED")
    logger.info(f"Query: '{user_message}'")
    logger.info(f"Catalog Index: {catalog_index_name}")
    logger.info(f"Description Index: {description_index_name}")
    logger.info(f"="*80)
    
    es = get_sync_elasticsearch_client()
    embedding_model = get_embedding_model()
    
    logger.info(f"Elasticsearch client: {es}")
    logger.info(f"Embedding model: {embedding_model}")

    # Use the RRFProductSearch utility for hybrid search
    searcher = RRFProductSearch(
        es_client=es,
        embedding_model=embedding_model,
        catalog_index=catalog_index_name,
        description_index=description_index_name,
    )
    
    logger.info(f"RRFProductSearch initialized, calling rrf_search...")

    results = searcher.rrf_search(user_message)
    
    logger.info(f"RRF search returned {len(results)} results")
    if results:
        logger.info(f"Sample result titles: {[r.title for r in results[:3]]}")
    else:
        logger.warning(f"NO RESULTS RETURNED for query: '{user_message}'")

    product_dicts = [r.metadata for r in results]
    
    logger.info(f"Converted to {len(product_dicts)} product dicts")
    if product_dicts:
        logger.info(f"First product: {product_dicts[0].get('title', 'NO TITLE')}")

    debug_info = {
        "strategy": "rrf_search",
        "total_results": len(product_dicts),
        "query": user_message,
        "catalog_index": catalog_index_name,
        "description_index": description_index_name,
    }
    
    logger.info(f"="*80)
    logger.info(f"SEARCH_PRODUCTS TOOL COMPLETE: {len(product_dicts)} results")
    logger.info(f"="*80)
    
    return {"results": product_dicts, "debug": [debug_info]}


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
