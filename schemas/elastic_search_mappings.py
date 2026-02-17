mapping_catalog = {
    "mappings": {
        "properties": {
            "client_id": {"type": "keyword"},
            "template_id": {"type": "keyword"},
            "product_id": {"type": "keyword"},
            "product": {"type": "object", "dynamic": True},
            "is_deleted": {"type": "boolean"},
            "created_at": {"type": "date"},
            "updated_at": {"type": "date"},
            "product_index_status": {"type": "keyword"}
        }
    }
}

mapping_product_description = {
    "mappings": {
        "properties": {
            "_catalog_id": {"type": "keyword"},
            "_product_id": {"type": "keyword"},
            "description": {"type": "text"},
            "embedding": {
                "type": "dense_vector",
                "dims": 1536,
                "index": True,
                "similarity": "cosine"
            },
            "is_deleted": {"type": "boolean"}
        }
    }
}