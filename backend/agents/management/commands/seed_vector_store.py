"""
Seed the historical-incident knowledge base.

    docker compose exec web python manage.py seed_vector_store

Idempotent: the Chroma collection is dropped and rebuilt, and Postgres rows are
matched on error_signature, so re-running never duplicates entries.
"""
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from agents import vectorstore
from agents.llm import embed
from incidents.models import HistoricalIncident

SEED_FILE = Path(settings.BASE_DIR) / "agents" / "seed_data" / "historical_incidents.json"

# One sanity query run after seeding, to prove retrieval actually works.
SMOKE_QUERY = "RuntimeError: dictionary changed size during iteration while flushing a buffer"


class Command(BaseCommand):
    help = "Rebuild the Chroma historical-incident collection from seed data."

    def add_arguments(self, parser):
        parser.add_argument(
            "--skip-db",
            action="store_true",
            help="Only rebuild the vector collection; leave Postgres rows untouched.",
        )

    def handle(self, *args, **options):
        entries = json.loads(SEED_FILE.read_text(encoding="utf-8"))
        self.stdout.write(f"Loaded {len(entries)} seed incidents from {SEED_FILE.name}")

        # --- Postgres mirror ---
        if not options["skip_db"]:
            for entry in entries:
                HistoricalIncident.objects.update_or_create(
                    error_signature=entry["error_signature"],
                    defaults={
                        "service": entry.get("service", ""),
                        "root_cause": entry["root_cause"],
                        "fix_applied": entry["fix_applied"],
                        "tags": entry.get("tags", []),
                    },
                )
            self.stdout.write(f"Postgres: {HistoricalIncident.objects.count()} HistoricalIncident rows")

        # --- Chroma collection: drop and rebuild so re-runs stay clean ---
        client = vectorstore.get_client()
        try:
            client.delete_collection(settings.CHROMA_COLLECTION)
            self.stdout.write(f"Dropped existing collection {settings.CHROMA_COLLECTION!r}")
        except Exception:  # noqa: BLE001 - absent collection is the normal first-run case
            pass

        collection = client.get_or_create_collection(settings.CHROMA_COLLECTION)

        documents = [vectorstore.document_text(entry) for entry in entries]
        self.stdout.write(f"Embedding {len(documents)} documents with {settings.GEMINI_EMBEDDING_MODEL} ...")
        embeddings = embed(documents)

        collection.add(
            ids=[entry["id"] for entry in entries],
            embeddings=embeddings,
            documents=documents,
            metadatas=[
                {
                    "error_signature": entry["error_signature"],
                    "service": entry.get("service", ""),
                    "root_cause": entry["root_cause"],
                    "fix_applied": entry["fix_applied"],
                    # Chroma metadata values must be scalars, so join the list.
                    "tags": ", ".join(entry.get("tags", [])),
                }
                for entry in entries
            ],
        )

        count = collection.count()
        self.stdout.write(self.style.SUCCESS(f"Chroma: collection holds {count} documents"))

        # --- verification ---
        self.stdout.write(f"\nSmoke query: {SMOKE_QUERY!r}")
        for rank, match in enumerate(vectorstore.search(SMOKE_QUERY, n_results=3), start=1):
            self.stdout.write(
                f"  {rank}. [{match['distance']}] {match['service']}: {match['error_signature']}"
            )
