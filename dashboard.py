"""Dashboard page: your progress at a glance."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from config import SAMPLE_SYLLABUS_PATH
from services.syllabus_service import load_sample_syllabus
from ui.components import friendly_errors, metric_card, page_header
from ui.state import (
    PAGE_EXAM,
    PAGE_FLASHCARDS,
    PAGE_PDFS,
    PAGE_PLANNER,
    PAGE_QUIZ,
    PAGE_TUTOR,
    AppContext,
    go_to,
)


def _load_sample(ctx: AppContext) -> None:
    result = load_sample_syllabus(ctx.db, SAMPLE_SYLLABUS_PATH)
    st.session_state["dashboard_notice"] = (
        f"Loaded {result['subjects']} subjects and {result['topics']} topics."
    )


def _countdown(days_left: int | None) -> str:
    if days_left is None:
        return '<span class="sm-badge warn">No exam date</span>'
    if days_left < 0:
        return '<span class="sm-badge bad">Exam passed</span>'
    css = "bad" if days_left <= 7 else "warn" if days_left <= 21 else "ok"
    return f'<span class="sm-badge {css}">{days_left} days left</span>'


def render(ctx: AppContext) -> None:
    page_header("🏠", "Dashboard", f"Your study progress · {date.today():%A, %d %B %Y}")

    notice = st.session_state.pop("dashboard_notice", None)
    if notice:
        st.success(notice)

    summary = ctx.progress.summary()

    # ---- First visit: show how to get started (only when there is nothing to show yet)
    has_activity = summary["quizzes_taken"] > 0 or summary["flashcards_total"] > 0
    if summary["subjects"] == 0 and not has_activity:
        with st.container(border=True):
            st.subheader("👋 Welcome to StudyMate AI")
            st.write(
                "Start by adding your subjects. The quickest way is to load a **sample "
                "first-year CSE syllabus** and look around. You can add your own subjects any time "
                "in **📅 Study Planner**."
            )
            col1, col2 = st.columns(2)
            with col1:
                with friendly_errors():
                    st.button(
                        "📥 Load sample syllabus",
                        on_click=_load_sample,
                        args=(ctx,),
                        type="primary",
                        use_container_width=True,
                    )
            with col2:
                st.button(
                    "➕ Add my own subjects",
                    on_click=go_to,
                    args=(PAGE_PLANNER,),
                    use_container_width=True,
                )
        return

    # ---- Number cards
    cols = st.columns(4)
    with cols[0]:
        metric_card("Overall progress", f"{summary['completion_percent']}%", "of all topics completed")
    with cols[1]:
        metric_card(
            "Topics done",
            f"{summary['topics_completed']}/{summary['topics_total']}",
            f"{summary['topics_in_progress']} in progress",
        )
    with cols[2]:
        avg = summary["average_quiz_percent"]
        metric_card(
            "Average quiz score",
            f"{avg}%" if avg is not None else "—",
            f"{summary['quizzes_taken']} quizzes taken",
        )
    with cols[3]:
        metric_card(
            "Flashcards due",
            str(summary["flashcards_due"]),
            f"{summary['flashcards_total']} cards in total",
        )
    st.write("")

    # ---- Subjects
    st.subheader("📚 Subjects")
    if summary["subjects"] == 0:
        st.caption("You have not added any subjects yet. Add them in 📅 Study Planner to track topics and exam dates.")
    for row in ctx.progress.subject_progress():
        with st.container(border=True):
            left, right = st.columns([3, 1])
            with left:
                st.markdown(f"**{row['subject']}**")
                st.progress(row["percent"] / 100, text=f"{row['completed']}/{row['total']} topics completed")
            with right:
                st.markdown(_countdown(row["days_left"]), unsafe_allow_html=True)
                if row["exam_date"]:
                    st.caption(f"Exam: {row['exam_date']:%d %b %Y}")

    # ---- Today's plan
    plan = ctx.db.latest_plan()
    if plan:
        today_iso = date.today().isoformat()
        today_items = next((d["items"] for d in plan["plan"] if d["date"] == today_iso), None)
        st.subheader("🗓️ Today's plan")
        if today_items:
            table = pd.DataFrame(today_items).rename(
                columns={"subject": "Subject", "topic": "Topic", "hours": "Hours", "kind": "Type"}
            )
            table["Type"] = table["Type"].map({"learn": "Learn", "revise": "Revise"})
            st.dataframe(table, hide_index=True, use_container_width=True)
        else:
            st.caption("Nothing is scheduled for today in your saved plan. Create a new one in 📅 Study Planner.")

    # ---- Weak topics and revision
    left, right = st.columns(2)
    with left:
        st.subheader("🔁 Needs revision")
        revision = ctx.progress.revision_needed()
        if revision:
            for item in revision[:8]:
                st.markdown(f"- **{item['topic']}** ({item['subject']}) — {item['reason']}")
        else:
            st.caption("Nothing to revise right now. Take a quiz to find weak spots.")
    with right:
        st.subheader("⚠️ Weak topics")
        weak = ctx.progress.weak_topics()
        if weak:
            table = pd.DataFrame(weak)[["subject", "topic", "correct", "total", "accuracy"]]
            table.columns = ["Subject", "Topic", "Correct", "Answered", "Accuracy %"]
            st.dataframe(table, hide_index=True, use_container_width=True)
        else:
            st.caption("No weak topics yet. Quiz results will show up here.")

    # ---- Quiz history
    attempts = ctx.db.list_quiz_attempts(limit=15)
    if attempts:
        st.subheader("📈 Recent quizzes")
        history = pd.DataFrame(attempts)
        history["Score %"] = (100 * history["score"] / history["num_questions"]).round().astype(int)
        history["When"] = pd.to_datetime(history["created_at"]).dt.strftime("%d %b, %H:%M")
        st.line_chart(history.iloc[::-1].reset_index(drop=True)["Score %"], height=180)
        shown = history[["When", "subject", "topic", "score", "num_questions", "Score %"]]
        shown.columns = ["When", "Subject", "Topic", "Score", "Out of", "Score %"]
        st.dataframe(shown, hide_index=True, use_container_width=True)

    # ---- Quick actions
    st.subheader("⚡ Quick actions")
    actions = st.columns(5)
    for col, (label, page) in zip(
        actions,
        [
            ("🎓 Ask the tutor", PAGE_TUTOR),
            ("📄 Upload PDFs", PAGE_PDFS),
            ("📝 Practice questions", PAGE_EXAM),
            ("🧠 Take a quiz", PAGE_QUIZ),
            ("🃏 Flashcards", PAGE_FLASHCARDS),
        ],
    ):
        with col:
            st.button(label, on_click=go_to, args=(page,), use_container_width=True, key=f"qa_{page}")
