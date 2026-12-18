"""Reading PDFs and cutting them into chunks.

Step 1: PyMuPDF extracts the text of each page.
Step 2: A text splitter cuts every page into small overlapping pieces
        ("chunks"). Small pieces are easier to search than a whole book,
        and each chunk remembers its file name and page number, which is
        how we can show sources later.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

import pymupdf
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from services.errors import EmptyPDFError, InputValidationError, ScannedPDFError


@dataclass(frozen=True)
class PageText:
    page: int  # 1-based, like the page number you see in a PDF viewer
    text: str


@dataclass(frozen=True)
class ExtractedPDF:
    file_name: str
    sha256: str
    page_count: int
    pages: list[PageText]


def file_hash(data: bytes) -> str:
    """A fingerprint of the file. Used to avoid uploading the same PDF twice."""
    return hashlib.sha256(data).hexdigest()


def _clean(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf(file_name: str, data: bytes, *, min_chars_per_page: int = 40) -> ExtractedPDF:
    """Read all pages of a PDF given as bytes.

    Raises friendly errors for damaged, password-protected, empty and scanned PDFs.
    """
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # PyMuPDF raises several different error types
        raise InputValidationError(
            f"'{file_name}' could not be opened. The file may be damaged."
        ) from exc

    with doc:
        if doc.needs_pass:
            raise InputValidationError(
                f"'{file_name}' is password protected. Remove the password and upload it again."
            )
        page_count = doc.page_count
        if page_count == 0:
            raise EmptyPDFError(f"'{file_name}' has no pages.")

        pages: list[PageText] = []
        for index in range(page_count):
            text = _clean(doc[index].get_text("text"))
            if text:
                pages.append(PageText(page=index + 1, text=text))

    total_chars = sum(len(p.text) for p in pages)
    if total_chars == 0:
        raise ScannedPDFError(
            f"'{file_name}' has no readable text. It is probably a scanned PDF (photos of pages). "
            "Please upload a text-based PDF, or run OCR on it first "
            "(for example with a free tool such as ocrmypdf)."
        )
    if total_chars / page_count < min_chars_per_page:
        raise ScannedPDFError(
            f"'{file_name}' contains very little text for {page_count} pages, so it is probably "
            "scanned images. Please upload a text-based PDF or run OCR on it first."
        )
    return ExtractedPDF(file_name, file_hash(data), page_count, pages)


def split_into_chunks(
    extracted: ExtractedPDF,
    doc_id: int,
    *,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[Document]:
    """Cut each page into chunks that remember where they came from."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=min(chunk_overlap, chunk_size // 2),
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks: list[Document] = []
    for page in extracted.pages:
        for piece in splitter.split_text(page.text):
            if len(piece.strip()) < 15:
                continue
            chunks.append(
                Document(
                    page_content=piece,
                    metadata={
                        "doc_id": doc_id,
                        "source": extracted.file_name,
                        "page": page.page,
                        "chunk_index": len(chunks),
                    },
                )
            )
    if not chunks:
        raise EmptyPDFError(f"'{extracted.file_name}' did not contain enough text to study from.")
    return chunks
