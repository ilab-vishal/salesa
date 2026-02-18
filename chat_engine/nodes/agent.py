"""Main agent node - greeter and router ONLY. NO product knowledge."""

from __future__ import annotations

import logging
from langchain_core.messages import HumanMessage, AIMessage

from config import get_llm_model
from chat_engine.prompts.main_agent import MAIN_AGENT_PROMPT

logger = logging.getLogger(__name__)


def main_agent_node(state: dict) -> dict:
    """Main agent - greets users, routes to specialists, and delivers final responses.
    
    This agent has NO product knowledge and makes NO assumptions.
    It:
    1. Greets customers
    2. Understands intent and routes to specialists
    3. Receives results from specialists and delivers final response to user
    
    Returns routing instructions for the graph.
    """
    messages = state.get("messages", [])
    user_message = state.get("user_message", "")
    turn_count = state.get("conversation_turn_count", 0)
    agent_trace = state.get("agent_trace", [])
    search_results = state.get("search_results", [])
    bot_response = state.get("bot_response")

    task_completed = state.get("task_completed", False)
    
    logger.info(f"Main agent processing: {user_message} (turn {turn_count + 1}, task_completed: {task_completed}, trace: {agent_trace})")

    # STOPPING CRITERIA 1: If task is completed by specialist, ALWAYS deliver and end
    # This must be checked FIRST before any routing logic
    if task_completed:
        prior_specialist = agent_trace[-1] if agent_trace else "unknown"
        logger.info(f"Task completed by {prior_specialist}, delivering final response")
        
        # Deliver the specialist's result
        final_text = bot_response or ""
        
        # If no text, use a fallback
        if not final_text:
            final_text = "Done."
        
        # STOPPING CRITERIA 2: Always end turn after specialist completes
        return {
            "messages": [AIMessage(content=final_text)],
            "current_agent": None,  # End turn
            "bot_response": final_text,
            "agent_trace": agent_trace + ["main_agent"],
            "conversation_turn_count": turn_count + 1,
            "task_completed": False,  # Reset for next turn
            "tool_call_count": 0,  # Reset tool counter for next turn
        }
    
    # Fresh request: route to appropriate specialist or respond directly
    llm_messages = [AIMessage(content=MAIN_AGENT_PROMPT)]
    llm_messages.extend(messages[-10:])  # Last 10 messages for context
    
    # Get routing decision from LLM
    llm = get_llm_model()
    response = llm.invoke(llm_messages)
    response_text = response.content.strip()
    
    logger.info(f"Main agent response: {response_text}")
    
    next_node = None
    bot_response = response_text
    
    if "ROUTE:qa" in response_text:
        next_node = "product_qa"
        bot_response = None  # Product QA will handle it
    elif "ROUTE:cart" in response_text:
        next_node = "cart"
        bot_response = None  # Cart will handle it
    
    # If no routing command, deliver response directly and end
    if not next_node:
        return {
            "messages": [AIMessage(content=response_text)],
            "current_agent": None,
            "bot_response": response_text,
            "agent_trace": agent_trace + ["main_agent"],
            "conversation_turn_count": turn_count + 1,
            "task_completed": False,
            "tool_call_count": 0,
        }
    
    # Route to specialist
    return {
        "messages": [],
        "current_agent": next_node,
        "bot_response": bot_response,
        "agent_trace": agent_trace + ["main_agent"],  # Append, don't replace
        "conversation_turn_count": turn_count + 1,
        "task_completed": False,  # Task not yet completed
        "tool_call_count": 0,  # Reset tool counter for new task
    }
