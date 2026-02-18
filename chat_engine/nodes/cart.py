"""Cart node - handles cart operations."""

from __future__ import annotations

import logging
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from config import get_llm_model
from chat_engine.tools.cart import add_to_cart, remove_from_cart, update_cart_quantity, view_cart

logger = logging.getLogger(__name__)

CART_PROMPT = """You are a cart management specialist.

Your job is to execute cart operations based on customer requests.

Available operations:
- add_to_cart(product_id, variant_id, title, variant_title, quantity, price, currency)
- remove_from_cart(product_id, variant_id)
- update_cart_quantity(product_id, variant_id, new_quantity)
- view_cart()

You have access to:
- Current cart contents
- Available products from recent search (with IDs and variant details)

Parse the customer's request and execute the appropriate cart operation.

Examples:

User: "add to cart"
You: Call add_to_cart with the primary product details (use variant_id from product)

User: "add the second one"
You: Call add_to_cart with search_results[1] details (use variant_id from that product)

User: "remove airpods"
You: Call remove_from_cart with matching product_id and variant_id

User: "change quantity to 3"
You: Call update_cart_quantity with new_quantity=3 (use variant_id)

IMPORTANT: Always include variant_id in all cart operations. Extract variant_id from the product data.
"""

CART_TOOLS = [add_to_cart, remove_from_cart, update_cart_quantity, view_cart]


def cart_node(state: dict) -> dict:
    """Cart specialist - executes cart operations.
    
    Flow:
    1. Receive cart operation request
    2. Parse intent
    3. Execute appropriate cart tool
    4. Return updated cart
    """
    user_message = state.get("user_message", "")
    cart = list(state.get("cart", []))
    search_results = state.get("search_results", [])
    primary_product = state.get("primary_product")
    
    logger.info(f"Cart processing: {user_message}")
    
    # Build context with variant information
    def format_product_with_variants(product, index=None):
        if not product:
            return "No product"
        
        title = product.get('title', 'Unknown')
        product_id = product.get('id') or product.get('_id', 'N/A')
        
        # Extract variant information
        variants = []
        if 'variants' in product and product['variants']:
            for i, variant in enumerate(product['variants']):
                variant_id = variant.get('id', f'variant_{i}')
                variant_title = variant.get('title', 'No title')
                price = variant.get('price', '0.00')
                inventory = variant.get('inventory_quantity', 0)
                variants.append(f"  - Variant {i+1}: {variant_title} (ID: {variant_id}, Price: ${price}, Stock: {inventory})")
        
        prefix = f"{index+1}. " if index is not None else ""
        variant_info = "\n".join(variants) if variants else "  - No variants available"
        
        return f"{prefix}{title} (Product ID: {product_id})\n{variant_info}"
    
    context_parts = [
        f"Current Cart: {cart}",
        "",
        f"Primary Product:",
        format_product_with_variants(primary_product),
        "",
        "Available from Recent Search:"
    ]
    
    for i, product in enumerate(search_results[:5]):
        context_parts.append(format_product_with_variants(product, i))
    
    context_parts.append(f"\nCustomer Request: {user_message}")
    
    context = "\n".join(context_parts)
    
    llm_messages = [
        SystemMessage(content=CART_PROMPT),
        AIMessage(content=context),
        HumanMessage(content=user_message),
    ]
    
    # Get cart operation from LLM
    llm = get_llm_model()
    llm_with_tools = llm.bind_tools(CART_TOOLS)
    response = llm_with_tools.invoke(llm_messages)
    
    updated_cart = cart
    operation_result = "Cart operation completed"
    
    # Execute tool calls
    if response.tool_calls:
        for tc in response.tool_calls:
            name = tc["name"]
            args = tc["args"]
            logger.info(f"Cart executing: {name}")
            
            if name == "add_to_cart":
                result = add_to_cart.invoke({
                    "cart": updated_cart,
                    **args
                })
                updated_cart = result.get("cart", updated_cart)
                operation_result = result.get("message", "Added to cart")
                
            elif name == "remove_from_cart":
                result = remove_from_cart.invoke({
                    "cart": updated_cart,
                    **args
                })
                updated_cart = result.get("cart", updated_cart)
                operation_result = result.get("message", "Removed from cart")
                
            elif name == "update_cart_quantity":
                result = update_cart_quantity.invoke({
                    "cart": updated_cart,
                    **args
                })
                updated_cart = result.get("cart", updated_cart)
                operation_result = result.get("message", "Quantity updated")
                
            elif name == "view_cart":
                result = view_cart.invoke({"cart": updated_cart})
                operation_result = result.get("message", "Viewing cart")
    
    logger.info(f"Cart updated. Items: {len(updated_cart)}")
    
    return {
        "cart": updated_cart,
        "messages": [AIMessage(content=operation_result)],
        "bot_response": operation_result,
        "current_agent": None,  # Return to main flow
        "agent_trace": ["cart"],
    }
