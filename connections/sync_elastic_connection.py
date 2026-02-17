from elasticsearch import Elasticsearch
from config import parse

CONFIG = parse()

ELASTIC_HOST = CONFIG["ELASTIC_HOST"]
ELASTIC_USER = CONFIG["ELASTIC_USER"]
ELASTIC_PASS = CONFIG["ELASTIC_PASS"]

_sync_es_client: Elasticsearch | None = None

## SYNC ELASTIC SEARCH CLIENT
def connect_to_sync_elasticsearch() -> Elasticsearch:
    """Create a synchronous Elasticsearch client."""
    return Elasticsearch(
        hosts=[ELASTIC_HOST],
        basic_auth=(ELASTIC_USER, ELASTIC_PASS),
        verify_certs=False,
    )

def init_sync_elasticsearch_client() -> Elasticsearch:
    """Initialize the global synchronous Elasticsearch client."""
    global _sync_es_client
    if _sync_es_client is None:
        _sync_es_client = connect_to_sync_elasticsearch()
    return _sync_es_client

def get_sync_elasticsearch_client() -> Elasticsearch:
    """Get the global synchronous Elasticsearch client."""
    client = _sync_es_client
    if client is None:
        client = init_sync_elasticsearch_client()
    return client

def close_sync_elasticsearch_client() -> None:
    """Close the global synchronous Elasticsearch client."""
    global _sync_es_client
    if _sync_es_client is None:
        return
    try:
        _sync_es_client.close()
    finally:
        _sync_es_client = None
