"""Streamlit Chat page — conversation interface with agent state viewer."""

from __future__ import annotations

import json
import uuid

import streamlit as st
from sqlalchemy import asc, desc

from connections.sync_database_connection import get_sync_db_session
from models import ChatSession, ChatMessage
from chat_engine.workflow import Workflow


def _get_db_session():
    """Get a database session from the generator."""
    gen = get_sync_db_session()
    session = next(gen)
    return session, gen


def _close_db_session(gen):
    """Properly close the generator-based session."""
    try:
        next(gen)
    except StopIteration:
        pass


# ------------------------------------------------------------------
# Session management
# ------------------------------------------------------------------

def get_or_create_session() -> str | None:
    """Render the session selector sidebar and return the selected session ID.

    Provides a dropdown of existing sessions, a button to create a new one,
    and a button to delete the selected session.
    """
    st.sidebar.markdown("---")
    st.sidebar.subheader("Chat Sessions")

    db, gen = _get_db_session()
    try:
        sessions = (
            db.query(ChatSession)
            .filter(ChatSession.is_deleted == False)
            .order_by(desc(ChatSession.datetime))
            .all()
        )
    finally:
        _close_db_session(gen)

    # New session button
    if st.sidebar.button("New Session"):
        db, gen = _get_db_session()
        try:
            new_session = ChatSession()
            db.add(new_session)
            db.commit()
            st.session_state["current_session_id"] = str(new_session.id)
            st.rerun()
        finally:
            _close_db_session(gen)

    if not sessions:
        st.sidebar.info("No sessions yet. Create one above.")
        return None

    # Build options
    options = {
        str(s.id): f"{s.datetime.strftime('%Y-%m-%d %H:%M')} ({str(s.id)[:8]}…)"
        for s in sessions
    }
    session_ids = list(options.keys())

    # Default selection
    current = st.session_state.get("current_session_id")
    default_idx = session_ids.index(current) if current in session_ids else 0

    selected_id = st.sidebar.selectbox(
        "Select session",
        session_ids,
        index=default_idx,
        format_func=lambda sid: options[sid],
    )
    st.session_state["current_session_id"] = selected_id

    # Delete button
    if st.sidebar.button("Delete Session"):
        db, gen = _get_db_session()
        try:
            session_obj = db.query(ChatSession).get(selected_id)
            if session_obj:
                session_obj.is_deleted = True
                db.commit()
                st.session_state.pop("current_session_id", None)
                st.rerun()
        finally:
            _close_db_session(gen)

    return selected_id


def load_session_messages(chat_session_id: str) -> list[dict]:
    """Load messages for a session, ordered by datetime ascending.

    Returns:
        List of ``{"role": "user"|"assistant", "message": "..."}`` dicts.
    """
    db, gen = _get_db_session()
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
        return [{"role": r.role, "message": r.message} for r in rows]
    finally:
        _close_db_session(gen)


# ------------------------------------------------------------------
# Chat page
# ------------------------------------------------------------------

def render_chat_page() -> None:
    """Render the full chat interface with agent state viewer."""
    st.header("Salesa Chat")

    # Check that indices are configured
    catalog_idx = st.session_state.get("catalog_index_name", "")
    desc_idx = st.session_state.get("description_index_name", "")
    if not catalog_idx or not desc_idx:
        st.warning("Please configure Elasticsearch indices on the **Settings** page first.")
        return

    # Session selector
    session_id = get_or_create_session()
    if not session_id:
        return

    # Load and display history
    history = load_session_messages(session_id)
    for msg in history:
        role = msg["role"]
        with st.chat_message(role):
            st.markdown(msg["message"])

    # Display any previous agent state
    if "last_agent_state" in st.session_state:
        _render_agent_state(st.session_state["last_agent_state"])

    # Chat input
    user_input = st.chat_input("Type your message...")
    if user_input:
        # Show user message immediately
        with st.chat_message("user"):
            st.markdown(user_input)

        # Run the workflow
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                workflow = Workflow()
                previous_state = st.session_state.get("last_agent_state")
                result = workflow.run(
                    user_message=user_input,
                    chat_session_id=session_id,
                    catalog_index_name=catalog_idx,
                    description_index_name=desc_idx,
                    previous_agent_state=previous_state,
                )
            st.markdown(result["response"])

        # Save full agent state for display
        st.session_state["last_agent_state"] = result.get("state", {})

        # Show agent state
        _render_agent_state(result.get("state", {}))


def _render_agent_state(state: dict) -> None:
    """Render the expandable Agent State debug panel."""
    with st.expander("Agent State", expanded=False):
        col1, col2 = st.columns(2)

        with col1:
            st.subheader("Agent Trace")
            trace = state.get("agent_trace", [])
            if trace:
                st.write(" → ".join(trace))
            else:
                st.write("—")

            st.subheader("Rewritten Query")
            rq = state.get("rewritten_query")
            st.code(rq if rq else "—")

        with col2:
            st.subheader("Cart")
            cart = state.get("cart", [])
            if cart:
                st.json(cart,expanded=False)
            else:
                st.write("Empty")

            if state.get("needs_human_review"):
                st.warning("This conversation has been flagged for human review.")

        st.subheader("Search Results")
        results = state.get("search_results", [])
        if results:
            for i, p in enumerate(results[:5], 1):
                title = p.get("title", "Unknown")
                variants = p.get("variants", [])
                price_range = ""
                if variants:
                    prices = [v.get("price", "?") for v in variants]
                    price_range = f" | Prices: {', '.join(str(pr) for pr in prices[:3])}"
                st.write(f"**{i}. {title}**{price_range}")
        else:
            st.write("No search results.")

        st.subheader("Full Agent State")
        if state:
            # Pretty-print the full AgentState for debugging
            try:
                st.json(state,expanded=False)
            except Exception:
                st.write(state)
        else:
            st.write("—")
