"""Tools for managing product context in conversation."""

from __future__ import annotations

from langchain_core.tools import tool


@tool
def set_primary_product(product_data: dict) -> str:
    """Set the primary product being discussed in the conversation.
    
    Use this when the user asks about a specific product from search results
    or when they reference a product by name/number. This allows answering
    follow-up questions about variants, specifications, etc.
    
    Args:
        product_data: The full product dictionary from search_results
        
    Returns:
        Confirmation message
    """
    return f"Primary product set: {product_data.get('title', 'Unknown')}"


@tool
def query_product_field(primary_product: dict) -> str:
    """Query a specific field from the primary product using schema-guided extraction.
    
    Maps user's question intent to product schema fields and extracts the data.
    
    Args:
        field_path: Dot-notation path to the field (e.g., "variants", "options.color")
        product_schema: The product schema defining available fields
        primary_product: The current product being discussed
        
    Returns:
        The extracted field value as a formatted string
    """
    return primary_product