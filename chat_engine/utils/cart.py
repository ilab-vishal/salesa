"""Pure cart manipulation helpers.

No database, no Elasticsearch, no LLM calls — just list operations.
"""

from __future__ import annotations

from typing import Any


def add_item(cart: list[dict], item: dict) -> list[dict]:
    """Add an item to the cart (or increase quantity if it already exists).

    Identity is determined by ``(product_id, variant_id)``.

    Args:
        cart: Current cart list.
        item: Dict with at least ``product_id``, ``variant_id``, ``title``,
              ``variant_title``, ``quantity``, ``price``, ``currency``.

    Returns:
        Updated cart list.
    """
    pid = str(item.get("product_id", ""))
    vid = item.get("variant_id", "")
    qty = int(item.get("quantity", 1))

    for existing in cart:
        if str(existing.get("product_id", "")) == pid and existing.get("variant_id", "") == vid:
            existing["quantity"] = existing.get("quantity", 0) + qty
            return cart

    cart.append({
        "product_id": pid,
        "variant_id": vid,
        "title": item.get("title", ""),
        "variant_title": item.get("variant_title", ""),
        "quantity": qty,
        "price": str(item.get("price", "0")),
        "currency": item.get("currency", ""),
    })
    return cart


def remove_item(
    cart: list[dict], product_id: str, variant_id: str
) -> list[dict]:
    """Remove the matching item from the cart.

    Returns the cart unchanged if the item is not found.
    """
    pid = str(product_id)
    return [
        item
        for item in cart
        if not (str(item.get("product_id", "")) == pid and item.get("variant_id", "") == variant_id)
    ]


def update_quantity(
    cart: list[dict],
    product_id: str,
    variant_id: str,
    new_quantity: int,
) -> list[dict]:
    """Update the quantity of an existing cart item.

    If ``new_quantity <= 0`` the item is removed.
    """
    if new_quantity <= 0:
        return remove_item(cart, product_id, variant_id)

    pid = str(product_id)
    for item in cart:
        if str(item.get("product_id", "")) == pid and item.get("variant_id", "") == variant_id:
            item["quantity"] = new_quantity
            return cart
    return cart


def calculate_totals(cart: list[dict]) -> dict:
    """Calculate line totals and a grand total for the cart.

    Returns:
        ``{"items": [...cart items with line_total...], "grand_total": float, "currency": str}``
    """
    items: list[dict] = []
    grand_total = 0.0
    currency = ""

    for item in cart:
        price = float(item.get("price", 0))
        qty = int(item.get("quantity", 1))
        line_total = price * qty
        grand_total += line_total
        currency = currency or item.get("currency", "")
        items.append({**item, "line_total": round(line_total, 2)})

    return {
        "items": items,
        "grand_total": round(grand_total, 2),
        "currency": currency,
    }
