"""Product Search node — finds products in Elasticsearch."""

from __future__ import annotations

import logging

from langchain_core.messages import AIMessage, SystemMessage

from config import get_llm_model
from chat_engine.state import get_product_search_state
from chat_engine.prompts import product_search_prompt
from chat_engine.tools.product_search import (
    load_product_schema,
    search_products,
    get_product_details,
)

logger = logging.getLogger(__name__)

_PS_TOOLS = [load_product_schema, search_products, get_product_details]


def product_search_node(state: dict) -> dict:
    """Run the Product Search agent - execute hybrid search and return results.

    This is a specialist agent with a single clear task:
    1. Receive rewritten query from Manager
    2. Execute hybrid search (text + similarity + RRF)
    3. Return ranked results to Manager

    No LLM reasoning needed - just execute the search.
    """
    scoped = get_product_search_state(state)
    trace_entry = "product_search"

    rewritten_query = scoped.get("rewritten_query") or ""
    catalog_index = scoped.get("catalog_index_name", "")
    description_index = scoped.get("description_index_name", "")

    logger.info(f"Product Search executing query: '{rewritten_query}'")


    # Execute hybrid search directly
    search_results: list[dict] = []
    search_debug: list[dict] = []
    primary_product = state.get("primary_product")

    if rewritten_query:
        result = search_products.invoke({
            "rewritten_query": rewritten_query,
            "catalog_index_name": catalog_index,
            "description_index_name": description_index,
        })
        search_results = result.get("results", [])
        search_debug = result.get("debug", [])
        
        # Auto-set primary_product to top result
        if search_results:
            primary_product = search_results[0]
            logger.info(f"Product Search found {len(search_results)} results. Auto-set primary_product: {primary_product.get('title', 'N/A')}")
        else:
            logger.info("Product Search found no results")
    else:
        logger.warning("Product Search called without a rewritten query")

    return {
        "search_results": search_results,
        "search_debug": search_debug,
        "primary_product": primary_product,
        "current_agent": None,  
        "agent_trace": [trace_entry],
    }
