"""Agent state definition and scoped state helpers for Salesa.

This module defines the shared AgentState (the "ledger") and provides
scoped state slices so sub-agents only see the fields they need.

Separated from langgraph_build.py to avoid circular imports.
"""

from __future__ import annotations

import operator

from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """The shared ledger that all agents read from / write to.

    The Manager has full access.  Sub-agents receive scoped slices via
    ``get_product_search_state`` and ``get_cart_state``.
    """

    messages: Annotated[list, add_messages]
    """Last 20 LangChain message objects from the current chat session."""

    chat_session_id: str
    """UUID of the current chat session."""

    catalog_index_name: str
    """Elasticsearch product catalog index name (text search)."""

    description_index_name: str
    """Elasticsearch product description index name (similarity search)."""

    rewritten_query: str | None
    """Manager-generated search query derived from conversation context."""

    product_schema: dict | None
    """Parsed ``schemas/product.json`` — the shape of a product document."""

    search_results: list[dict]
    """Latest hybrid-search results returned by Product Search."""

    search_debug: list[dict]
    """Log of search iterations (query, result count, refinement reason)."""

    primary_product: dict | None
    """The current product being discussed - used for follow-up questions about variants, details, etc."""

    cart: list[dict]
    """Cart items: product_id, title, variant_title, quantity, price, currency."""

    current_agent: str | None
    """Which agent should run next: ``product_search``, ``cart``, or None."""

    agent_trace: Annotated[list[str], operator.add]
    """Ordered list of nodes that have run, appended to by each node."""

    needs_human_review: bool
    """Escalation flag — set by any agent when human attention is needed."""

    conversation_history: list[dict]
    """Full conversation history."""

    user_message: str
    """User's last message."""

    bot_response: str
    """Assistant's last message."""

    search_turn_count: int
    """Number of times Product Search has been delegated to in this turn (prevents loops)."""

    conversation_turn_count: int
    """Total number of agent turns in this conversation (prevents infinite loops)."""

    task_completed: bool
    """Flag indicating if the current task has been completed by a specialist."""

    tool_call_count: int
    """Number of tool calls made in current turn (prevents excessive tool usage)."""


# ---------------------------------------------------------------------------
# Scoped state helpers
# ---------------------------------------------------------------------------

def get_product_search_state(state: AgentState) -> dict:
    """Return only the fields Product Search is allowed to see.

    The ``messages`` slice contains just the last Manager instruction
    (the final message) so the sub-agent has task context without the
    full conversation history.
    """
    last_message = state["messages"][-1:] if state.get("messages") else []
    return {
        "messages": last_message,
        "catalog_index_name": state.get("catalog_index_name", ""),
        "description_index_name": state.get("description_index_name", ""),
        "rewritten_query": state.get("rewritten_query"),
        "product_schema": state.get("product_schema"),
    }


def get_cart_state(state: AgentState) -> dict:
    """Return only the fields Cart Agent is allowed to see.

    Includes ``search_results`` so the cart agent can reference known products.
    """
    last_message = state["messages"][-1:] if state.get("messages") else []
    return {
        "messages": last_message,
        "cart": state.get("cart", []),
        "search_results": state.get("search_results", []),
    }
