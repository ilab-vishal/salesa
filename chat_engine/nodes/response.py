"""Response node - final delivery of assistant messages.

This node is responsible for taking whatever the active agent has
computed (bot_response, cart summary, product QA text, etc.) and
turning it into the final AIMessage that is sent back to the user.

For now, it is intentionally simple so we can evolve formatting later.
"""

from __future__ import annotations

import logging
from langchain_core.messages import AIMessage

logger = logging.getLogger(__name__)


def response_node(state: dict) -> dict:
    """Finalize the response for the user.

    Priority:
    1. If `bot_response` is set, use it.
    2. Else, if there is at least one AIMessage in `messages`, use the last one.
    3. Else, fall back to a generic message.
    """
    messages = state.get("messages", []) or []
    bot_response = (state.get("bot_response") or "").strip()

    final_text = ""

    if bot_response:
        final_text = bot_response
    else:
        # Look for the last AIMessage content
        for msg in reversed(messages):
            if isinstance(msg, AIMessage) and msg.content:
                final_text = str(msg.content)
                break

    if not final_text:
        final_text = "Done."

    logger.info(f"Response node delivering text: {final_text[:120]!r}")

    return {
        "messages": [AIMessage(content=final_text)],
        "bot_response": final_text,
        "current_agent": None,
        "agent_trace": list(state.get("agent_trace", [])) + ["response"],
    }
