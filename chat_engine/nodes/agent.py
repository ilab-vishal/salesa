"""Main agent node - LLM with tools for conversation and delegation."""

from __future__ import annotations

import logging

from langchain_core.messages import AIMessage, SystemMessage

from config import get_llm_model
from chat_engine.prompts import manager_prompt
from chat_engine.tools.manager import (
    rewrite_product_query,
    delegate_to_product_search,
    delegate_to_cart,
)
from chat_engine.tools.product_context import (
    query_product_field,
)

logger = logging.getLogger(__name__)

_HISTORY_WINDOW = 20

# All tools available to the agent
AGENT_TOOLS = [
    rewrite_product_query,
    delegate_to_product_search,
    query_product_field,
]


def agent_node(state: dict) -> dict:
    """Main agent node - decides what to do based on conversation state.
    
    This is the orchestrator that:
    1. Sees full conversation state (messages, search_results, cart)
    2. Calls LLM with tools to decide next action
    3. Returns response (with or without tool calls)
    
    The graph will route to tool_node if tool_calls exist, or END if not.
    """
    messages = state.get("messages", [])
    conversation_history = state.get("conversation_history", [])[::-1]
    user_message = state.get("user_message", "")
    search_results = state.get("search_results", [])
    cart = state.get("cart", [])
    primary_product = state.get("primary_product")
    product_schema = state.get("product_schema")
    trace_entry = "agent"

    logger.info(f"Agent processing. Messages: {len(messages)}, Results: {len(search_results)}, Cart: {len(cart)}, Primary: {bool(primary_product)}")

    # Build LLM context with system prompt and state summary
    system = SystemMessage(content=manager_prompt)
    
    context_parts: list[str] = []
    if search_results:
        summary = _summarise_results(search_results)
        context_parts.append(f"Search Results Available:\n{summary}")
    if cart:
        cart_summary = _summarise_cart(cart)
        context_parts.append(f"Current Cart:\n{cart_summary}")
    if primary_product:
        product_title = primary_product.get("title", "Unknown")
        context_parts.append(f"Primary Product: {product_title}\n(Use query_product_field to answer questions about variants, specs, etc.)")
    if product_schema:
        schema_fields = ", ".join(product_schema.get("properties", {}).keys())
        context_parts.append(f"Product Schema Fields: {schema_fields}")
    if conversation_history:
        context_parts.append(f"Conversation History:\n{conversation_history}")
    
    llm_messages: list = [system]
    if context_parts:
        context = SystemMessage(content="\n\n".join(context_parts))
        llm_messages.append(context)
    llm_messages.extend(messages)

    # Invoke LLM with tools
    llm = get_llm_model()
    llm_with_tools = llm.bind_tools(AGENT_TOOLS)
    response = llm_with_tools.invoke(llm_messages)

    # Log tool calls
    if response.tool_calls:
        for tc in response.tool_calls:
            logger.info(f"Agent called tool: {tc['name']}")

    # IMPORTANT: return only the new message so the add_messages reducer can append
    state_updates = {
        "messages": [response],
        "agent_trace": [trace_entry],
    }
    
    # Pass through product_schema and primary_product if they exist (for tool_node)
    if product_schema:
        state_updates["product_schema"] = product_schema
    if primary_product:
        state_updates["primary_product"] = primary_product
    
    return state_updates


def _summarise_results(results: list[dict], max_items: int = 5) -> str:
    """Create a brief text summary of search results for the LLM context."""
    lines: list[str] = []
    for i, p in enumerate(results[:max_items], 1):
        title = p.get("title", "Unknown")
        price_info = ""
        variants = p.get("variants", [])
        if variants:
            prices = [v.get("price", "") for v in variants if v.get("price")]
            if prices:
                price_info = f" - from {prices[0]}"
        lines.append(f"{i}. {title}{price_info}")
    return "\n".join(lines) if lines else "(no results)"


def _summarise_cart(cart: list[dict]) -> str:
    """Create a brief text summary of cart contents for the LLM context."""
    if not cart:
        return "Empty"
    lines: list[str] = []
    for item in cart:
        title = item.get("title", "Unknown")
        qty = item.get("quantity", 1)
        price = item.get("price", "0")
        variant = item.get("variant_title", "")
        variant_str = f" ({variant})" if variant else ""
        lines.append(f"- {title}{variant_str} x{qty} @ {price}")
    return "\n".join(lines)
