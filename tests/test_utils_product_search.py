"""Unit tests for product search utility functions."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from chat_engine.utils.product_search import (
    build_text_query,
    build_similarity_query,
    custom_rrf,
    format_product,
)


# ---------------------------------------------------------------------------
# build_text_query
# ---------------------------------------------------------------------------

class TestBuildTextQuery:
    def test_returns_valid_query(self):
        q = build_text_query("blue dress")
        assert "query" in q
        assert "bool" in q["query"]
        assert q["query"]["bool"]["must"][0]["multi_match"]["query"] == "blue dress"

    def test_includes_deleted_filter(self):
        q = build_text_query("test")
        filters = q["query"]["bool"]["filter"]
        assert any(f.get("term", {}).get("is_deleted") == False for f in filters)


# ---------------------------------------------------------------------------
# build_similarity_query
# ---------------------------------------------------------------------------

class TestBuildSimilarityQuery:
    def test_returns_knn_structure(self):
        embedding = [0.1] * 1536
        q = build_similarity_query(embedding, k=5)
        assert "knn" in q
        assert q["knn"]["field"] == "embedding"
        assert q["knn"]["k"] == 5
        assert len(q["knn"]["query_vector"]) == 1536

    def test_includes_deleted_filter(self):
        q = build_similarity_query([0.0] * 1536)
        assert q["knn"]["filter"]["term"]["is_deleted"] == False


# ---------------------------------------------------------------------------
# custom_rrf
# ---------------------------------------------------------------------------

class TestCustomRRF:
    def _make_hit(self, doc_id, source=None):
        return {"_id": doc_id, "_source": source or {}}

    def _make_desc_hit(self, doc_id, product_id):
        return {"_id": doc_id, "_source": {"_product_id": product_id}}

    def test_single_list(self):
        hits = [self._make_hit("a"), self._make_hit("b")]
        result = custom_rrf(hits, [], k=60)
        assert len(result) == 2
        assert result[0]["_id"] == "a"  # rank 1 gets higher score

    def test_both_lists_same_doc(self):
        text = [self._make_hit("a")]
        sim = [self._make_desc_hit("x", "a")]
        result = custom_rrf(text, sim, k=60)
        # "a" appears in both lists, should have highest score
        assert result[0]["_id"] == "a"
        assert result[0]["score"] > 1.0 / (60 + 1)

    def test_disjoint_lists(self):
        text = [self._make_hit("a")]
        sim = [self._make_desc_hit("x", "b")]
        result = custom_rrf(text, sim, k=60)
        assert len(result) == 2

    def test_empty_lists(self):
        result = custom_rrf([], [])
        assert result == []


# ---------------------------------------------------------------------------
# format_product
# ---------------------------------------------------------------------------

class TestFormatProduct:
    def test_formats_catalog_source(self):
        source = {
            "product_id": "123",
            "product": {
                "id": 123,
                "title": "Blue Dress",
                "description": "A beautiful blue dress",
                "variants": [{"id": 1, "title": "Size M", "price": "29.99"}],
            },
            "is_deleted": False,
        }
        result = format_product(source)
        assert result["title"] == "Blue Dress"
        assert result["id"] == 123
        assert len(result["variants"]) == 1

    def test_handles_missing_fields(self):
        result = format_product({"product": {}})
        assert result["title"] == ""
        assert result["variants"] == []

    def test_handles_flat_source(self):
        source = {"title": "Flat Product", "id": 456}
        result = format_product(source)
        assert result["title"] == "Flat Product"

    def test_carries_over_product_id(self):
        source = {"product_id": "ext-123", "product": {"title": "Test"}}
        result = format_product(source)
        assert result["id"] == "ext-123"
