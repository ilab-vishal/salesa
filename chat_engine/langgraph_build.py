"""LangGraph graph construction for Salesa.

This module builds the compiled LangGraph for the Salesa multi-agent system.
The state definition lives in chat_engine.state to avoid circular imports.
"""

from __future__ import annotations

from langgraph.graph import StateGraph, START, END
from chat_engine.state import AgentState
from chat_engine.nodes.agent import agent_node
from chat_engine.nodes.tools import tool_node
from chat_engine.nodes import product_search_node, cart_node


# ---------------------------------------------------------------------------
# Graph construction  (nodes are imported lazily to avoid circular imports)
# ---------------------------------------------------------------------------

def build_graph():
    """Construct and compile the Salesa StateGraph using standard agent pattern.
    
    Flow:
    - START -> agent (LLM with tools)
    - agent -> tool_node (if tool_calls) OR delegate to specialist OR END
    - tool_node -> agent (loop back for next decision)
    - product_search -> agent (return results)
    - cart -> agent (return updated cart)
    """

    graph = StateGraph(AgentState)

    # Add nodes
    graph.add_node("agent", agent_node)
    graph.add_node("tool_node", tool_node)
    graph.add_node("product_search", product_search_node)
    graph.add_node("cart", cart_node)

    # Start at agent
    graph.add_edge(START, "agent")
    
    # Agent decides: call tools, delegate to specialist, or end
    graph.add_conditional_edges(
        "agent", 
        _route_agent,
        {
            "tool_node": "tool_node",
            "product_search": "product_search",
            "cart": "cart",
            "__end__": END,
        }
    )
    
    # Tool node always loops back to agent
    graph.add_edge("tool_node", "agent")
    
    # Specialists return to agent
    graph.add_edge("product_search", "agent")
    graph.add_edge("cart", "agent")

    return graph.compile()


def _route_agent(state: AgentState) -> str:
    """Route agent based on tool calls and delegation state.
    
    Standard LangGraph agent pattern:
    1. If last message has tool_calls -> execute them in tool_node
    2. If current_agent is set to specialist -> delegate to that specialist
    3. Otherwise -> END (conversation turn complete)
    
    RECURSION GUARD: If we've already searched once this turn, block NEW search delegations.
    
    Returns: "tool_node", "product_search", "cart", or "__end__"
    """
    messages = state.get("messages", [])
    search_turn_count = state.get("search_turn_count", 0)
    current_agent = state.get("current_agent")
    
    # Check if we're in the middle of executing a delegation
    if current_agent == "product_search":
        return "product_search"
    elif current_agent == "cart":
        return "cart"
    
    # Check if agent called tools
    if messages:
        last_message = messages[-1]
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            # RECURSION GUARD: If we've already searched once, block delegate_to_product_search
            if search_turn_count >= 1:
                # Check if any tool call is delegate_to_product_search
                for tc in last_message.tool_calls:
                    if tc.get("name") == "delegate_to_product_search":
                        # Block this - force END instead
                        return "__end__"
            # Allow other tools to execute
            return "tool_node"
    
    # No tools, no delegation -> end conversation turn
    return "__end__"
