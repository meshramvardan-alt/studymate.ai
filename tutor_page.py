"""AI Tutor page: a chat with a patient teacher."""

from __future__ import annotations

import streamlit as st

from ui.components import (
    STATUS_LABELS,
    ai_banner,
    friendly_errors,
    page_header,
    show_sources,
)
from ui.state import AppContext

HISTORY_KEY = "tutor_history"
PENDING_KEY = "tutor_pending"

EXAMPLES = [
    "Explain pointers in C with a simple example",
    "What is the difference between a while loop and a do-while loop?",
    "Find the eigenvalues of the matrix [[2, 1], [1, 2]]",
    "Explain Kirchhoff's voltage law with an example",
]


def _queue(question: str) -> None:
    st.session_state[PENDING_KEY] = question


def _clear_chat() -> None:
    st.session_state[HISTORY_KEY] = []


def _mark_studied(ctx: AppContext, topic_id: int) -> None:
    ctx.db.set_topic_status(topic_id, "completed")
    st.session_state["tutor_notice"] = "Great work! The topic is marked as completed."


def render(ctx: AppContext) -> None:
    page_header("🎓", "AI Tutor", "Ask anything. Explanations in simple English, with examples and exam tips.")
    ai_banner(ctx)
    history: list[dict] = st.session_state.setdefault(HISTORY_KEY, [])

    # ---- Options
    subjects = ctx.db.list_subjects()
    docs = ctx.db.list_documents()
    with st.expander("⚙️ Teaching options", expanded=not history):
        col1, col2 = st.columns(2)
        with col1:
            mode = st.selectbox("How should I explain?", ctx.tutor.modes, key="tutor_mode")
        with col2:
            subject = st.selectbox(
                "Subject (optional)", ["Any subject"] + [s["name"] for s in subjects], key="tutor_subject"
            )
        use_pdfs = False
        doc_ids: list[int] | None = None
        if docs:
            use_pdfs = st.toggle("Answer only from my uploaded PDFs", key="tutor_use_pdfs")
            if use_pdfs:
                doc_ids = st.multiselect(
                    "Which PDFs?",
                    [d["id"] for d in docs],
                    default=[d["id"] for d in docs],
                    format_func=lambda i: next(d["name"] for d in docs if d["id"] == i),
                    key="tutor_docs",
                )
        st.button("🗑️ Clear chat", on_click=_clear_chat, key="tutor_clear")

    # ---- Example questions for a first-time visit
    if not history:
        st.markdown("**Try one of these:**")
        cols = st.columns(2)
        for i, example in enumerate(EXAMPLES):
            with cols[i % 2]:
                st.button(example, on_click=_queue, args=(example,), use_container_width=True, key=f"ex_{i}")

    # ---- Show the conversation so far
    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            show_sources(message.get("sources"))

    # ---- New question (typed, or clicked from the examples)
    prompt = st.chat_input("Type your question here…") or st.session_state.pop(PENDING_KEY, None)
    if prompt:
        with st.chat_message("user"):
            st.markdown(prompt)
        past = [(m["role"], m["content"]) for m in history]
        with st.chat_message("assistant"):
            with friendly_errors():
                with st.spinner("Thinking…"):
                    if use_pdfs:
                        result = ctx.rag.answer(prompt, doc_ids)
                        reply, sources = result.answer, result.sources
                    else:
                        chosen = None if subject == "Any subject" else subject
                        reply = ctx.tutor.respond(prompt, mode=mode, subject=chosen, history=past)
                        sources = None
                st.markdown(reply)
                show_sources(sources)
                history.append({"role": "user", "content": prompt})
                history.append({"role": "assistant", "content": reply, "sources": sources})

    # ---- Mark progress
    notice = st.session_state.pop("tutor_notice", None)
    if notice:
        st.success(notice)
    topics = ctx.db.list_topics()
    if topics:
        with st.expander("✅ Finished studying a topic? Mark it as completed"):
            topic_id = st.selectbox(
                "Topic",
                [t["id"] for t in topics],
                format_func=lambda i: next(
                    f"{t['subject']} → {t['name']}  ({STATUS_LABELS[t['status']]})" for t in topics if t["id"] == i
                ),
                key="tutor_mark_topic",
            )
            st.button("Mark as completed", on_click=_mark_studied, args=(ctx, topic_id), key="tutor_mark_btn")
