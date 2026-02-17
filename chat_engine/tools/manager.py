"""Tools available to the Manager agent."""

from __future__ import annotations

from langchain_core.tools import tool
from langchain_core.messages import HumanMessage, AIMessage

from config import get_small_llm_model
llm = get_small_llm_model()

@tool
def rewrite_product_query(user_message:str, conversation_history: list) -> str:
    """Produce a concise, search-optimised query string from conversation history adn the user's message.

    The Manager **must** call this before delegating to Product Search.
    A small, fast LLM distils the customer's intent into keywords suitable
    for Elasticsearch.

    Args:
        user_message: The user's last message asked for querying a product information.
        conversation_history: The last conversation messages (list of dicts with
                  ``role`` and ``content`` keys, or LangChain message objects).

    Returns:
        A search-optimised query string.
    """

    rewrite_prompt = f"""
        You are a search query rewriter. Given the conversation below,
        produce a SHORT, keyword-rich search query that captures what the customer wants to buy or search for.
        Output ONLY the query string — no explanation.
        The previous conversation had with user are given as: {conversation_history}
        while the latest user query is: {user_message}
        The user knows what they want to buy or search for. Don't change the user's query to change over what they asked for.
        Dont make assumptions about the user's query. Exactly what the user wants as assistance.
        Based on the user's intention and info given, produce a search query that will help the user find the product.
        The Search Query: 
    """

    result = llm.invoke(rewrite_prompt)
    return result.content.strip().strip('"').strip("'")


@tool
def delegate_to_product_search(rewritten_query: str) -> str:
    """Signal that control should pass to the Product Search agent.

    The Manager calls this after ``rewrite_product_query`` to hand off
    the search task.

    Args:
        rewritten_query: The search-optimised query string.

    Returns:
        A routing signal string consumed by the graph's conditional edges.
    """
    return f"ROUTE:product_search:{rewritten_query}"


@tool
def delegate_to_cart(action_description: str) -> str:
    """Signal that control should pass to the Cart agent.

    Args:
        action_description: A natural-language description of the cart
            operation (e.g. "add the blue dress size M").

    Returns:
        A routing signal string consumed by the graph's conditional edges.
    """
    return f"ROUTE:cart:{action_description}"
