"""Main agent node - greeter and router ONLY. NO product knowledge."""

from __future__ import annotations

import logging
from langchain_core.messages import HumanMessage, AIMessage

from config import get_llm_model
from chat_engine.prompts.main_agent import MAIN_AGENT_PROMPT

logger = logging.getLogger(__name__)


def main_agent_node(state: dict) -> dict:
    """Main agent - greets users and routes to specialists.
    
    This agent has NO product knowledge and makes NO assumptions.
    It only:
    1. Greets customers
    2. Understands intent
    3. Routes to specialists
    
    Returns routing instructions for the graph.
    """
    messages = state.get("messages", [])
    user_message = state.get("user_message", "")
    turn_count = state.get("conversation_turn_count", 0)
    agent_trace = state.get("agent_trace", [])
    search_results = state.get("search_results", [])
    bot_response = state.get("bot_response")

    logger.info(f"Main agent processing: {user_message} (turn {turn_count + 1})")

    if agent_trace and agent_trace[-1] in {"product_search", "product_qa", "cart"}:
        prior = agent_trace[-1]
        if prior == "product_search":
            if not search_results:
                final_text = "I couldn't find any matching products. Could you share a bit more detail (brand, budget, or category)?"
            else:
                lines = []
                for i, p in enumerate(search_results[:3], start=1):
                    title = p.get("title") or p.get("name") or "Untitled"
                    lines.append(f"{i}. {title}")
                final_text = "Here are the top matches I found:\n" + "\n".join(lines)
        else:
            final_text = bot_response or ""
            if not final_text:
                final_text = "Done."

        return {
            "messages": [AIMessage(content=final_text)],
            "current_agent": None,
            "bot_response": final_text,
            "agent_trace": ["main_agent"],
            "conversation_turn_count": turn_count + 1,
        }

    # Build context
    llm_messages = [AIMessage(content=MAIN_AGENT_PROMPT)]
    llm_messages.extend(messages[-10:])  # Last 10 messages for context
    
    # Get routing decision from LLM
    llm = get_llm_model()
    response = llm.invoke(llm_messages)
    response_text = response.content.strip()
    
    logger.info(f"Main agent response: {response_text}")
    
    # Parse routing command
    next_node = None
    bot_response = response_text
    
    if "ROUTE:search" in response_text:
        next_node = "product_search"
        bot_response = "Let me search for that..."
    elif "ROUTE:qa" in response_text:
        next_node = "product_qa"
        bot_response = None  # QA will provide answer
    elif "ROUTE:cart" in response_text:
        next_node = "cart"
        bot_response = None  # Cart will provide answer
    
    return {
        "messages": [response] if not next_node else [],
        "current_agent": next_node,
        "bot_response": bot_response,
        "agent_trace": ["main_agent"],
        "conversation_turn_count": turn_count + 1,
    }
