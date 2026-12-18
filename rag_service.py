"""RAG = Retrieval-Augmented Generation (a fancy name for a simple idea).

  1. RETRIEVE: find the PDF chunks that best match the question.
  2. AUGMENT : give only those chunks to the AI as "study material".
  3. GENERATE: the AI answers using ONLY that material, with source numbers.

If nothing relevant is found, we say so instead of letting the AI make up an answer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from langchain_core.documents import Document

from prompts.prompts import NOT_FOUND_TOKEN, rag_prompt
from services.errors import InputValidationError
from services.validation import validate_text
from services.vector_store import VectorStoreService

NOT_FOUND_MESSAGE = (
    "I could not find this in your uploaded material, so I will not guess. "
    "Try rewording the question, select more PDFs, or upload notes that cover this topic."
)


@dataclass(frozen=True)
class Source:
    file: str
    page: int
    snippet: str
    distance: float


@dataclass
class RAGAnswer:
    answer: str
    found: bool
    sources: list[Source] = field(default_factory=list)


def _label(index: int, doc: Document) -> str:
    meta = doc.metadata
    return f"[{index}] (file: {meta.get('source', 'unknown')}, page {meta.get('page', '?')})\n{doc.page_content}"


class RAGService:
    def __init__(self, vector_store: VectorStoreService, llm, k: int = 5, max_distance: float = 1.0) -> None:
        self.vector_store = vector_store
        self.llm = llm
        self.k = k
        self.max_distance = max_distance

    @staticmethod
    def _check_selection(doc_ids: list[int] | None) -> None:
        if doc_ids is not None and len(doc_ids) == 0:
            raise InputValidationError("Please select at least one PDF first.")

    def answer(self, question: str, doc_ids: list[int] | None = None) -> RAGAnswer:
        """Answer a question using only the uploaded PDFs."""
        question = validate_text(question, "question", min_len=3, max_len=1000)
        self._check_selection(doc_ids)

        hits = self.vector_store.search(question, k=self.k, doc_ids=doc_ids)
        relevant = [(doc, dist) for doc, dist in hits if dist <= self.max_distance]
        if not relevant:
            return RAGAnswer(NOT_FOUND_MESSAGE, found=False)

        passages = [_label(i, doc) for i, (doc, _) in enumerate(relevant, start=1)]
        system, user = rag_prompt(question, passages)
        reply = self.llm.generate_text(system, user, temperature=0.1)

        if reply.strip().upper().startswith(NOT_FOUND_TOKEN):
            return RAGAnswer(NOT_FOUND_MESSAGE, found=False)

        cited = {int(n) for n in re.findall(r"\[(\d+)\]", reply)}
        chosen = [(i, pair) for i, pair in enumerate(relevant, start=1) if i in cited] or list(
            enumerate(relevant, start=1)
        )
        sources = [
            Source(
                file=str(doc.metadata.get("source", "unknown")),
                page=int(doc.metadata.get("page", 0)),
                snippet=doc.page_content[:300].replace("\n", " "),
                distance=float(dist),
            )
            for _, (doc, dist) in chosen
        ]
        return RAGAnswer(reply, found=True, sources=sources)

    def study_context(
        self,
        doc_ids: list[int] | None,
        topic: str | None = None,
        max_chunks: int = 10,
        max_chars: int = 9000,
    ) -> str:
        """Collect study material from PDFs for exam questions, quizzes and flashcards.

        With a topic: the most relevant chunks. Without: evenly spaced chunks across the document.
        """
        self._check_selection(doc_ids)
        if topic and topic.strip():
            hits = self.vector_store.search(topic.strip(), k=max_chunks, doc_ids=doc_ids)
            docs = [doc for doc, dist in hits if dist <= self.max_distance]
        else:
            docs = self.vector_store.sample_chunks(doc_ids, max_chunks=max_chunks)

        if not docs:
            raise InputValidationError(
                "Your uploaded PDFs do not seem to cover this topic. Try another topic, "
                "select different PDFs, or choose 'General' as the source."
            )
        blocks: list[str] = []
        used = 0
        for i, doc in enumerate(docs, start=1):
            block = _label(i, doc)
            if used + len(block) > max_chars and blocks:
                break
            blocks.append(block)
            used += len(block)
        return "\n\n".join(blocks)
