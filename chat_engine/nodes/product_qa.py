"""Product QA node - answers questions using primary_product ONLY."""

from __future__ import annotations

import logging
import json
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from config import get_llm_model
from chat_engine.prompts.product_qa import PRODUCT_QA_PROMPT

logger = logging.getLogger(__name__)


def product_qa_node(state: dict) -> dict:
    """Product QA specialist - answers questions about primary_product only.
    
    This agent has ONE job:
    - Answer customer questions using primary_product data
    
    NO assumptions, NO guesses, ONLY facts from primary_product.
    """
    messages = state.get("messages", [])
    primary_product = state.get("primary_product")
    user_message = state.get("user_message", "")
    
    logger.info(f"Product QA processing: {user_message}")
    
    if not primary_product:
        logger.warning("Product QA called but no primary_product available")
        return {
            "messages": [AIMessage(content="I don't have a product loaded. Please search for a product first.")],
            "bot_response": "I don't have a product loaded. Please search for a product first.",
            "current_agent": None,
            "agent_trace": ["product_qa"],
        }
    
    # Build context with primary product
    product_context = f"""
PRIMARY PRODUCT:
{json.dumps(primary_product, indent=2)}

Customer Question: {user_message}
"""
    
    llm_messages = [
        SystemMessage(content=PRODUCT_QA_PROMPT),
        AIMessage(content=product_context),
        HumanMessage(content=user_message),
    ]
    
    # Get answer from LLM
    llm = get_llm_model()
    response = llm.invoke(llm_messages)
    response_text = response.content.strip()
    
    logger.info(f"Product QA answered: {response_text[:100]}...")
    
    return {
        "messages": [response],
        "bot_response": response_text,
        "current_agent": None,  # Return to main flow
        "agent_trace": ["product_qa"],
    }
