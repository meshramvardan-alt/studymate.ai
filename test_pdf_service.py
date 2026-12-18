import pytest

from services.errors import EmptyPDFError, InputValidationError, ScannedPDFError, StudyMateError
from services.pdf_service import extract_pdf, file_hash, split_into_chunks
from tests.helpers import LOOP_PAGE, POINTER_PAGE, make_encrypted_pdf, make_pdf


def test_extracts_text_with_page_numbers():
    data = make_pdf([POINTER_PAGE, LOOP_PAGE])
    result = extract_pdf("c.pdf", data)
    assert result.page_count == 2
    assert [p.page for p in result.pages] == [1, 2]
    assert "pointer" in result.pages[0].text.lower()
    assert result.sha256 == file_hash(data)


def test_blank_pages_are_reported_as_scanned():
    with pytest.raises(ScannedPDFError) as info:
        extract_pdf("scan.pdf", make_pdf(["", "", ""]))
    assert "scanned" in info.value.user_message.lower()


def test_almost_no_text_is_reported_as_scanned():
    pages = ["x"] + [""] * 9  # 10 pages but a single character of text
    with pytest.raises(ScannedPDFError):
        extract_pdf("mostly_images.pdf", make_pdf(pages))


def test_password_protected_pdf_gives_clear_message():
    with pytest.raises(InputValidationError) as info:
        extract_pdf("locked.pdf", make_encrypted_pdf())
    assert "password" in info.value.user_message.lower()


def test_damaged_file_raises_friendly_error():
    with pytest.raises(StudyMateError):
        extract_pdf("broken.pdf", b"%PDF-1.4 this is not really a pdf")


def test_chunks_remember_source_and_page():
    result = extract_pdf("c.pdf", make_pdf([POINTER_PAGE, LOOP_PAGE]))
    chunks = split_into_chunks(result, doc_id=7, chunk_size=80, chunk_overlap=10)
    assert len(chunks) > 2  # small chunk size forces several pieces
    assert {c.metadata["doc_id"] for c in chunks} == {7}
    assert {c.metadata["source"] for c in chunks} == {"c.pdf"}
    assert {c.metadata["page"] for c in chunks} == {1, 2}
    assert [c.metadata["chunk_index"] for c in chunks] == list(range(len(chunks)))


def test_overlap_larger_than_chunk_size_does_not_crash():
    result = extract_pdf("c.pdf", make_pdf([POINTER_PAGE]))
    assert split_into_chunks(result, 1, chunk_size=60, chunk_overlap=500)


def test_empty_text_gives_empty_pdf_error():
    from services.pdf_service import ExtractedPDF, PageText

    extracted = ExtractedPDF("tiny.pdf", "h", 1, [PageText(1, "hi")])
    with pytest.raises(EmptyPDFError):
        split_into_chunks(extracted, 1)
