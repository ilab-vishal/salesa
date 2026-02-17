"""Manager node — orchestrates conversation and delegates to sub-agents."""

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

logger = logging.getLogger(__name__)

_MANAGER_TOOLS = [rewrite_product_query, delegate_to_product_search, delegate_to_cart]


def manager_node(state: dict) -> dict:
    """Run the Manager agent - orchestrate conversation and delegate to specialists.

    Clean agentic pattern:
    1. Manager sees full state (messages, search_results, cart)
    2. Manager decides: converse, delegate to Product Search, or delegate to Cart
    3. Specialists execute and return results
    4. Manager presents results to customer
    5. Conversation ends naturally
    """
    messages = state.get("messages", [])
    search_results = state.get("search_results", [])
    cart = state.get("cart", [])
    trace: list[str] = list(state.get("agent_trace", []))
    trace.append("manager")

    logger.info(f"Manager processing turn. Messages: {len(messages)}, Results: {len(search_results)}, Cart: {len(cart)}")

    # Build LLM context with system prompt and state summary
    system = SystemMessage(content=manager_prompt)
    
    context_parts: list[str] = []
    if search_results:
        summary = _summarise_results(search_results)
        context_parts.append(f"Search Results Available:\n{summary}")
    if cart:
        cart_summary = _summarise_cart(cart)
        context_parts.append(f"Current Cart:\n{cart_summary}")
    
    llm_messages: list = [system]
    if context_parts:
        context = SystemMessage(content="\n\n".join(context_parts))
        llm_messages.append(context)
    llm_messages.extend(messages)

    # Invoke LLM with tools (delegation) OR with no tools (presentation)
    llm = get_llm_model()
    llm_with_tools = llm.bind_tools(_MANAGER_TOOLS)
    response = llm_with_tools.invoke(llm_messages)

    # Process tool calls to determine next agent
    rewritten_query = state.get("rewritten_query")
    next_agent = "manager"  # Default: end conversation turn

    if response.tool_calls:
        for tc in response.tool_calls:
            name = tc["name"]
            args = tc["args"]
            logger.info(f"Manager called tool: {name}")

            if name == "rewrite_product_query":
                rewritten_query = rewrite_product_query.invoke({"messages": messages})
                logger.info(f"Rewritten query: {rewritten_query}")

            elif name == "delegate_to_product_search":
                if not rewritten_query:
                    logger.warning("delegate_to_product_search called without rewrite - doing it now")
                    rewritten_query = rewrite_product_query.invoke({"messages": messages})
                next_agent = "product_search"

            elif name == "delegate_to_cart":
                next_agent = "cart"

    # Append Manager's response to conversation.
    # If we already have search results but the LLM returned tool calls / empty content,
    # force a tool-free pass that presents the results so the Workflow can extract text.
    updated_messages = list(messages)
    if response.content:
        updated_messages.append(AIMessage(content=response.content))
    elif search_results and next_agent == "manager":
        presenter_system = SystemMessage(
            content=(
                manager_prompt
                + "\n\nYou already have search results in state. Present them to the customer now. "
                + "Do NOT call any tools."
            )
        )
        presenter_messages: list = [presenter_system]
        if context_parts:
            presenter_messages.append(SystemMessage(content="\n\n".join(context_parts)))
        presenter_messages.extend(messages)
        presenter_response = llm.invoke(presenter_messages)
        if getattr(presenter_response, "content", None):
            updated_messages.append(AIMessage(content=presenter_response.content))

    logger.info(f"Manager routing to: {next_agent}")

    # Prepare state updates
    state_updates = {
        "messages": updated_messages,
        "rewritten_query": rewritten_query,
        "current_agent": next_agent,
        "agent_trace": trace,
    }

    # Clear search_results when delegating to Product Search (prevent stale results)
    if next_agent == "product_search":
        state_updates["search_results"] = []
        state_updates["search_debug"] = []
        logger.info("Cleared search_results before delegating to Product Search")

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
