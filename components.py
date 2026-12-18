"""Small reusable pieces of interface used by several pages."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterator

import streamlit as st

from services.errors import StudyMateError
from ui.state import AppContext

logger = logging.getLogger(__name__)

OTHER = "✏️ Other (type my own)"
ALL_TOPICS = "📚 All topics"
GENERAL_SOURCE = "General knowledge (AI teacher)"
PDF_SOURCE = "My uploaded PDFs only"

STATUS_LABELS = {
    "not_started": "⬜ Not started",
    "in_progress": "🟡 In progress",
    "completed": "✅ Completed",
}


def page_header(icon: str, title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="sm-hero"><h1>{icon} {title}</h1><p>{subtitle}</p></div>',
        unsafe_allow_html=True,
    )


def metric_card(label: str, value: str, hint: str = "") -> None:
    """Only ever pass text created by the app itself here (it is shown as HTML)."""
    st.markdown(
        f'<div class="sm-metric"><div class="label">{label}</div>'
        f'<div class="value">{value}</div><div class="hint">{hint}</div></div>',
        unsafe_allow_html=True,
    )


@contextmanager
def friendly_errors() -> Iterator[None]:
    """Show problems as a clear message instead of a red Python traceback."""
    try:
        yield
    except StudyMateError as exc:
        st.error(exc.user_message)
    except Exception as exc:  # last safety net; the details go to the log for debugging
        logger.exception("Unexpected error")
        st.error(f"Something unexpected went wrong: {exc}. Please try again.")


def ai_banner(ctx: AppContext) -> None:
    if not ctx.llm.is_configured:
        st.warning(
            "🔑 AI features need an OpenAI API key. Add it to your `.env` file "
            "(see `.env.example`) or paste it in the sidebar. The Dashboard, Study Planner "
            "and syllabus tools work without it.",
            icon="⚠️",
        )


@dataclass
class TopicSelection:
    subject: str
    topic_text: str
    topics: list[str] = field(default_factory=list)
    is_all: bool = False

    @property
    def ready(self) -> bool:
        return bool(self.subject and self.topic_text)


def pick_subject_and_topic(ctx: AppContext, key: str, allow_all: bool = True) -> TopicSelection:
    """Subject and topic dropdowns that read from your syllabus, with a 'type my own' option."""
    subjects = ctx.db.list_subjects()
    choice = st.selectbox("Subject", [s["name"] for s in subjects] + [OTHER], key=f"{key}_subject")

    if choice == OTHER:
        subject = st.text_input("Subject name", key=f"{key}_subject_custom", placeholder="e.g. Data Structures")
        topic = st.text_input("Topic", key=f"{key}_topic_custom", placeholder="e.g. Linked lists")
        topic = topic.strip()
        return TopicSelection(subject.strip(), topic, [topic] if topic else [])

    subject_row = next(s for s in subjects if s["name"] == choice)
    topic_names = [t["name"] for t in ctx.db.list_topics(subject_row["id"])]
    options = ([ALL_TOPICS] if allow_all and topic_names else []) + topic_names + [OTHER]
    topic_choice = st.selectbox("Topic", options, key=f"{key}_topic")

    if topic_choice == OTHER:
        topic = st.text_input("Topic", key=f"{key}_topic_custom2", placeholder="e.g. Pointer arithmetic").strip()
        return TopicSelection(choice, topic, [topic] if topic else [])
    if topic_choice == ALL_TOPICS:
        joined = ", ".join(topic_names)
        return TopicSelection(choice, joined[:1400], topic_names, is_all=True)
    return TopicSelection(choice, topic_choice, [topic_choice])


def pick_source(ctx: AppContext, key: str) -> tuple[bool, list[int] | None]:
    """Let the student choose: AI general knowledge, or only their uploaded PDFs.

    Returns (use_pdfs, doc_ids).
    """
    docs = ctx.db.list_documents()
    source = st.radio(
        "Where should the material come from?",
        [GENERAL_SOURCE, PDF_SOURCE],
        key=f"{key}_source",
        horizontal=True,
    )
    if source == GENERAL_SOURCE:
        return False, None
    if not docs:
        st.info("You have not uploaded any PDFs yet. Go to **📄 My PDFs** to add some.")
        return True, []
    chosen = st.multiselect(
        "Which PDFs?",
        [d["id"] for d in docs],
        default=[d["id"] for d in docs],
        format_func=lambda doc_id: next(d["name"] for d in docs if d["id"] == doc_id),
        key=f"{key}_docs",
    )
    return True, chosen


def show_sources(sources) -> None:
    """Display the PDF passages an answer was based on."""
    if not sources:
        return
    with st.expander(f"📎 Sources ({len(sources)})"):
        for s in sources:
            st.markdown(f"**{s.file}** — page {s.page}")
            st.caption(s.snippet + ("…" if len(s.snippet) >= 300 else ""))
