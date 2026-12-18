"""Fake building blocks so tests run offline, instantly and for free.

- HashEmbeddings : a stand-in for OpenAI embeddings. It turns words into numbers
                   by hashing, so texts that share words get similar vectors.
- FakeLLM        : a stand-in for the AI that returns whatever the test tells it to.
- PDF makers     : create small PDFs in memory.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Any, Callable

import pymupdf
from langchain_core.embeddings import Embeddings


class HashEmbeddings(Embeddings):
    DIM = 256

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.DIM
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % self.DIM] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class FakeLLM:
    """Records every call and returns canned answers."""

    is_configured = True

    def __init__(self, text: str | Callable[[str, str], str] = "Fake answer", json_data: dict[str, Any] | None = None):
        self.text = text
        self.json_data = json_data if json_data is not None else {}
        self.calls: list[dict[str, Any]] = []

    def generate_text(self, system, user, history=None, temperature=0.3):
        self.calls.append({"kind": "text", "system": system, "user": user, "history": history})
        return self.text(system, user) if callable(self.text) else self.text

    def generate_json(self, system, user, temperature=0.4):
        self.calls.append({"kind": "json", "system": system, "user": user})
        return self.json_data


def make_pdf(pages: list[str]) -> bytes:
    """A PDF with one page per string. Use '' for a blank page."""
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_textbox(pymupdf.Rect(50, 50, 545, 790), text, fontsize=11, fontname="helv")
    data = doc.tobytes()
    doc.close()
    return data


def make_encrypted_pdf(text: str = "Secret notes " * 20) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 545, 790), text, fontsize=11, fontname="helv")
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
    doc.close()
    return data


POINTER_PAGE = (
    "A pointer is a variable that stores the memory address of another variable in C. "
    "Use the dereference operator to read the value at the address."
)
LOOP_PAGE = (
    "A loop repeats a block of code. The for loop, while loop and do while loop are the "
    "three loops in C. A do while loop always runs at least once."
)
