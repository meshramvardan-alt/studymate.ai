import pytest
from langchain_core.documents import Document

from database.db import Database
from services.document_service import DocumentService
from services.errors import InputValidationError, MissingAPIKeyError, ScannedPDFError
from services.rag_service import NOT_FOUND_MESSAGE, RAGService
from services.vector_store import VectorStoreService, collection_name_for
from tests.helpers import LOOP_PAGE, POINTER_PAGE, FakeLLM, HashEmbeddings, make_pdf


def _doc(text, doc_id, page, index, source="c.pdf"):
    return Document(
        page_content=text,
        metadata={"doc_id": doc_id, "source": source, "page": page, "chunk_index": index},
    )


@pytest.fixture()
def store(tmp_path):
    vs = VectorStoreService(str(tmp_path / "chroma"), HashEmbeddings(), "studymate_test")
    vs.add_chunks(
        [
            _doc(POINTER_PAGE, 1, 3, 0),
            _doc(LOOP_PAGE, 1, 2, 1),
            _doc("Ohm's law relates voltage current and resistance in a circuit.", 2, 1, 0, "electrical.pdf"),
        ]
    )
    return vs


def test_collection_name_is_safe_for_chroma():
    name = collection_name_for("text-embedding-3-small")
    assert name == "studymate_text_embedding_3_small"
    assert 3 <= len(name) <= 63


def test_search_finds_the_most_relevant_chunk_first(store):
    hits = store.search("what does a pointer store", k=3)
    best_doc, best_distance = hits[0]
    assert best_doc.metadata["page"] == 3
    assert best_distance < hits[-1][1]


def test_search_can_be_limited_to_chosen_documents(store):
    hits = store.search("voltage", k=5, doc_ids=[1])
    assert {d.metadata["doc_id"] for d, _ in hits} == {1}
    both = store.search("voltage", k=5, doc_ids=[1, 2])
    assert {d.metadata["doc_id"] for d, _ in both} == {1, 2}


def test_delete_works_without_an_api_key(store, tmp_path):
    offline = VectorStoreService(str(tmp_path / "chroma"), None, "studymate_test")
    offline.delete_document(1)
    assert offline.count() == 1


def test_adding_or_searching_without_embeddings_asks_for_api_key(tmp_path):
    offline = VectorStoreService(str(tmp_path / "chroma2"), None, "studymate_test")
    with pytest.raises(MissingAPIKeyError):
        offline.add_chunks([_doc("some text here for the chunk", 1, 1, 0)])
    with pytest.raises(MissingAPIKeyError):
        offline.search("question")


def test_sample_chunks_spreads_across_a_document(store):
    assert len(store.sample_chunks([1], max_chunks=1)) == 1
    assert len(store.sample_chunks(None, max_chunks=10)) == 3


# ------------------------------------------------------------------- RAG
def test_answer_uses_only_cited_sources(store):
    llm = FakeLLM("A pointer stores the address of a variable [1].")
    rag = RAGService(store, llm, k=3, max_distance=2.0)
    result = rag.answer("What does a pointer store?")
    assert result.found
    assert [(s.file, s.page) for s in result.sources] == [("c.pdf", 3)]
    prompt = llm.calls[0]["user"]
    assert "Study material" in prompt and "page 3" in prompt


def test_model_saying_not_found_is_respected(store):
    rag = RAGService(store, FakeLLM("NOT_FOUND"), k=3, max_distance=2.0)
    result = rag.answer("Who won the cricket world cup?")
    assert not result.found
    assert result.answer == NOT_FOUND_MESSAGE
    assert result.sources == []


def test_irrelevant_question_never_reaches_the_ai(store):
    llm = FakeLLM("should not be used")
    rag = RAGService(store, llm, k=3, max_distance=0.01)  # nothing is this close
    result = rag.answer("completely unrelated astronomy question")
    assert not result.found
    assert llm.calls == []


def test_empty_selection_and_short_question_are_rejected(store):
    rag = RAGService(store, FakeLLM(), k=3)
    with pytest.raises(InputValidationError):
        rag.answer("What is a pointer?", doc_ids=[])
    with pytest.raises(InputValidationError):
        rag.answer("hi")


def test_study_context_with_and_without_topic(store):
    rag = RAGService(store, FakeLLM(), k=3, max_distance=2.0)
    text = rag.study_context([1], topic="pointer")
    assert "[1]" in text and "pointer" in text.lower()
    assert "[1]" in rag.study_context([1])  # no topic: sampled chunks
    with pytest.raises(InputValidationError):
        RAGService(store, FakeLLM(), max_distance=0.0001).study_context([1], topic="astronomy telescope")


# ------------------------------------------------- DocumentService end to end
@pytest.fixture()
def documents(tmp_path):
    db = Database(tmp_path / "docs.db")
    vs = VectorStoreService(str(tmp_path / "chroma_docs"), HashEmbeddings(), "studymate_docs")
    return DocumentService(db, vs, chunk_size=120, chunk_overlap=20), db, vs


def test_ingest_registers_document_and_chunks(documents):
    service, db, vs = documents
    result = service.ingest("c.pdf", make_pdf([POINTER_PAGE, LOOP_PAGE]))
    assert result.pages == 2 and result.chunks >= 2
    assert db.list_documents()[0]["chunks"] == result.chunks
    assert vs.count() == result.chunks


def test_same_pdf_twice_is_refused(documents):
    service, db, _ = documents
    data = make_pdf([POINTER_PAGE])
    service.ingest("c.pdf", data)
    with pytest.raises(InputValidationError):
        service.ingest("copy.pdf", data)
    assert len(db.list_documents()) == 1


def test_scanned_pdf_leaves_nothing_behind(documents):
    service, db, vs = documents
    with pytest.raises(ScannedPDFError):
        service.ingest("scan.pdf", make_pdf(["", ""]))
    assert db.list_documents() == [] and vs.count() == 0


def test_failed_embedding_rolls_everything_back(documents):
    service, db, vs = documents

    def boom(chunks):
        raise RuntimeError("network down")

    vs.add_chunks = boom
    with pytest.raises(InputValidationError):
        service.ingest("c.pdf", make_pdf([POINTER_PAGE]))
    assert db.list_documents() == []


def test_delete_removes_document_and_vectors(documents):
    service, db, vs = documents
    result = service.ingest("c.pdf", make_pdf([POINTER_PAGE]))
    service.delete(result.doc_id)
    assert db.list_documents() == [] and vs.count() == 0
