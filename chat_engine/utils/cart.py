"""Pure cart manipulation helpers.

No database, no Elasticsearch, no LLM calls — just list operations.
"""

from __future__ import annotations

from typing import Any


def add_item(cart: list[dict], item: dict) -> list[dict]:
    """Add an item to the cart (or increase quantity if it already exists).

    Identity is determined by ``(product_id, variant_title)``.

    Args:
        cart: Current cart list.
        item: Dict with at least ``product_id``, ``title``,
              ``variant_title``, ``quantity``, ``price``, ``currency``.

    Returns:
        Updated cart list.
    """
    pid = str(item.get("product_id", ""))
    vtitle = item.get("variant_title", "")
    qty = int(item.get("quantity", 1))

    for existing in cart:
        if str(existing.get("product_id", "")) == pid and existing.get("variant_title", "") == vtitle:
            existing["quantity"] = existing.get("quantity", 0) + qty
            return cart

    cart.append({
        "product_id": pid,
        "title": item.get("title", ""),
        "variant_title": vtitle,
        "quantity": qty,
        "price": str(item.get("price", "0")),
        "currency": item.get("currency", ""),
    })
    return cart


def remove_item(
    cart: list[dict], product_id: str, variant_title: str
) -> list[dict]:
    """Remove the matching item from the cart.

    Returns the cart unchanged if the item is not found.
    """
    pid = str(product_id)
    return [
        item
        for item in cart
        if not (str(item.get("product_id", "")) == pid and item.get("variant_title", "") == variant_title)
    ]


def update_quantity(
    cart: list[dict],
    product_id: str,
    variant_title: str,
    new_quantity: int,
) -> list[dict]:
    """Update the quantity of an existing cart item.

    If ``new_quantity <= 0`` the item is removed.
    """
    if new_quantity <= 0:
        return remove_item(cart, product_id, variant_title)

    pid = str(product_id)
    for item in cart:
        if str(item.get("product_id", "")) == pid and item.get("variant_title", "") == variant_title:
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
