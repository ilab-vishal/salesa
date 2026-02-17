"""Cart node — manages the shopping cart."""

from __future__ import annotations

import logging

from langchain_core.messages import AIMessage, SystemMessage

from config import get_llm_model
from chat_engine.state import get_cart_state
from chat_engine.prompts import cart_prompt
from chat_engine.tools.cart import (
    add_to_cart,
    remove_from_cart,
    update_cart_quantity,
    view_cart,
)

logger = logging.getLogger(__name__)

_CART_TOOLS = [add_to_cart, remove_from_cart, update_cart_quantity, view_cart]


def cart_node(state: dict) -> dict:
    """Run the Cart agent - execute cart operations and return updated cart.

    This is a specialist agent with clear cart management tasks:
    1. Receive instruction from Manager (via last AI message)
    2. Parse instruction and execute cart operation
    3. Return updated cart to Manager

    Uses LLM with tools to interpret Manager's natural language instruction
    and call the appropriate cart tool.
    """
    scoped = get_cart_state(state)
    trace_entry = "cart"

    cart = list(scoped.get("cart", []))
    search_results = scoped.get("search_results", [])
    messages = scoped.get("messages", [])

    # Extract Manager's instruction from the last AI message
    instruction = ""
    if messages:
        for msg in reversed(messages):
            if isinstance(msg, AIMessage) and msg.content:
                instruction = msg.content
                break

    logger.info(f"Cart agent received instruction: '{instruction[:100]}'")

    # Build LLM context with available products and current cart
    system = SystemMessage(content=cart_prompt)
    context = AIMessage(
        content=(
            f"Manager instruction: {instruction}\n\n"
            f"Current cart: {cart}\n\n"
            f"Available products from recent search:\n"
            + "\n".join([f"- {p.get('title', 'unknown')} (ID: {p.get('_id', 'N/A')})" 
                        for p in search_results[:10]])
        )
    )

    llm = get_llm_model()
    llm_with_tools = llm.bind_tools(_CART_TOOLS)
    response = llm_with_tools.invoke([system, context])

    # Execute tool calls to update cart
    updated_cart = cart
    if response.tool_calls:
        for tc in response.tool_calls:
            name = tc["name"]
            args = tc["args"]
            logger.info(f"Cart executing: {name}")

            if name == "add_to_cart":
                result = add_to_cart.invoke({
                    "cart": updated_cart,
                    "product_id": args.get("product_id", ""),
                    "title": args.get("title", ""),
                    "variant_title": args.get("variant_title", ""),
                    "quantity": args.get("quantity", 1),
                    "price": args.get("price", "0"),
                    "currency": args.get("currency", ""),
                })
                updated_cart = result.get("cart", updated_cart)

            elif name == "remove_from_cart":
                result = remove_from_cart.invoke({
                    "cart": updated_cart,
                    "product_id": args.get("product_id", ""),
                    "variant_title": args.get("variant_title", ""),
                })
                updated_cart = result.get("cart", updated_cart)

            elif name == "update_cart_quantity":
                result = update_cart_quantity.invoke({
                    "cart": updated_cart,
                    "product_id": args.get("product_id", ""),
                    "variant_title": args.get("variant_title", ""),
                    "new_quantity": args.get("new_quantity", 1),
                })
                updated_cart = result.get("cart", updated_cart)

            elif name == "view_cart":
                # Just return current cart, no modification needed
                pass
    else:
        logger.warning("Cart agent didn't call any tools - returning cart unchanged")

    logger.info(f"Cart updated. Items: {len(updated_cart)}")

    return {
        "cart": updated_cart,
        "current_agent": None,  # Clear delegation flag, return to agent
        "agent_trace": [trace_entry],
    }
