"""Tool execution node - executes tool calls from the agent."""

from __future__ import annotations

import logging

from langchain_core.messages import ToolMessage

from chat_engine.tools.manager import (
    rewrite_product_query,
    delegate_to_product_search,
    delegate_to_cart,
)
from chat_engine.tools.product_context import (
    query_product_field,
)

logger = logging.getLogger(__name__)

# Map tool names to tool functions
TOOLS_BY_NAME = {
    "rewrite_product_query": rewrite_product_query,
    "delegate_to_product_search": delegate_to_product_search,
    "delegate_to_cart": delegate_to_cart,
    "query_product_field": query_product_field,
}


def tool_node(state: dict) -> dict:
    """Execute tool calls from the agent's last message.
    
    Standard LangGraph pattern:
    1. Extract tool_calls from last AIMessage
    2. Execute each tool
    3. Return ToolMessage results
    4. Update routing state based on delegation tools
    """
    messages = state.get("messages", [])
    last_message = messages[-1] if messages else None
    
    if not last_message or not hasattr(last_message, "tool_calls"):
        logger.warning("tool_node called but no tool_calls found")
        return {"messages": []}
    
    tool_messages: list[ToolMessage] = []
    user_message = state.get("user_message")
    conversation_history = state.get("conversation_history")
    rewritten_query = state.get("rewritten_query")
    next_agent = None
    primary_product = state.get("primary_product")
    search_turn_count = state.get("search_turn_count", 0)
    
    for tool_call in last_message.tool_calls:
        name = tool_call["name"]
        tool_call_id = tool_call["id"]
        
        logger.info(f"Executing tool: {name}")
        
        if name == "rewrite_product_query":
            # Execute query rewriting
            result = rewrite_product_query.invoke({"user_message": user_message, "conversation_history": conversation_history})
            rewritten_query = result
            tool_messages.append(
                ToolMessage(
                    content=f"Query rewritten to: {result}",
                    tool_call_id=tool_call_id,
                )
            )
            
        elif name == "delegate_to_product_search":
            # Set routing to product search
            next_agent = "product_search"
            # Ensure query is rewritten
            if not rewritten_query:
                logger.warning("delegate_to_product_search without rewrite - doing it now")
                rewritten_query = rewrite_product_query.invoke({"user_message": user_message, "conversation_history": conversation_history})
            tool_messages.append(
                ToolMessage(
                    content=f"Delegating to Product Search with query: {rewritten_query}",
                    tool_call_id=tool_call_id,
                )
            )
            logger.info(f"Search turn count: {search_turn_count}")
            
        elif name == "delegate_to_cart":
            # Set routing to cart
            next_agent = "cart"
            tool_messages.append(
                ToolMessage(
                    content="Delegating to Cart agent",
                    tool_call_id=tool_call_id,
                )
            )
            
        elif name == "query_product_field":
            # Query a field from the primary product
            result = query_product_field.invoke({
                "primary_product": primary_product or {},
            })
            tool_messages.append(
                ToolMessage(
                    content=result,
                    tool_call_id=tool_call_id,
                )
            )
    
    # IMPORTANT: return only the new ToolMessages so the add_messages reducer can append
    state_updates = {"messages": tool_messages, "agent_trace": ["tool_node"]}
    
    if rewritten_query:
        state_updates["rewritten_query"] = rewritten_query
    
    if primary_product is not None:
        state_updates["primary_product"] = primary_product
    
    # Always update search_turn_count
    state_updates["search_turn_count"] = search_turn_count
    
    if next_agent:
        state_updates["current_agent"] = next_agent
    
    return state_updates
