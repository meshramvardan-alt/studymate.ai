"""My PDFs page: upload, manage and ask questions about your own study material."""

from __future__ import annotations

import streamlit as st

from config import SAMPLE_PDF_PATH
from services.errors import StudyMateError
from ui.components import ai_banner, friendly_errors, page_header, show_sources
from ui.state import AppContext


def _delete(ctx: AppContext, doc_id: int) -> None:
    try:
        ctx.documents.delete(doc_id)
        st.session_state["pdf_notice"] = ("success", "PDF removed from your library.")
    except StudyMateError as exc:
        st.session_state["pdf_notice"] = ("error", exc.user_message)


def _process(ctx: AppContext, files: list[tuple[str, bytes]]) -> None:
    """Index each PDF and report one clear message per file."""
    progress = st.progress(0.0, text="Starting…")
    for i, (name, data) in enumerate(files, start=1):
        progress.progress((i - 1) / len(files), text=f"Reading {name} ({i}/{len(files)})…")
        try:
            result = ctx.documents.ingest(name, data)
            st.success(f"✅ **{result.name}** — {result.pages} pages, {result.chunks} searchable chunks.")
        except StudyMateError as exc:
            st.error(f"❌ {exc.user_message}")
        except Exception as exc:
            st.error(f"❌ '{name}' failed unexpectedly: {exc}")
    progress.progress(1.0, text="Done")


def render(ctx: AppContext) -> None:
    page_header("📄", "My PDFs", "Upload your notes and textbooks, then ask questions. Answers come only from your files.")
    ai_banner(ctx)

    notice = st.session_state.pop("pdf_notice", None)
    if notice:
        (st.success if notice[0] == "success" else st.error)(notice[1])

    # ---------------------------------------------------------------- Upload
    with st.container(border=True):
        st.subheader("📤 Upload PDFs")
        uploads = st.file_uploader(
            "Choose one or more PDF files",
            type=["pdf"],
            accept_multiple_files=True,
            key="pdf_uploader",
            help="Text-based PDFs only. Scanned pages (photos) cannot be read without OCR.",
        )
        col1, col2 = st.columns(2)
        with col1:
            process = st.button("⚙️ Process PDFs", type="primary", use_container_width=True, disabled=not uploads)
        with col2:
            sample = st.button(
                "🧪 Add sample notes (Programming in C)",
                use_container_width=True,
                disabled=not SAMPLE_PDF_PATH.exists(),
            )
        if process and uploads:
            _process(ctx, [(f.name, f.getvalue()) for f in uploads])
        if sample:
            _process(ctx, [(SAMPLE_PDF_PATH.name, SAMPLE_PDF_PATH.read_bytes())])

    # --------------------------------------------------------------- Library
    docs = ctx.db.list_documents()
    st.subheader(f"📚 Your library ({len(docs)})")
    if not docs:
        st.caption("No PDFs yet. Upload one above, or add the sample notes to try the app.")
    for doc in docs:
        with st.container(border=True):
            left, right = st.columns([5, 1])
            with left:
                st.markdown(f"**{doc['name']}**")
                st.caption(f"{doc['pages']} pages · {doc['chunks']} chunks · added {doc['uploaded_at'][:10]}")
            with right:
                st.button("🗑️ Remove", key=f"del_doc_{doc['id']}", on_click=_delete, args=(ctx, doc["id"]))

    # ------------------------------------------------------------------- Ask
    if not docs:
        return
    st.subheader("❓ Ask your PDFs")
    selected = st.multiselect(
        "Search in",
        [d["id"] for d in docs],
        default=[d["id"] for d in docs],
        format_func=lambda i: next(d["name"] for d in docs if d["id"] == i),
        key="pdf_ask_docs",
    )
    question = st.text_area(
        "Your question",
        key="pdf_question",
        placeholder="e.g. What is a pointer and how do I declare one?",
        height=90,
    )
    if st.button("🔍 Get answer", type="primary", key="pdf_ask_btn"):
        with friendly_errors():
            with st.spinner("Searching your PDFs…"):
                result = ctx.rag.answer(question, selected)
            if result.found:
                st.markdown(result.answer)
                show_sources(result.sources)
            else:
                st.warning(result.answer, icon="🔎")
