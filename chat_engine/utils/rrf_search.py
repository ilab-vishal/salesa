"""RRF-based hybrid search for product catalog.

This module implements Reciprocal Rank Fusion (RRF) search combining:
1. Term-based search (BM25) for keyword matching
2. Semantic search (vector similarity) for meaning-based matching
3. RRF ranking to intelligently merge results
"""

from __future__ import annotations

import json
import logging
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# ============================================================================
# CONFIGURATION
# ============================================================================

# Search fields for BM25 text search
_TEXT_SEARCH_FIELDS = [
    "product.title^3",
    "product.description^2",
    "product.tags^2",
    "product.product_type",
    "product.vendor",
    "product.options"
]

# Default search configuration
_DEFAULT_CONFIG = {
    "default_limit": 10,
    "term_score_threshold": 6.0,
    "semantic_score_threshold": 0.7,
    "rrf_rank_constant": 60,
    "bm25_weight": 0.3,
    "vector_weight": 0.7,
}

# ============================================================================
# DATA STRUCTURES
# ============================================================================

@dataclass
class ProductSearchResult:
    """Search result for a product."""
    doc_id: str
    score: float
    title: str
    description: str
    vendor: str
    product_type: str
    tags: list
    variants: list
    metadata: dict


# ============================================================================
# RRF PRODUCT SEARCH CLASS
# ============================================================================

