"""Test RRF-based hybrid search with user input query.

This script implements RRF (Reciprocal Rank Fusion) search combining:
1. Term-based search (BM25)
2. Semantic search (vector similarity)
3. RRF ranking to merge results

Based on the logic from chat_engine/utils/rrf_search.py
"""

from __future__ import annotations

import json
import sys
import logging
from typing import Any, Optional
from dataclasses import dataclass

from connections.sync_elastic_connection import (
    init_sync_elasticsearch_client,
    close_sync_elasticsearch_client,
)
from config import get_embedding_model
from chat_engine.utils.rrf_search import RRFProductSearch, ProductSearchResult

logger = logging.getLogger(__name__)

# ============================================================================
# CONFIGURATION
# ============================================================================

# Index names
CATALOG_INDEX = "product_catalog_bae2e4b1-1dbe-4a1f-b518-c9006f6cbc32"
DESCRIPTION_INDEX = "product_catalog_description_bae2e4b1-1dbe-4a1f-b518-c9006f6cbc32"

# ============================================================================
# DISPLAY FUNCTIONS
# ============================================================================

def format_product_result(result: ProductSearchResult, index: int) -> str:
    """Format a single product result for display."""
    # Format variants
    variant_info = []
    if result.variants:
        for i, variant in enumerate(result.variants[:3], 1):
            v_title = variant.get("title", "No title")
            v_price = variant.get("price", "0.00")
            v_inventory = variant.get("inventory_quantity", 0)
            variant_info.append(f"    - {v_title}: ${v_price} (Stock: {v_inventory})")
    
    variant_text = "\n".join(variant_info) if variant_info else "    - No variants"
    tag_text = ", ".join(result.tags[:5]) if result.tags else "None"
    
    output = f"""
        {'='*80}
        Result {index + 1}: {result.title} (Score: {result.score:.4f})
        {'='*80}
        Doc ID: {result.doc_id}
        Vendor: {result.vendor}
        Type: {result.product_type}
        Tags: {tag_text}
    """
    return output


# ============================================================================
# MAIN
# ============================================================================

def main():
    """Run RRF hybrid search test with user input."""
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    
    print("=" * 80)
    print("RRF HYBRID SEARCH TEST")
    print("Combining Term Search (BM25) + Semantic Search (Vector) + RRF Ranking")
    print("=" * 80)
    print()
    
    # Get query from user
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
    else:
        query = input("Enter your search query: ").strip()
    
    if not query:
        print("Error: No query provided")
        return
    
    print(f"\nSearching for: '{query}'")
    print("-" * 80)
    
    # Initialize connections
    es_client = init_sync_elasticsearch_client()
    embedding_model = get_embedding_model()
    
    try:
        # Create search instance from rrf_search module
        searcher = RRFProductSearch(
            es_client=es_client,
            embedding_model=embedding_model,
            catalog_index=CATALOG_INDEX,
            description_index=DESCRIPTION_INDEX,
        )
        
        # Run RRF hybrid search
        print("\n[1/3] Running term search (BM25)...")
        print("[2/3] Running semantic search (vector similarity)...")
        print("[3/3] Merging results with RRF ranking...\n")
        
        results = searcher.rrf_search(query, limit=5)
        
        # Display results
        print(f"\nFound {len(results)} results:\n")
        
        if not results:
            print("No products found matching your query.")
            print("\nTips:")
            print("- Try broader search terms")
            print("- Check spelling")
            print("- Use product categories or brands")
        else:
            for i, result in enumerate(results):
                print(format_product_result(result, i))
        
        # Optional: Save results
        if results:
            save_option = input("\nSave results to JSON file? (y/n): ").strip().lower()
            if save_option == 'y':
                filename = f"rrf_search_results_{query.replace(' ', '_')[:30]}.json"
                with open(filename, 'w') as f:
                    json.dump(
                        [{"doc_id": r.doc_id, "score": r.score, "title": r.title, 
                          "vendor": r.vendor, "type": r.product_type} for r in results],
                        f, indent=2
                    )
                print(f"Results saved to: {filename}")
    
    except Exception as e:
        print(f"\nError during search: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        close_sync_elasticsearch_client()
        print("\n" + "=" * 80)
        print("Search complete")
        print("=" * 80)


if __name__ == "__main__":
    main()
