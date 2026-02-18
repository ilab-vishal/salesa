"""Tools available to the Cart agent."""

from __future__ import annotations

from langchain_core.tools import tool

from chat_engine.utils.cart import (
    add_item,
    remove_item,
    update_quantity,
    calculate_totals,
)


@tool
def add_to_cart(
    cart: list[dict],
    product_id: str,
    variant_id: str,
    title: str,
    variant_title: str,
    quantity: int,
    price: str,
    currency: str,
) -> dict:
    """Add a product variant to the shopping cart.

    If the same product + variant already exists, the quantity is increased.

    Args:
        cart: Current cart list.
        product_id: Product identifier.
        title: Product title.
        variant_title: Variant descriptor (e.g. "Size M / Blue").
        quantity: Number of units.
        price: Unit price as a string.
        currency: Currency code (e.g. "USD").

    Returns:
        ``{"cart": [...updated...], "totals": {...}}``
    """
    updated = add_item(list(cart), {
        "product_id": product_id,
        "variant_id": variant_id,
        "title": title,
        "variant_title": variant_title,
        "quantity": quantity,
        "price": price,
        "currency": currency,
    })
    return {"cart": updated, "totals": calculate_totals(updated)}


@tool
def remove_from_cart(
    cart: list[dict],
    product_id: str,
    variant_id: str,
) -> dict:
    """Remove a product variant from the cart.

    Returns the cart unchanged if the item is not found.

    Args:
        cart: Current cart list.
        product_id: Product identifier.
        variant_id: Variant identifier.

    Returns:
        ``{"cart": [...updated...], "totals": {...}}``
    """
    updated = remove_item(list(cart), product_id, variant_id)
    return {"cart": updated, "totals": calculate_totals(updated)}


@tool
def update_cart_quantity(
    cart: list[dict],
    product_id: str,
    variant_id: str,
    new_quantity: int,
) -> dict:
    """Change the quantity of an existing cart item.

    If ``new_quantity <= 0`` the item is removed.

    Args:
        cart: Current cart list.
        product_id: Product identifier.
        variant_id: Variant identifier.
        new_quantity: New quantity.

    Returns:
        ``{"cart": [...updated...], "totals": {...}}``
    """
    updated = update_quantity(list(cart), product_id, variant_id, new_quantity)
    return {"cart": updated, "totals": calculate_totals(updated)}


@tool
def view_cart(cart: list[dict]) -> dict:
    """Return the current cart with line totals and a grand total.

    Args:
        cart: Current cart list.

    Returns:
        ``{"items": [...], "grand_total": float, "currency": str}``
    """
    return calculate_totals(list(cart))
