"""Unit tests for AgentState and scoped state helpers."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from langchain_core.messages import HumanMessage, AIMessage
from chat_engine.state import (
    AgentState,
    get_product_search_state,
    get_cart_state,
)


def _make_state(**overrides) -> dict:
    """Create a minimal valid AgentState dict."""
    base = {
        "messages": [HumanMessage(content="hello"), AIMessage(content="hi there")],
        "chat_session_id": "test-session",
        "catalog_index_name": "catalog_idx",
        "description_index_name": "desc_idx",
        "rewritten_query": "blue dress",
        "product_schema": {"id": 0, "title": ""},
        "search_results": [{"title": "Result 1"}],
        "search_debug": [],
        "cart": [{"product_id": "1", "title": "Item", "quantity": 1}],
        "current_agent": "manager",
        "agent_trace": ["manager"],
        "needs_human_review": False,
    }
    base.update(overrides)
    return base


class TestGetProductSearchState:
    def test_contains_only_allowed_keys(self):
        state = _make_state()
        scoped = get_product_search_state(state)
        allowed = {"messages", "catalog_index_name", "description_index_name",
                    "rewritten_query", "product_schema"}
        assert set(scoped.keys()) == allowed

    def test_messages_contains_only_last(self):
        state = _make_state()
        scoped = get_product_search_state(state)
        assert len(scoped["messages"]) == 1

    def test_empty_messages(self):
        state = _make_state(messages=[])
        scoped = get_product_search_state(state)
        assert scoped["messages"] == []

    def test_preserves_query(self):
        state = _make_state(rewritten_query="red shirt formal")
        scoped = get_product_search_state(state)
        assert scoped["rewritten_query"] == "red shirt formal"


class TestGetCartState:
    def test_contains_only_allowed_keys(self):
        state = _make_state()
        scoped = get_cart_state(state)
        allowed = {"messages", "cart", "search_results"}
        assert set(scoped.keys()) == allowed

    def test_messages_contains_only_last(self):
        state = _make_state()
        scoped = get_cart_state(state)
        assert len(scoped["messages"]) == 1

    def test_cart_contents_preserved(self):
        cart = [{"product_id": "1"}, {"product_id": "2"}]
        state = _make_state(cart=cart)
        scoped = get_cart_state(state)
        assert len(scoped["cart"]) == 2

    def test_search_results_included(self):
        state = _make_state(search_results=[{"title": "Product A"}])
        scoped = get_cart_state(state)
        assert len(scoped["search_results"]) == 1
