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
from chat_engine.nodes.main_agent import main_agent_node
from chat_engine.nodes.new_product_search import product_search_node
from chat_engine.nodes.product_qa import product_qa_node
from chat_engine.nodes.new_cart import cart_node


def build_graph():
    """Build the clean 4-node graph.
    
    Flow:
    START → main_agent
    main_agent → routes to specialist OR END
    specialist → main_agent (present results)
    main_agent → END
    """
    
    graph = StateGraph(AgentState)
    
    # Add all 4 nodes
    graph.add_node("main_agent", main_agent_node)
    graph.add_node("product_search", product_search_node)
    graph.add_node("product_qa", product_qa_node)
    graph.add_node("cart", cart_node)
    
    # Start at main agent
    graph.add_edge(START, "main_agent")
    
    # Main agent routes to specialists or ends
    graph.add_conditional_edges(
        "main_agent",
        _route_main_agent,
        {
            "product_search": "product_search",
            "product_qa": "product_qa",
            "cart": "cart",
            "__end__": END,
        }
    )
    
    # All specialists return to main agent for presentation
    graph.add_edge("product_search", "main_agent")
    graph.add_edge("product_qa", "main_agent")
    graph.add_edge("cart", "main_agent")
    
    return graph.compile()


def _route_main_agent(state: AgentState) -> str:
    """Route based on main agent's decision.
    
    Main agent sets 'current_agent' field to indicate routing.
    If None → conversation is complete, END
    If set → route to that specialist
    """
    current_agent = state.get("current_agent")
    
    if current_agent == "product_search":
        return "product_search"
    elif current_agent == "product_qa":
        return "product_qa"
    elif current_agent == "cart":
        return "cart"
    else:
        # No routing needed, end turn
        return "__end__"
