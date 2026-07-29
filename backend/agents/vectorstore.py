"""
Chroma access for the historical-incident knowledge base.

Embeddings are computed by agents.llm and passed to Chroma explicitly, rather
than letting Chroma run its own embedding function. That keeps every model call
in one module and means the seeder and the query path always use the same model.
"""
import logging

import chromadb
from django.conf import settings

from agents.llm import embed

logger = logging.getLogger(__name__)


class VectorStoreUnavailable(RuntimeError):
    """Chroma is unreachable or the collection is missing."""


def get_client() -> chromadb.ClientAPI:
    try:
        return chromadb.HttpClient(
            host=settings.CHROMA_HOST,
            port=int(settings.CHROMA_PORT),
        )
    except Exception as exc:  # noqa: BLE001 - surface as our own error type
        raise VectorStoreUnavailable(f"Cannot reach Chroma: {exc}") from exc


def get_collection(create: bool = False):
    client = get_client()
    try:
        if create:
            return client.get_or_create_collection(settings.CHROMA_COLLECTION)
        return client.get_collection(settings.CHROMA_COLLECTION)
    except Exception as exc:  # noqa: BLE001
        raise VectorStoreUnavailable(
            f"Collection {settings.CHROMA_COLLECTION!r} unavailable: {exc}. "
            "Seed it with: docker compose exec web python manage.py seed_vector_store"
        ) from exc


def document_text(entry: dict) -> str:
    """
    The text we embed for an incident.

    The error signature is the primary retrieval key; a compact root-cause summary
    is appended so semantically similar failures match even when wording differs.
    """
    return f"{entry['error_signature']}\nRoot cause: {entry['root_cause']}"


def upsert_incident(entry: dict) -> None:
    """
    Add or update a single incident in the collection.

    Used by the feedback loop to fold real resolutions into the knowledge base.
    Upsert keyed on the stable `id` means re-submitting feedback for the same
    incident updates its entry rather than creating a duplicate.
    """
    collection = get_collection(create=True)
    document = document_text(entry)
    embedding = embed([document])[0]
    collection.upsert(
        ids=[entry["id"]],
        embeddings=[embedding],
        documents=[document],
        metadatas=[
            {
                "error_signature": entry["error_signature"],
                "service": entry.get("service", ""),
                "root_cause": entry["root_cause"],
                "fix_applied": entry["fix_applied"],
                "tags": ", ".join(entry.get("tags", [])),
                "source": entry.get("source", "feedback"),
            }
        ],
    )


def search(query_text: str, n_results: int = 3) -> list[dict]:
    """Find past incidents whose signature resembles `query_text`."""
    collection = get_collection()
    if collection.count() == 0:
        return []

    query_embedding = embed([query_text], is_query=True)[0]
    raw = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(n_results, collection.count()),
        include=["metadatas", "documents", "distances"],
    )

    matches = []
    ids = (raw.get("ids") or [[]])[0]
    metadatas = (raw.get("metadatas") or [[]])[0]
    distances = (raw.get("distances") or [[]])[0]

    for index, incident_id in enumerate(ids):
        metadata = metadatas[index] if index < len(metadatas) else {}
        distance = distances[index] if index < len(distances) else None
        matches.append(
            {
                "id": incident_id,
                "error_signature": metadata.get("error_signature"),
                "service": metadata.get("service"),
                "root_cause": metadata.get("root_cause"),
                "fix_applied": metadata.get("fix_applied"),
                "tags": metadata.get("tags"),
                # Chroma returns squared L2 distance: smaller means more similar.
                "distance": round(distance, 4) if isinstance(distance, (int, float)) else None,
            }
        )
    return matches
