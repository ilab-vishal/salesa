from __future__ import annotations

import json
from typing import Any

from elasticsearch import NotFoundError

from connections.sync_elastic_connection import (
    close_sync_elasticsearch_client,
    init_sync_elasticsearch_client,
)

INDEX_NAME = "product_catalog_bae2e4b1-1dbe-4a1f-b518-c9006f6cbc32"
DOCUMENT_NAME = "cab58c87-258c-45a5-a91e-5fbbe311e6b8"
DESCRIPTION_INDEX_NAME = "product_catalog_description_bae2e4b1-1dbe-4a1f-b518-c9006f6cbc32"
DESCRIPTION_DOCUMENT_NAME = "cab58c87-258c-45a5-a91e-5fbbe311e6b8_1"
SIZE = 50


def _json_default(obj: Any) -> str:
    return str(obj)


def redact_embeddings(value: Any) -> Any:
    if isinstance(value, dict):
        for k, v in list(value.items()):
            if k == "embedding" and isinstance(v, list):
                value[k] = len(v)
            else:
                value[k] = redact_embeddings(v)
        return value

    if isinstance(value, list):
        return [redact_embeddings(v) for v in value]

    return value


def fetch_product_sources(
    *,
    es,
    index_name: str,
    document_name: str,
    size: int,
) -> list[dict[str, Any]]:
    if document_name:
        try:
            res = es.get(index=index_name, id=document_name)
            source = (res or {}).get("_source")
            return [source] if isinstance(source, dict) else []
        except NotFoundError:
            pass

        res = es.search(
            index=index_name,
            size=size,
            query={
                "query_string": {
                    "query": f"*{document_name}*",
                    "fields": ["*"],
                }
            },
        )
    else:
        res = es.search(
            index=index_name,
            size=size,
            query={"match_all": {}},
        )

    hits = (res or {}).get("hits", {}).get("hits", [])
    sources: list[dict[str, Any]] = []
    for hit in hits:
        src = (hit or {}).get("_source")
        if isinstance(src, dict):
            sources.append(src)
    return sources


def fetch_description_sources(
    *,
    es,
    index_name: str,
    document_name: str,
    size: int,
) -> list[dict[str, Any]]:
    if document_name:
        try:
            res = es.get(index=index_name, id=document_name)
            source = (res or {}).get("_source")
            return [source] if isinstance(source, dict) else []
        except NotFoundError:
            pass

        res = es.search(
            index=index_name,
            size=size,
            query={
                "query_string": {
                    "query": f"*{document_name}*",
                    "fields": ["*"],
                }
            },
        )
    else:
        res = es.search(
            index=index_name,
            size=size,
            query={"match_all": {}},
        )

    hits = (res or {}).get("hits", {}).get("hits", [])
    sources: list[dict[str, Any]] = []
    for hit in hits:
        src = (hit or {}).get("_source")
        if isinstance(src, dict):
            sources.append(src)
    return sources


def main() -> None:
    if not INDEX_NAME:
        raise ValueError("INDEX_NAME must be set")

    if not DESCRIPTION_INDEX_NAME:
        raise ValueError("DESCRIPTION_INDEX_NAME must be set")

    es = init_sync_elasticsearch_client()
    try:
        product_sources = fetch_product_sources(
            es=es,
            index_name=INDEX_NAME,
            document_name=DOCUMENT_NAME,
            size=SIZE,
        )
        description_sources = fetch_description_sources(
            es=es,
            index_name=DESCRIPTION_INDEX_NAME,
            document_name=DESCRIPTION_DOCUMENT_NAME,
            size=SIZE,
        )

        payload = {
            "product": product_sources,
            "description": description_sources,
        }

        payload = redact_embeddings(payload)
        print(json.dumps(payload, indent=2, default=_json_default))
    finally:
        close_sync_elasticsearch_client()


if __name__ == "__main__":
    main()
