"""Exam Preparation page: practice questions, answers and revision notes."""

from __future__ import annotations

import re

import streamlit as st

from ui.components import ai_banner, friendly_errors, page_header, pick_source, pick_subject_and_topic
from ui.state import AppContext

RESULT_KEY = "exam_result"


def _file_name(kind: str, subject: str) -> str:
    base = re.sub(r"[^A-Za-z0-9]+", "_", f"{subject}_{kind}").strip("_").lower()
    return f"{base or 'exam_material'}.md"


def render(ctx: AppContext) -> None:
    page_header("📝", "Exam Preparation", "2, 5 and 10 mark answers, MCQs, practice papers and revision summaries.")
    ai_banner(ctx)

    with st.container(border=True):
        selection = pick_subject_and_topic(ctx, "exam")
        kind = st.selectbox("What do you want to create?", ctx.exam.kinds, key="exam_kind")
        count = 5
        if ctx.exam.needs_count(kind):
            count = st.slider("How many questions?", 1, 15, 5, key="exam_count")
        use_pdfs, doc_ids = pick_source(ctx, "exam")
        go = st.button("✨ Generate", type="primary", key="exam_go")

    if go:
        with friendly_errors():
            if not selection.ready:
                st.error("Please choose or type a subject and a topic first.")
            else:
                with st.spinner("Writing your material… this can take 10–30 seconds."):
                    context = None
                    if use_pdfs:
                        query = None if selection.is_all else selection.topic_text
                        context = ctx.rag.study_context(doc_ids, topic=query)
                    text = ctx.exam.generate(kind, selection.subject, selection.topic_text, count, context)
                st.session_state[RESULT_KEY] = {
                    "text": text,
                    "kind": kind,
                    "subject": selection.subject,
                    "from_pdfs": use_pdfs,
                }

    result = st.session_state.get(RESULT_KEY)
    if result:
        st.divider()
        source_note = "from your PDFs" if result["from_pdfs"] else "from AI general knowledge"
        st.caption(f"{result['kind']} · {result['subject']} · {source_note}")
        st.markdown(result["text"])
        st.download_button(
            "⬇️ Download as Markdown",
            data=result["text"],
            file_name=_file_name(result["kind"], result["subject"]),
            mime="text/markdown",
            key="exam_download",
        )
        st.caption("Always check important facts and formulas against your textbook or class notes.")
