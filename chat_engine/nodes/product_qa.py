"""Product QA node - autonomous product expert with search capability."""

from __future__ import annotations

import logging
import json
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from config import get_llm_model
from chat_engine.prompts.product_qa import PRODUCT_QA_PROMPT
from chat_engine.tools.product_search import search_products

logger = logging.getLogger(__name__)


# Maximum tool calls allowed per turn to prevent loops
MAX_TOOL_CALLS_PER_TURN = 1

def product_qa_node(state: dict) -> dict:
    """Product QA specialist - autonomous product expert.
    
    Intelligently decides when to search for products vs answering from loaded data.
    Uses search_products tool autonomously when needed.
    Updates state with search results and primary_product.
    
    Stopping Criteria:
    - Max 1 search per turn
    - Won't search if already has relevant results
    - Always returns with task_completed=True
    """
    messages = state.get("messages", [])
    primary_product = state.get("primary_product")
    search_results = state.get("search_results", [])
    user_message = state.get("user_message", "")
    catalog_index = state.get("catalog_index_name", "")
    description_index = state.get("description_index_name", "")
    tool_call_count = state.get("tool_call_count", 0)
    agent_trace = state.get("agent_trace", [])
    
    logger.info(f"Product QA processing: {user_message} (tool_calls: {tool_call_count})")
    
    # STOPPING CRITERIA 1: Prevent excessive tool calls
    if tool_call_count >= MAX_TOOL_CALLS_PER_TURN:
        logger.warning(f"Product QA hit max tool calls ({MAX_TOOL_CALLS_PER_TURN}), answering from available data")
        if primary_product:
            fallback_response = f"Based on the {primary_product.get('title', 'product')} I have loaded, how can I help you?"
        else:
            fallback_response = "I've already searched. Could you rephrase your request or provide more specific details?"
        
        return {
            "messages": [AIMessage(content=fallback_response)],
            "bot_response": fallback_response,
            "current_agent": None,
            "agent_trace": agent_trace + ["product_qa", "[LIMIT_HIT]"],
            "task_completed": True,
            "tool_call_count": tool_call_count,
        }
    
    # Build context with stopping criteria info
    context_parts = []
    
    if primary_product:
        context_parts.append(f"PRIMARY PRODUCT (currently loaded):\n{json.dumps(primary_product, indent=2)}")
    else:
        context_parts.append("PRIMARY PRODUCT: None (no product currently loaded)")
    
    if search_results:
        context_parts.append(f"\nRECENT SEARCH RESULTS: {len(search_results)} products")
        for i, result in enumerate(search_results[:3], 1):
            title = result.get("title", "Unknown")
            context_parts.append(f"{i}. {title}")
    
    # STOPPING CRITERIA 2: Inform LLM about tool usage limits
    context_parts.append(f"\nTool calls used this turn: {tool_call_count}/{MAX_TOOL_CALLS_PER_TURN}")
    if tool_call_count >= MAX_TOOL_CALLS_PER_TURN:
        context_parts.append("⚠️ IMPORTANT: You have reached the maximum tool calls for this turn. Answer from available data only.")
    
    context_parts.append(f"\nCustomer Question: {user_message}")
    context = "\n".join(context_parts)
    
    llm_messages = [
        SystemMessage(content=PRODUCT_QA_PROMPT),
        AIMessage(content=context),
        HumanMessage(content=user_message),
    ]
    
    # Get LLM decision with tool binding (only if under limit)
    llm = get_llm_model()
    
    # STOPPING CRITERIA 3: Only bind tools if under limit
    if tool_call_count < MAX_TOOL_CALLS_PER_TURN:
        llm_with_tools = llm.bind_tools([search_products])
        response = llm_with_tools.invoke(llm_messages)
    else:
        # Force answer without tools
        response = llm.invoke(llm_messages)
    
    # Check if LLM wants to use search tool
    if response.tool_calls:
        for tool_call in response.tool_calls:
            if tool_call["name"] == "search_products":
                logger.info(f"Product QA autonomously searching for: {user_message}")
                
                # Execute search
                search_result = search_products.invoke({
                    "user_message": user_message,
                    "catalog_index_name": catalog_index,
                    "description_index_name": description_index,
                })
                
                # Track tool usage in trace
                updated_trace = agent_trace + ["product_qa", "[TOOL:search_products]"]
                
                search_results = search_result.get("results", [])[:5]
                search_debug = search_result.get("debug", [])
                
                # Update primary product to best match
                if search_results:
                    primary_product = search_results[0]
                    logger.info(f"Product QA found {len(search_results)} results, set primary: {primary_product.get('title', 'N/A')}")
                    
                    # Build response about search results
                    response_lines = [f"I found {len(search_results)} products matching your request:\n"]
                    for i, product in enumerate(search_results[:3], 1):
                        title = product.get("title", "Unknown")
                        price = product.get("price", "N/A")
                        desc = product.get("description", "")[:100]
                        response_lines.append(f"{i}. **{title}** - ${price}")
                        if desc:
                            response_lines.append(f"   {desc}...")
                    
                    response_lines.append("\nWould you like details about any of these?")
                    response_text = "\n".join(response_lines)
                else:
                    logger.info("Product QA search returned no results")
                    response_text = (
                        "I couldn't find any matching products for your request. "
                        "Could you provide more details like brand, category, or specific features?"
                    )
                    primary_product = None
                
                return {
                    "messages": [AIMessage(content=response_text)],
                    "bot_response": response_text,
                    "search_results": search_results,
                    "primary_product": primary_product,
                    "search_debug": search_debug,
                    "current_agent": None,
                    "agent_trace": updated_trace,
                    "task_completed": True,  # Task complete after search
                    "tool_call_count": tool_call_count + 1,  # Increment counter
                }
    
    # No tool call - LLM answered directly from context
    response_text = response.content.strip()
    logger.info(f"Product QA answered from context: {response_text[:100]}...")
    
    return {
        "messages": [response],
        "bot_response": response_text,
        "current_agent": None,
        "agent_trace": agent_trace + ["product_qa"],
        "task_completed": True,  # Task complete after answering
        "tool_call_count": tool_call_count,  # No increment, no tool used
    }
