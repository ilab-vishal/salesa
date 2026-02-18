"""LangGraph construction for new 4-node architecture.

Clean separation:
1. main_agent - greeter and router
2. product_search - finds products, sets primary
3. product_qa - answers questions about primary product
4. cart - cart operations
"""

from __future__ import annotations

from langgraph.graph import StateGraph, START, END
from chat_engine.state import AgentState
from chat_engine.nodes import(
    main_agent_node,
    product_qa_node,
    cart_node,
)

def build_graph():
    """Build the agentic 3-node graph.
    
    Flow:
    START → main_agent (coordinator)
    main_agent → (product_qa | cart | END)
    product_qa → main_agent (product expert with autonomous search)
    cart → main_agent (cart operations)
    
    product_qa autonomously uses search_products tool when needed.
    """
    
    graph = StateGraph(AgentState)
    
    # Add all nodes
    graph.add_node("main_agent", main_agent_node)
    graph.add_node("product_qa", product_qa_node)
    graph.add_node("cart", cart_node)
    
    # Start at main agent
    graph.add_edge(START, "main_agent")
    
    # Main agent routes to specialists or ends
    graph.add_conditional_edges(
        "main_agent",
        _route_main_agent,
        {
            "product_qa": "product_qa",
            "cart": "cart",
            "__end__": END,
        }
    )
    
    # Specialists return to main_agent to deliver final response
    graph.add_edge("product_qa", "main_agent")
    graph.add_edge("cart", "main_agent")
    
    return graph.compile()


def _route_main_agent(state: AgentState) -> str:
    """Route based on main agent's decision.

    Main agent sets 'current_agent' field to indicate routing.
    If None → conversation is complete, deliver response and end.
    If set → route to that specialist.
    """
    current_agent = state.get("current_agent")

    if current_agent == "product_qa":
        return "product_qa"
    elif current_agent == "cart":
        return "cart"
    else:
        # No routing needed, end turn
        return "__end__"
