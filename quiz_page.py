"""Quiz page: answer questions, get a score, explanations and weak topics."""

from __future__ import annotations

import streamlit as st

from agents.quiz_agent import DIFFICULTIES, QuizAgent
from ui.components import ai_banner, friendly_errors, page_header, pick_source, pick_subject_and_topic
from ui.state import AppContext

QUIZ_KEY = "quiz_active"
RESULT_KEY = "quiz_result"
LETTERS = "ABCD"


def _reset() -> None:
    st.session_state.pop(QUIZ_KEY, None)
    st.session_state.pop(RESULT_KEY, None)


def _retry() -> None:
    """Take the same questions again with fresh (empty) answer boxes."""
    quiz = st.session_state.get(QUIZ_KEY)
    if quiz:
        quiz["round"] += 1
    st.session_state.pop(RESULT_KEY, None)


def _setup(ctx: AppContext) -> None:
    with st.container(border=True):
        selection = pick_subject_and_topic(ctx, "quiz")
        col1, col2 = st.columns(2)
        with col1:
            number = st.slider("Number of questions", 3, 15, 5, key="quiz_n")
        with col2:
            difficulty = st.select_slider("Difficulty", DIFFICULTIES, value="Medium", key="quiz_diff")
        use_pdfs, doc_ids = pick_source(ctx, "quiz")
        start = st.button("🚀 Start quiz", type="primary", key="quiz_start")

    if not start:
        return
    with friendly_errors():
        if not selection.ready:
            st.error("Please choose or type a subject and a topic first.")
            return
        with st.spinner("Writing your quiz…"):
            context = None
            if use_pdfs:
                query = None if selection.is_all else selection.topic_text
                context = ctx.rag.study_context(doc_ids, topic=query)
            questions = ctx.quiz.generate(
                selection.subject, selection.topics, number, difficulty, context
            )
        st.session_state[QUIZ_KEY] = {
            "questions": questions,
            "subject": selection.subject,
            "topic": None if selection.is_all else selection.topic_text,
            "round": 0,
        }
        st.rerun()


def _take(ctx: AppContext, quiz: dict) -> None:
    questions = quiz["questions"]
    st.subheader(f"{quiz['subject']} · {len(questions)} questions")
    with st.form(f"quiz_form_{quiz['round']}"):
        for i, q in enumerate(questions):
            st.markdown(f"**Q{i + 1}. {q.question}**")
            st.radio(
                f"Answer for question {i + 1}",
                range(4),
                index=None,
                format_func=lambda j, q=q: f"{LETTERS[j]}. {q.options[j]}",
                key=f"quiz_{quiz['round']}_q{i}",
                label_visibility="collapsed",
            )
            st.write("")
        submitted = st.form_submit_button("✅ Submit answers", type="primary")

    st.button("✖️ Cancel quiz", on_click=_reset, key="quiz_cancel")

    if not submitted:
        return
    answers = {i: st.session_state.get(f"quiz_{quiz['round']}_q{i}") for i in range(len(questions))}
    result = QuizAgent.grade(questions, answers)
    with friendly_errors():
        ctx.progress.record_quiz_result(
            quiz["subject"],
            quiz["topic"],
            [{"topic": d["topic"], "question": d["question"], "correct": d["correct"]} for d in result.details],
        )
    st.session_state[RESULT_KEY] = result
    st.rerun()


def _show_result(ctx: AppContext, quiz: dict) -> None:
    result = st.session_state[RESULT_KEY]
    questions = quiz["questions"]

    emoji = "🏆" if result.percent >= 80 else "👍" if result.percent >= 60 else "💪"
    st.subheader(f"{emoji} You scored {result.score}/{result.total} ({result.percent}%)")
    st.progress(result.percent / 100)

    skipped = sum(1 for d in result.details if d["chosen"] is None)
    if skipped:
        st.caption(f"{skipped} question(s) were left unanswered and counted as wrong.")

    st.markdown("#### Topic-wise result")
    for topic, (got, total) in sorted(result.by_topic.items(), key=lambda kv: kv[1][0] / kv[1][1]):
        pct = round(100 * got / total)
        flag = "⚠️ needs revision" if pct < 60 else "✅ good"
        st.markdown(f"- **{topic}**: {got}/{total} ({pct}%) — {flag}")

    st.markdown("#### Review your answers")
    for d, q in zip(result.details, questions):
        icon = "✅" if d["correct"] else "❌"
        with st.expander(f"{icon} Q{d['index'] + 1}. {q.question}", expanded=not d["correct"]):
            mine = "Not answered" if d["chosen"] is None else f"{LETTERS[d['chosen']]}. {q.options[d['chosen']]}"
            st.markdown(f"**Your answer:** {mine}")
            st.markdown(f"**Correct answer:** {LETTERS[q.correct_index]}. {q.options[q.correct_index]}")
            st.markdown(f"**Why:** {q.explanation}")

    weak = ctx.progress.weak_topics()
    if weak:
        st.markdown("#### ⚠️ Your weak topics so far")
        for w in weak[:6]:
            st.markdown(f"- **{w['topic']}** ({w['subject']}): {w['accuracy']:.0f}% over {w['total']} answers")

    col1, col2 = st.columns(2)
    with col1:
        st.button("🔄 Try the same questions again", on_click=_retry, use_container_width=True, key="quiz_retry")
    with col2:
        st.button("🆕 New quiz", on_click=_reset, use_container_width=True, key="quiz_new")


def render(ctx: AppContext) -> None:
    page_header("🧠", "Quiz", "Test yourself, see your score and find the topics you should revise.")
    ai_banner(ctx)

    quiz = st.session_state.get(QUIZ_KEY)
    if not quiz:
        _setup(ctx)
    elif RESULT_KEY in st.session_state:
        _show_result(ctx, quiz)
    else:
        _take(ctx, quiz)
