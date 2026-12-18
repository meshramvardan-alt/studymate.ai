"""ChromaDB: the "search by meaning" database.

An embedding turns a piece of text into a list of numbers that captures its
meaning. Texts with similar meaning get similar numbers, so we can find the
PDF chunks that best match a question even when the exact words differ.
"""

from __future__ import annotations

import re
from typing import Any

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from services.errors import DatabaseError, MissingAPIKeyError


def collection_name_for(model_name: str) -> str:
    """Different embedding models make different-sized vectors, so each model gets its own collection."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", model_name).strip("_").lower() or "default"
    return f"studymate_{slug}"[:60]


class VectorStoreService:
    """Add, search and delete PDF chunks."""

    def __init__(
        self,
        persist_dir: str,
        embeddings: Embeddings | None,
        collection_name: str = "studymate_default",
    ) -> None:
        self.persist_dir = str(persist_dir)
        self.embeddings = embeddings
        self.collection_name = collection_name
        self._store: Chroma | None = None

    def _get_store(self, need_embeddings: bool) -> Chroma:
        if need_embeddings and self.embeddings is None:
            raise MissingAPIKeyError()
        if self._store is None:
            try:
                self._store = Chroma(
                    collection_name=self.collection_name,
                    embedding_function=self.embeddings,
                    persist_directory=self.persist_dir,
                    collection_metadata={"hnsw:space": "cosine"},
                )
            except Exception as exc:
                raise DatabaseError(
                    f"Could not open the PDF index: {exc}. "
                    "If this keeps happening, delete the storage/chroma folder and upload your PDFs again."
                ) from exc
        return self._store

    # ----------------------------------------------------------------- writing
    def add_chunks(self, chunks: list[Document]) -> int:
        """Embed and save chunks. Needs the API key (embeddings are made by OpenAI)."""
        store = self._get_store(need_embeddings=True)
        ids = [f"{c.metadata['doc_id']}-{c.metadata['chunk_index']}" for c in chunks]
        store.add_documents(chunks, ids=ids)
        return len(chunks)

    def delete_document(self, doc_id: int) -> None:
        """Remove every chunk of one document (does not need the API key)."""
        store = self._get_store(need_embeddings=False)
        found = store.get(where={"doc_id": doc_id})
        if found["ids"]:
            store.delete(ids=found["ids"])

    # ----------------------------------------------------------------- reading
    @staticmethod
    def _where(doc_ids: list[int] | None) -> dict[str, Any] | None:
        if not doc_ids:
            return None
        if len(doc_ids) == 1:
            return {"doc_id": doc_ids[0]}
        return {"doc_id": {"$in": list(doc_ids)}}

    def search(
        self, query: str, k: int = 5, doc_ids: list[int] | None = None
    ) -> list[tuple[Document, float]]:
        """Return (chunk, distance) pairs. A smaller distance means a closer match."""
        store = self._get_store(need_embeddings=True)
        return store.similarity_search_with_score(query, k=k, filter=self._where(doc_ids))

    def sample_chunks(self, doc_ids: list[int] | None = None, max_chunks: int = 12) -> list[Document]:
        """Pick evenly spaced chunks, so we cover a whole document (no embeddings needed)."""
        store = self._get_store(need_embeddings=False)
        found = store.get(where=self._where(doc_ids), include=["documents", "metadatas"])
        docs = [
            Document(page_content=text, metadata=meta)
            for text, meta in zip(found["documents"], found["metadatas"])
        ]
        docs.sort(key=lambda d: (d.metadata.get("doc_id", 0), d.metadata.get("chunk_index", 0)))
        if len(docs) <= max_chunks:
            return docs
        step = len(docs) / max_chunks
        return [docs[int(i * step)] for i in range(max_chunks)]

    def count(self) -> int:
        return self._get_store(need_embeddings=False)._collection.count()
