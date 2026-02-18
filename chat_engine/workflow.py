"""High-level workflow that bridges Streamlit and the LangGraph agent graph.

The ``Workflow`` class handles:
1. Loading conversation history from PostgreSQL.
2. Building the initial ``AgentState``.
3. Invoking the compiled graph.
4. Persisting user + assistant messages back to the database.
"""

from __future__ import annotations

import json
import logging
import pathlib
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import asc, desc

from connections.sync_database_connection import get_sync_db_session
from models import ChatMessage
from chat_engine import build_graph

from chat_engine.state import AgentState

logger = logging.getLogger(__name__)

_SCHEMA_PATH = pathlib.Path(__file__).resolve().parents[1] / "schemas" / "product.json"
_HISTORY_WINDOW = 20

# Lazy graph singleton to avoid import-time side effects
_graph = None


def _get_graph():
    """Return the compiled Salesa graph (built once, cached)."""
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


class Workflow:
    """Orchestrate a single conversation turn through the agent graph."""

    def run(
        self,
        user_message: str,
        chat_session_id: str,
        catalog_index_name: str,
        description_index_name: str,
        previous_agent_state: dict | None = None,
    ) -> dict[str, Any]:
        """Execute one full turn: load history -> run graph -> persist messages.

        Args:
            user_message: What the user just typed.
            chat_session_id: UUID of the current chat session.
            catalog_index_name: ES index for text search.
            description_index_name: ES index for similarity search.

        Returns:
            A dict containing the assistant's response text and the full
            agent state (for the Streamlit state viewer).
        """
        # 1. Load the last N messages from the database (agent scratchpad)
        history_messages = self._load_history(chat_session_id)

        # 1a. Load full conversation history for state (separate from messages)
        conversation_history = self._load_conversation_history(chat_session_id)

        # 2. Append the new user message
        history_messages.append(HumanMessage(content=user_message))

        # 3. Load product schema
        product_schema = self._load_product_schema()

        previous_agent_state = previous_agent_state or {}

        # 4. Build initial state
        initial_state = {
            "messages": history_messages,
            "chat_session_id": chat_session_id,
            "catalog_index_name": catalog_index_name,
            "description_index_name": description_index_name,
            "rewritten_query": None,
            "product_schema": product_schema,
            "search_results": list(previous_agent_state.get("search_results", [])),
            "search_debug": [],
            "primary_product": previous_agent_state.get("primary_product"),
            "cart": list(previous_agent_state.get("cart", [])),
            "current_agent": None,
            "agent_trace": [],
            "needs_human_review": False,
            "conversation_history": conversation_history,
            "user_message": user_message,
            "search_turn_count": 0,
            "conversation_turn_count": 0,
            "task_completed": False,  # Stopping criteria flag
            "tool_call_count": 0,  # Tool usage counter for stopping criteria
        }

        # 5. Invoke the graph
        graph = _get_graph()
        result: AgentState = graph.invoke(initial_state)

        # 5a. Log the final agent state for this turn
        try:
            # Use a compact JSON representation for debugging
            safe_state = json.loads(json.dumps(result, default=str, indent=4))
            logger.info("Final agent state for turn:\n %s", safe_state)
        except Exception:
            # Fallback in case something isn't JSON-serializable
            logger.exception("Failed to serialise agent state for logging")

        # 6. Extract the assistant response
        response_text = self._extract_response(result)

        # 7. Persist both messages
        self._save_messages(chat_session_id, user_message, response_text)

        # 8. Return result for the Streamlit state viewer
        # Expose both the response text and the full AgentState
        return {
            "response": response_text,
            "state": result,
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _load_history(chat_session_id: str) -> list:
        """Load the last ``_HISTORY_WINDOW`` messages for a session."""
        session_gen = get_sync_db_session()
        db = next(session_gen)
        try:
            rows = (
                db.query(ChatMessage)
                .filter(
                    ChatMessage.chat_session_id == chat_session_id,
                    ChatMessage.is_deleted == False,
                )
                .order_by(asc(ChatMessage.datetime))
                .all()
            )
            # Take the last N
            rows = rows[-_HISTORY_WINDOW:]

            messages = []
            for row in rows:
                if row.role == "user":
                    messages.append(HumanMessage(content=row.message or ""))
                else:
                    messages.append(AIMessage(content=row.message or ""))
            return messages
        finally:
            try:
                next(session_gen)
            except StopIteration:
                pass

    @staticmethod
    def _load_conversation_history(chat_session_id: str) -> list[dict]:
        """Load full conversation history as simple role/message dicts.

        This is stored in AgentState.conversation_history and is separate from
        the LangChain Message objects in ``messages``, which act as the agent's
        scratchpad for the current turn.
        """
        session_gen = get_sync_db_session()
        db = next(session_gen)
        try:
            rows = (
                db.query(ChatMessage)
                .filter(
                    ChatMessage.chat_session_id == chat_session_id,
                    ChatMessage.is_deleted == False,
                )
                .order_by(desc(ChatMessage.datetime))
                .all()
            )
            conversation_history = [
                {"role": row.role, "message": row.message or ""}
                for row in rows
            ]
            return conversation_history
        finally:
            try:
                next(session_gen)
            except StopIteration:
                pass

    @staticmethod
    def _load_product_schema() -> dict | None:
        """Load ``schemas/product.json``."""
        try:
            with open(_SCHEMA_PATH, "r") as f:
                return json.load(f)
        except Exception:
            logger.warning("Could not load product schema from %s", _SCHEMA_PATH)
            return None

    @staticmethod
    def _extract_response(result: dict) -> str:
        """Pull the last AI message content from the result state."""
        return result.get("messages", [])[-1].content

    @staticmethod
    def _save_messages(
        chat_session_id: str, user_text: str, assistant_text: str
    ) -> None:
        """Persist user and assistant messages to the database."""
        session_gen = get_sync_db_session()
        db = next(session_gen)
        try:
            user_msg = ChatMessage(
                chat_session_id=chat_session_id,
                message=user_text,
                role="user",
                needs_human_review=False,
            )
            assistant_msg = ChatMessage(
                chat_session_id=chat_session_id,
                message=assistant_text,
                role="assistant",
                needs_human_review=False,
            )
            db.add(user_msg)
            db.add(assistant_msg)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Failed to save messages for session %s", chat_session_id)
            raise
        finally:
            try:
                next(session_gen)
            except StopIteration:
                pass
