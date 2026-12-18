"""Shared "toolbox" for every page.

get_context() builds ONE object (AppContext) that holds the database, the AI
service and all agents. Pages receive it, so they never create their own.

st.cache_resource keeps heavy objects (database connection helper, search
index) alive between button clicks, so the app stays fast.
"""

from __future__ import annotations

from dataclasses import dataclass

import streamlit as st
from langchain_openai import OpenAIEmbeddings

from agents.exam_agent import ExamAgent
from agents.flashcard_agent import FlashcardAgent
from agents.planner_agent import PlannerAgent
from agents.quiz_agent import QuizAgent
from agents.tutor_agent import TutorAgent
from config import Settings, load_settings
from database.db import Database
from services.document_service import DocumentService
from services.llm_service import LLMService
from services.progress_service import ProgressService
from services.rag_service import RAGService
from services.vector_store import VectorStoreService, collection_name_for

PAGE_DASHBOARD = "🏠 Dashboard"
PAGE_TUTOR = "🎓 AI Tutor"
PAGE_PDFS = "📄 My PDFs"
PAGE_EXAM = "📝 Exam Preparation"
PAGE_QUIZ = "🧠 Quiz"
PAGE_FLASHCARDS = "🃏 Flashcards"
PAGE_PLANNER = "📅 Study Planner"
PAGE_LABELS = [
    PAGE_DASHBOARD,
    PAGE_TUTOR,
    PAGE_PDFS,
    PAGE_EXAM,
    PAGE_QUIZ,
    PAGE_FLASHCARDS,
    PAGE_PLANNER,
]


@dataclass
class AppContext:
    settings: Settings
    db: Database
    llm: LLMService
    vector_store: VectorStoreService
    documents: DocumentService
    rag: RAGService
    progress: ProgressService
    tutor: TutorAgent
    exam: ExamAgent
    quiz: QuizAgent
    flashcards: FlashcardAgent
    planner: PlannerAgent


@st.cache_resource(show_spinner=False)
def _database(db_path: str) -> Database:
    return Database(db_path)


@st.cache_resource(show_spinner=False)
def _vector_store(chroma_dir: str, model: str, api_key: str, timeout: int) -> VectorStoreService:
    embeddings = None
    if api_key:
        embeddings = OpenAIEmbeddings(
            model=model,
            api_key=api_key,
            timeout=timeout,
            max_retries=2,
            # Our chunks are small, and skipping the length check avoids a one-time
            # tokenizer download.
            check_embedding_ctx_length=False,
        )
    return VectorStoreService(chroma_dir, embeddings, collection_name_for(model))


def resolve_api_key(settings: Settings) -> str:
    """A key typed in the sidebar wins over the one in .env. Returns '' if unusable."""
    typed = str(st.session_state.get("api_key_input", "")).strip()
    key = typed or settings.openai_api_key
    return "" if (not key or key.lower().startswith("your")) else key


def get_context() -> AppContext:
    settings = load_settings()
    api_key = resolve_api_key(settings)

    db = _database(str(settings.db_path))
    llm = LLMService(api_key, settings.chat_model, settings.request_timeout)
    store = _vector_store(
        str(settings.chroma_dir), settings.embedding_model, api_key, settings.request_timeout
    )
    progress = ProgressService(db)
    return AppContext(
        settings=settings,
        db=db,
        llm=llm,
        vector_store=store,
        documents=DocumentService(
            db,
            store,
            max_upload_mb=settings.max_upload_mb,
            min_chars_per_page=settings.min_chars_per_page,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        ),
        rag=RAGService(store, llm, k=settings.retrieval_k, max_distance=settings.max_distance),
        progress=progress,
        tutor=TutorAgent(llm),
        exam=ExamAgent(llm),
        quiz=QuizAgent(llm),
        flashcards=FlashcardAgent(llm),
        planner=PlannerAgent(db, progress),
    )


def go_to(page: str) -> None:
    """Use as a button callback: on_click=go_to, args=(PAGE_QUIZ,)."""
    st.session_state["nav_page"] = page
