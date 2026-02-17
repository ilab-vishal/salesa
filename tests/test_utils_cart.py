"""Unit tests for cart utility functions."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from chat_engine.utils.cart import add_item, remove_item, update_quantity, calculate_totals


def _sample_item(**overrides):
    base = {
        "product_id": "100",
        "title": "Blue Dress",
        "variant_title": "Size M",
        "quantity": 1,
        "price": "29.99",
        "currency": "USD",
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# add_item
# ---------------------------------------------------------------------------

class TestAddItem:
    def test_add_to_empty_cart(self):
        cart = add_item([], _sample_item())
        assert len(cart) == 1
        assert cart[0]["product_id"] == "100"
        assert cart[0]["quantity"] == 1

    def test_add_same_item_increases_quantity(self):
        cart = add_item([], _sample_item())
        cart = add_item(cart, _sample_item(quantity=2))
        assert len(cart) == 1
        assert cart[0]["quantity"] == 3

    def test_add_different_variant_creates_new_entry(self):
        cart = add_item([], _sample_item())
        cart = add_item(cart, _sample_item(variant_title="Size L"))
        assert len(cart) == 2

    def test_add_different_product(self):
        cart = add_item([], _sample_item())
        cart = add_item(cart, _sample_item(product_id="200", title="Red Shirt"))
        assert len(cart) == 2


# ---------------------------------------------------------------------------
# remove_item
# ---------------------------------------------------------------------------

class TestRemoveItem:
    def test_remove_existing_item(self):
        cart = [_sample_item()]
        result = remove_item(cart, "100", "Size M")
        assert len(result) == 0

    def test_remove_nonexistent_item(self):
        cart = [_sample_item()]
        result = remove_item(cart, "999", "Size M")
        assert len(result) == 1

    def test_remove_wrong_variant(self):
        cart = [_sample_item()]
        result = remove_item(cart, "100", "Size L")
        assert len(result) == 1


# ---------------------------------------------------------------------------
# update_quantity
# ---------------------------------------------------------------------------

class TestUpdateQuantity:
    def test_update_to_positive(self):
        cart = [_sample_item(quantity=1)]
        result = update_quantity(cart, "100", "Size M", 5)
        assert result[0]["quantity"] == 5

    def test_update_to_zero_removes(self):
        cart = [_sample_item(quantity=1)]
        result = update_quantity(cart, "100", "Size M", 0)
        assert len(result) == 0

    def test_update_negative_removes(self):
        cart = [_sample_item(quantity=1)]
        result = update_quantity(cart, "100", "Size M", -1)
        assert len(result) == 0

    def test_update_nonexistent_item(self):
        cart = [_sample_item()]
        result = update_quantity(cart, "999", "Size M", 3)
        assert len(result) == 1
        assert result[0]["quantity"] == 1  # unchanged


# ---------------------------------------------------------------------------
# calculate_totals
# ---------------------------------------------------------------------------

class TestCalculateTotals:
    def test_empty_cart(self):
        result = calculate_totals([])
        assert result["items"] == []
        assert result["grand_total"] == 0.0

    def test_single_item(self):
        cart = [_sample_item(quantity=2)]
        result = calculate_totals(cart)
        assert result["grand_total"] == 59.98
        assert result["items"][0]["line_total"] == 59.98
        assert result["currency"] == "USD"

    def test_multiple_items(self):
        cart = [
            _sample_item(quantity=1),
            _sample_item(product_id="200", title="Shirt", price="15.00", quantity=3),
        ]
        result = calculate_totals(cart)
        assert result["grand_total"] == 29.99 + 45.00
        assert len(result["items"]) == 2
