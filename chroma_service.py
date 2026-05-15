import logging
from typing import Any
from uuid import uuid4

import chromadb
from chromadb.config import Settings as ChromaSettings

from config import get_settings
from services.sarvam_service import SarvamService

logger = logging.getLogger(__name__)


class ChromaService:
    def __init__(self, sarvam_service: SarvamService | None = None) -> None:
        self.settings = get_settings()
        self.sarvam_service = sarvam_service or SarvamService()
        self.client = chromadb.PersistentClient(
            path=self.settings.chroma_persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection = self.client.get_or_create_collection(
            name=self.settings.chroma_collection,
            metadata={"description": "NHM protocol document chunks"},
        )

    def add_documents(self, chunks: list[dict[str, Any]]) -> None:
        if not chunks:
            return

        texts = [chunk["text"] for chunk in chunks]
        embeddings = self.sarvam_service.embed_texts(texts)
        ids = [chunk.get("id") or str(uuid4()) for chunk in chunks]
        metadatas = [chunk.get("metadata", {}) for chunk in chunks]

        self.collection.upsert(
            ids=ids,
            documents=texts,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        logger.info("Added %s protocol chunks to ChromaDB", len(chunks))

    def search(self, query: str, limit: int = 4) -> list[dict[str, Any]]:
        if self.count() == 0:
            return []

        query_embedding = self.sarvam_service.embed_texts([query])[0]
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=limit,
            include=["documents", "metadatas", "distances"],
        )

        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        return [
            {
                "text": document,
                "metadata": metadata,
                "distance": distance,
                "source": "chroma_db",
            }
            for document, metadata, distance in zip(documents, metadatas, distances)
        ]

    def count(self) -> int:
        return self.collection.count()

    def list_sources(self) -> dict[str, Any]:
        count = self.count()
        source_names: set[str] = set()
        programmes: set[str] = set()
        if count:
            results = self.collection.get(limit=min(count, 100), include=["metadatas"])
            for metadata in results.get("metadatas", []):
                if metadata.get("document_name"):
                    source_names.add(metadata["document_name"])
                if metadata.get("programme_name"):
                    programmes.add(metadata["programme_name"])

        return {
            "name": "ChromaDB NHM protocol store",
            "path": self.settings.chroma_persist_dir,
            "collection": self.settings.chroma_collection,
            "chunk_count": count,
            "documents": sorted(source_names),
            "programmes": sorted(programmes),
            "note": "This store is populated from PDFs placed in data/protocols and ingested with database.ingest_pdfs.",
        }