class RRFProductSearch:
    """RRF-based hybrid search for products.
    
    Combines term-based (BM25) and semantic (vector) search using
    Reciprocal Rank Fusion to produce high-quality results.
    """
    
    def __init__(
        self,
        es_client,
        embedding_model,
        catalog_index: str,
        description_index: str,
        config: Optional[dict] = None
    ):
        """Initialize RRF product search.
        
        Args:
            es_client: Elasticsearch client instance
            embedding_model: Embedding model with embed_query method
            catalog_index: Name of the product catalog index
            description_index: Name of the description index with embeddings
            config: Optional config dict to override defaults
        """
        self.es_client = es_client
        self.embedding_model = embedding_model
        self.catalog_index = catalog_index
        self.description_index = description_index
        self.config = {**_DEFAULT_CONFIG, **(config or {})}
    
    def term_search(
        self, query: str, limit: Optional[int] = None
    ) -> list[ProductSearchResult]:
        """Perform term-based search using BM25.
        
        Args:
            query: Search query string
            limit: Maximum number of results to return
            
        Returns:
            List of ProductSearchResult objects filtered by score threshold
        """
        limit = limit or self.config["default_limit"]
        
        if not self.catalog_index:
            raise ValueError("catalog_index is not set")

        try:
            search_body = {
                "query": {
                    "bool": {
                        "must": [
                            {
                                "multi_match": {
                                    "query": query,
                                    "fields": _TEXT_SEARCH_FIELDS,
                                    "type": "best_fields",
                                    "fuzziness": "AUTO",
                                }
                            }
                        ],
                        "should": [
                            {
                                "match_phrase": {
                                    "product.title": {"query": query, "boost": 2.0}
                                }
                            },
                            {
                                "match_phrase": {
                                    "product.description": {"query": query, "boost": 1.5}
                                }
                            },
                        ],
                        "filter": [
                            {"term": {"is_deleted": False}}
                        ]
                    }
                },
                "size": limit,
            }
            
            logger.info(f"Term search Elasticsearch query: {json.dumps(search_body, indent=2)}")
            logger.info(f"Searching index: {self.catalog_index}")
            
            response = self.es_client.search(index=self.catalog_index, body=search_body)
            
            logger.info(f"Elasticsearch response: {response.get('hits', {}).get('total', {})} total hits")
            results = self._parse_search_results(response)

            # Filter results with score threshold
            threshold = self.config["term_score_threshold"]
            logger.info(f"Term search raw results: {[{'score': r.score, 'title': r.title} for r in results]}")
            logger.info(f"Term score threshold: {threshold}")
            
            filtered_results = [r for r in results if r.score > threshold]
            
            if len(filtered_results) == 0 and len(results) > 0:
                logger.warning(f"ALL TERM RESULTS FILTERED! Highest score: {results[0].score if results else 'N/A'}, threshold: {threshold}")
            
            logger.info(
                f"Term search found {len(results)} results, "
                f"{len(filtered_results)} above threshold {threshold}"
            )
            return filtered_results

        except Exception as e:
            logger.error(f"Error in term search: {e}")
            return []

    def semantic_search(
        self, query: str, limit: Optional[int] = None
    ) -> list[ProductSearchResult]:
        """Perform semantic search using vector similarity.
        
        Args:
            query: Search query string
            limit: Maximum number of results to return
            
        Returns:
            List of ProductSearchResult objects filtered by score threshold
        """
        limit = limit or self.config["default_limit"]
        
        if not self.description_index:
            raise ValueError("description_index is not set")

        try:
            logger.info(f"Generating embedding for query: '{query}'")
            query_embedding = self.embedding_model.embed_query(query)
            logger.info(f"Embedding generated, length: {len(query_embedding)}")

            # Use script_score with cosine similarity
            search_body = {
                "query": {
                    "script_score": {
                        "query": {
                            "bool": {
                                "filter": [{"term": {"is_deleted": False}}]
                            }
                        },
                        "script": {
                            "source": """
                                double sim = cosineSimilarity(params.query_vector, 'embedding') + 1.0;
                                return sim / 2.0;
                            """,
                            "params": {"query_vector": query_embedding},
                        },
                    }
                },
                "size": limit,
            }
            
            logger.info(f"Semantic search query (script_score with embedding length {len(query_embedding)})")
            logger.info(f"Searching index: {self.description_index}")
            
            response = self.es_client.search(index=self.description_index, body=search_body)
            
            logger.info(f"Elasticsearch semantic response: {response.get('hits', {}).get('total', {})} total hits")
            
            results = self._parse_search_results(response, enrich_from_catalog=True)

            # Filter results with score threshold
            threshold = self.config["semantic_score_threshold"]
            logger.info(f"Semantic search raw results: {[{'score': r.score, 'title': r.title} for r in results[:5]]}")
            logger.info(f"Semantic score threshold: {threshold}")
            
            filtered_results = [r for r in results if r.score > threshold]
            
            if len(filtered_results) == 0 and len(results) > 0:
                logger.warning(f"ALL SEMANTIC RESULTS FILTERED! Highest score: {results[0].score if results else 'N/A'}, threshold: {threshold}")
            
            logger.info(
                f"Semantic search found {len(results)} results, "
                f"{len(filtered_results)} above threshold {threshold}"
            )
            return filtered_results

        except Exception as e:
            logger.error(f"Error in semantic search: {e}")
            return []
    
    def rrf_search(
        self, query: str, limit: Optional[int] = None
    ) -> list[ProductSearchResult]:
        """Perform RRF search combining term and semantic results.
        
        Args:
            query: Search query string
            limit: Maximum number of results to return
            
        Returns:
            List of ProductSearchResult objects ranked by RRF score
        """
        limit = limit or self.config["default_limit"]
        rrf_rank = self.config["rrf_rank_constant"]
        
        logger.info(f"\n{'='*80}")
        logger.info(f"RRF_SEARCH CALLED")
        logger.info(f"Query: '{query}'")
        logger.info(f"Limit: {limit}")
        logger.info(f"Catalog Index: {self.catalog_index}")
        logger.info(f"Description Index: {self.description_index}")
        logger.info(f"Config: {self.config}")
        logger.info(f"{'='*80}\n")

        try:
            # Get results from both search methods
            logger.info(f"Calling term_search with query: '{query}'")
            term_results = self.term_search(query, limit * 2)
            logger.info(f"Term search returned: {len(term_results)} results")
            if term_results:
                logger.info(f"Term results sample: {[(r.title, r.score) for r in term_results[:3]]}")
            else:
                logger.warning(f"Term search returned ZERO results for '{query}'")
            
            logger.info(f"Calling semantic_search with query: '{query}'")
            semantic_results = self.semantic_search(query, limit * 2)
            logger.info(f"Semantic search returned: {len(semantic_results)} results")
            if semantic_results:
                logger.info(f"Semantic results sample: {[(r.title, r.score) for r in semantic_results[:3]]}")
            else:
                logger.warning(f"Semantic search returned ZERO results for '{query}'")
            
            logger.info(
                f"RRF: Combining {len(term_results)} term results + {len(semantic_results)} semantic results"
            )

            # Calculate RRF scores
            rrf_scores = {}

            # Add term search results
            for rank, result in enumerate(term_results, 1):
                doc_id = result.doc_id
                rrf_score = rrf_rank / (rank + rrf_rank)
                rrf_scores[doc_id] = {
                    "score": rrf_score,
                    "result": result,
                }

            # Add semantic search results
            for rank, result in enumerate(semantic_results, 1):
                doc_id = result.doc_id
                rrf_score = rrf_rank / (rank + rrf_rank)

                if doc_id in rrf_scores:
                    # Combine scores if doc appears in both
                    rrf_scores[doc_id]["score"] += rrf_score
                else:
                    rrf_scores[doc_id] = {
                        "score": rrf_score,
                        "result": result,
                    }

            # Sort by RRF score and apply threshold
            logger.info(f"Total unique documents in RRF scores: {len(rrf_scores)}")
            
            final_results = []
            all_scored = sorted(
                rrf_scores.items(), key=lambda item: item[1]["score"], reverse=True
            )
            
            logger.info(f"Top 5 RRF scores: {[(data['result'].title, data['score']) for doc_id, data in all_scored[:5]]}")
            
            for doc_id, data in all_scored:
                final_results.append(data["result"])
            
            logger.info(f"After threshold filter: {len(final_results)} results (from {len(all_scored)} total)")

            logger.info(f"\n{'='*80}")
            logger.info(f"RRF_SEARCH COMPLETE: {len(final_results[:limit])} final results")
            logger.info(f"{'='*80}\n")
            return final_results[:limit]
        except Exception as e:
            logger.error(f"ERROR during RRF search: {e}", exc_info=True)
            return []
    
    def _parse_search_results(
        self, response: dict, enrich_from_catalog: bool = False
    ) -> list[ProductSearchResult]:
        """Parse Elasticsearch response into ProductSearchResult objects.
        
        Args:
            response: Elasticsearch response dict
            enrich_from_catalog: If True, enrich description index results from catalog
            
        Returns:
            List of ProductSearchResult objects
        """
        hits = response.get("hits", {}).get("hits", [])
        results = []

        for hit in hits:
            source = hit.get("_source", {})
            doc_id = hit.get("_id")
            score = hit.get("_score", 0.0)

            # Enrich from catalog if this is a description index result
            if enrich_from_catalog and "product" not in source:
                catalog_id = source.get("_catalog_id") or doc_id
                try:
                    full_doc = self.es_client.get(index=self.catalog_index, id=catalog_id)
                    source = full_doc.get("_source", source)
                except Exception:
                    logger.debug(f"Could not enrich doc {catalog_id} from catalog")

            # Skip deleted products
            if source.get("is_deleted"):
                continue

            # Extract product data
            product_data = source.get("product", source)

            result = ProductSearchResult(
                doc_id=doc_id,
                score=score,
                title=product_data.get("title", "Unknown"),
                description=product_data.get("description", ""),
                vendor=product_data.get("vendor", "Unknown"),
                product_type=product_data.get("product_type", "Unknown"),
                tags=product_data.get("tags", []),
                variants=product_data.get("variants", []),
                metadata=product_data,
            )
            results.append(result)

        return results