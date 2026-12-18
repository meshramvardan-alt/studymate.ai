"""Adding and removing PDFs: ties together validation, reading, chunking,
the vector store (search index) and the SQLite document list."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from database.db import Database
from services.errors import InputValidationError, StudyMateError
from services.pdf_service import extract_pdf, file_hash, split_into_chunks
from services.validation import validate_pdf
from services.vector_store import VectorStoreService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IngestResult:
    doc_id: int
    name: str
    pages: int
    chunks: int


class DocumentService:
    def __init__(
        self,
        db: Database,
        vector_store: VectorStoreService,
        *,
        max_upload_mb: int = 30,
        min_chars_per_page: int = 40,
        chunk_size: int = 1000,
        chunk_overlap: int = 150,
    ) -> None:
        self.db = db
        self.vector_store = vector_store
        self.max_upload_mb = max_upload_mb
        self.min_chars_per_page = min_chars_per_page
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def ingest(self, file_name: str, data: bytes) -> IngestResult:
        """Validate, read, chunk, embed and register one PDF."""
        validate_pdf(file_name, data, max_mb=self.max_upload_mb)

        existing = self.db.get_document_by_hash(file_hash(data))
        if existing:
            raise InputValidationError(
                f"'{file_name}' is already uploaded (as '{existing['name']}'). Nothing to do."
            )

        extracted = extract_pdf(file_name, data, min_chars_per_page=self.min_chars_per_page)

        doc_id = self.db.add_document(file_name, extracted.sha256, extracted.page_count, 0)
        try:
            chunks = split_into_chunks(
                extracted, doc_id, chunk_size=self.chunk_size, chunk_overlap=self.chunk_overlap
            )
            self.vector_store.add_chunks(chunks)
            self.db.set_document_chunks(doc_id, len(chunks))
        except Exception as exc:
            # Undo everything so a half-finished upload never stays in the library.
            logger.warning("Ingest failed for %s: %s", file_name, exc)
            self._rollback(doc_id)
            if isinstance(exc, StudyMateError):
                raise
            raise InputValidationError(
                f"Could not index '{file_name}'. If you see an API or network message, "
                f"check your OpenAI key and internet connection. Details: {exc}"
            ) from exc
        return IngestResult(doc_id, file_name, extracted.page_count, len(chunks))

    def delete(self, doc_id: int) -> None:
        self.vector_store.delete_document(doc_id)
        self.db.delete_document(doc_id)

    def _rollback(self, doc_id: int) -> None:
        try:
            self.vector_store.delete_document(doc_id)
        except Exception:  # best effort cleanup
            logger.exception("Could not clean up vectors for document %s", doc_id)
        self.db.delete_document(doc_id)
