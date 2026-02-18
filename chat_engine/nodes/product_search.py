"""Product Search node - finds ~3 products and sets primary_product."""

from __future__ import annotations

import logging
from chat_engine.tools.product_search import search_products, load_product_schema

logger = logging.getLogger(__name__)


def product_search_node(state: dict) -> dict:
    """Product Search specialist - finds products and sets primary_product.
    
    Simple flow:
    1. Receive user's search intent
    2. Execute hybrid search (text + similarity + RRF)
    3. Return ~3 top results
    4. Auto-set primary_product = results[0]
    
    No complex logic, just search and return.
    """
    user_message = state.get("user_message", "")
    catalog_index = state.get("catalog_index_name", "")
    description_index = state.get("description_index_name", "")
    
    logger.info(f"Product Search executing for: '{user_message}'")
    
    # Execute search
    search_results = []
    search_debug = []
    primary_product = None
    next_agent = None
    bot_response = None
    
    if user_message:
        result = search_products.invoke({
            "user_message": user_message,
            "catalog_index_name": catalog_index,
            "description_index_name": description_index,
        })
        search_results = result.get("results", [])[:3]  # Top 3 results
        search_debug = result.get("debug", [])
        
        # Auto-set primary product to top result
        if search_results:
            primary_product = search_results[0]
            next_agent = "product_qa"  # Route to QA to present the product
            logger.info(f"Found {len(search_results)} results. Primary: {primary_product.get('title', 'N/A')} → routing to QA")
        else:
            # No results, let the response node inform the user
            bot_response = (
                "I couldn't find any matching products for your request. "
                "Could you share a bit more detail, like brand, budget, or category?"
            )
            logger.info("No results found → routing to response with explanation")
    else:
        logger.warning("Product Search called without user message")
    
    return {
        "search_results": search_results,
        "search_debug": search_debug,
        "primary_product": primary_product,

        "current_agent": next_agent,
        "bot_response": bot_response,
        "agent_trace": ["product_search"],
    }
