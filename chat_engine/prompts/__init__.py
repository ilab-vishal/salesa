"""Agent prompts for Salesa."""

from .manager import MANAGER_PROMPT as manager_prompt
from .product_search import PRODUCT_SEARCH_PROMPT as product_search_prompt
from .cart import CART_PROMPT as cart_prompt

__all__ = ["manager_prompt", "product_search_prompt", "cart_prompt"]
