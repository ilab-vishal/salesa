"""Salesa — Streamlit entry point.

This file handles page config, navigation, and startup initialisation.
All page logic lives in ``src/``.
"""

import streamlit as st

from connections.sync_database_connection import init_sync_database, create_sync_tables, create_database_if_not_exists
from connections.sync_elastic_connection import init_sync_elasticsearch_client
from src.lookup_index import render_settings_page
from src.agent_chat import render_chat_page

# ---------------------------------------------------------------------------
# One-time initialisation (runs once per Streamlit worker process)
# ---------------------------------------------------------------------------
from log_config import setup_logging

setup_logging()

@st.cache_resource
def _init_services():
    """Initialise database and Elasticsearch connections."""
    create_database_if_not_exists()
    init_sync_database()
    create_sync_tables()
    init_sync_elasticsearch_client()
    return True


_init_services()

# ---------------------------------------------------------------------------
# Page config & routing
# ---------------------------------------------------------------------------

st.set_page_config(page_title="Salesa", layout="wide")

page = st.sidebar.selectbox("Page", ["Settings", "Chat"])

if page == "Settings":
    render_settings_page()
elif page == "Chat":
    render_chat_page()
