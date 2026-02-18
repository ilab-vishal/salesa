"""Agent prompts for Salesa."""

from .main_agent import MAIN_AGENT_PROMPT as main_agent_prompt
from .product_search import PRODUCT_SEARCH_PROMPT as product_search_prompt
from .cart import CART_PROMPT as cart_prompt

__all__ = ["main_agent_prompt", "product_search_prompt", "cart_prompt"]
