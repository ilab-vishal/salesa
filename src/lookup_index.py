"""Streamlit Settings page — Elasticsearch index configuration."""

from __future__ import annotations

import streamlit as st

from connections.sync_elastic_connection import get_sync_elasticsearch_client


def list_elasticsearch_indices() -> list[str]:
    """Return a sorted list of available Elasticsearch index names.

    Filters out system indices (those starting with ``.``).
    """
    try:
        es = get_sync_elasticsearch_client()
        indices = es.indices.get_alias(index="*")
        return sorted(name for name in indices if not name.startswith("."))
    except Exception as exc:
        st.error(f"Could not list ES indices: {exc}")
        return []


def render_settings_page() -> None:
    """Render the Settings page where the tester chooses ES index names."""
    st.header("Settings")
    st.markdown("Configure the Elasticsearch indices to use for product search.")

    indices = list_elasticsearch_indices()

    # Product Catalog Index
    default_catalog = st.session_state.get("catalog_index_name", "")
    if indices:
        catalog_options = [""] + indices
        catalog_idx = catalog_options.index(default_catalog) if default_catalog in catalog_options else 0
        catalog_index = st.selectbox(
            "Product Catalog Index",
            catalog_options,
            index=catalog_idx,
            help="The ES index containing full product documents (text search).",
        )
    else:
        catalog_index = st.text_input(
            "Product Catalog Index",
            value=default_catalog,
            help="The ES index containing full product documents (text search).",
        )

    # Product Description Index
    default_desc = st.session_state.get("description_index_name", "")
    if indices:
        desc_options = [""] + indices
        desc_idx = desc_options.index(default_desc) if default_desc in desc_options else 0
        description_index = st.selectbox(
            "Product Description Index",
            desc_options,
            index=desc_idx,
            help="The ES index containing product descriptions + embeddings (similarity search).",
        )
    else:
        description_index = st.text_input(
            "Product Description Index",
            value=default_desc,
            help="The ES index containing product descriptions + embeddings (similarity search).",
        )

    if st.button("Save Settings"):
        st.session_state["catalog_index_name"] = catalog_index
        st.session_state["description_index_name"] = description_index
        st.success("Settings saved.")

    # Show current config
    if st.session_state.get("catalog_index_name"):
        st.info(
            f"**Catalog:** {st.session_state['catalog_index_name']}  \n"
            f"**Description:** {st.session_state.get('description_index_name', '—')}"
        )
