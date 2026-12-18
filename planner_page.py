"""Study Planner page: manage your syllabus and create a day-by-day plan."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from config import SAMPLE_SYLLABUS_PATH
from services.errors import StudyMateError
from services.syllabus_service import load_sample_syllabus, parse_topic_lines
from services.validation import validate_exam_date
from ui.components import STATUS_LABELS, friendly_errors, page_header
from ui.state import AppContext

WARNINGS_KEY = "plan_warnings"


# --------------------------------------------------------------- callbacks
def _notice(kind: str, text: str) -> None:
    st.session_state["planner_notice"] = (kind, text)


def _load_sample(ctx: AppContext) -> None:
    try:
        result = load_sample_syllabus(ctx.db, SAMPLE_SYLLABUS_PATH)
        _notice("success", f"Loaded {result['subjects']} new subjects ({result['topics']} topics). "
                           f"{result['skipped']} already existed.")
    except StudyMateError as exc:
        _notice("error", exc.user_message)


def _set_status(ctx: AppContext, topic_id: int) -> None:
    label = st.session_state[f"status_{topic_id}"]
    status = next(k for k, v in STATUS_LABELS.items() if v == label)
    ctx.db.set_topic_status(topic_id, status)


def _delete_topic(ctx: AppContext, topic_id: int) -> None:
    ctx.db.delete_topic(topic_id)


def _delete_subject(ctx: AppContext, subject_id: int) -> None:
    ctx.db.delete_subject(subject_id)


def _save_exam_date(ctx: AppContext, subject_id: int) -> None:
    try:
        if not st.session_state.get(f"has_exam_{subject_id}"):
            ctx.db.set_exam_date(subject_id, None)
            return
        chosen = validate_exam_date(st.session_state[f"exam_{subject_id}"])
        ctx.db.set_exam_date(subject_id, chosen)
    except StudyMateError as exc:
        _notice("error", exc.user_message)


# -------------------------------------------------------------------- tabs
def _syllabus_tab(ctx: AppContext) -> None:
    notice = st.session_state.pop("planner_notice", None)
    if notice:
        (st.success if notice[0] == "success" else st.error)(notice[1])

    top = st.columns([2, 1])
    with top[0]:
        st.caption("Add your subjects and topics, set exam dates, and mark your progress.")
    with top[1]:
        st.button("📥 Load sample syllabus", on_click=_load_sample, args=(ctx,), use_container_width=True, key="load_sample")

    # ---- Add a subject
    with st.expander("➕ Add a subject", expanded=not ctx.db.list_subjects()):
        with st.form("add_subject_form", clear_on_submit=True):
            name = st.text_input("Subject name", placeholder="e.g. Data Structures")
            has_exam = st.checkbox("I know the exam date")
            exam = st.date_input("Exam date", value=date.today(), min_value=date.today())
            topics_text = st.text_area(
                "Topics (one per line, optional)",
                placeholder="Arrays\nLinked Lists\nStacks and Queues",
                height=110,
            )
            submitted = st.form_submit_button("Add subject", type="primary")
        if submitted:
            with friendly_errors():
                exam_date = validate_exam_date(exam) if has_exam else None
                subject_id = ctx.db.add_subject(name, exam_date)
                for topic in parse_topic_lines(topics_text):
                    ctx.db.add_topic(subject_id, topic)
                st.success(f"Added '{name.strip()}'.")
                st.rerun()

    # ---- Existing subjects
    for subject in ctx.db.list_subjects():
        topics = ctx.db.list_topics(subject["id"])
        done = sum(1 for t in topics if t["status"] == "completed")
        label = f"{subject['name']} — {done}/{len(topics)} done"
        with st.expander(label):
            exam_col, check_col = st.columns([2, 1])
            current = date.fromisoformat(subject["exam_date"]) if subject["exam_date"] else None
            with check_col:
                st.checkbox(
                    "Has exam date",
                    value=current is not None,
                    key=f"has_exam_{subject['id']}",
                    on_change=_save_exam_date,
                    args=(ctx, subject["id"]),
                )
            with exam_col:
                st.date_input(
                    "Exam date",
                    value=current or date.today(),
                    key=f"exam_{subject['id']}",
                    on_change=_save_exam_date,
                    args=(ctx, subject["id"]),
                    disabled=not st.session_state.get(f"has_exam_{subject['id']}", current is not None),
                )

            for topic in topics:
                name_col, status_col, del_col = st.columns([5, 3, 1])
                name_col.markdown(topic["name"])
                status_col.selectbox(
                    f"Status of {topic['name']}",
                    list(STATUS_LABELS.values()),
                    index=list(STATUS_LABELS).index(topic["status"]),
                    key=f"status_{topic['id']}",
                    on_change=_set_status,
                    args=(ctx, topic["id"]),
                    label_visibility="collapsed",
                )
                del_col.button("✖", key=f"del_topic_{topic['id']}", on_click=_delete_topic, args=(ctx, topic["id"]),
                               help="Delete this topic")

            with st.form(f"add_topics_{subject['id']}", clear_on_submit=True):
                more = st.text_area("Add topics (one per line)", height=80, key=f"more_topics_{subject['id']}")
                if st.form_submit_button("Add topics"):
                    for topic in parse_topic_lines(more):
                        ctx.db.add_topic(subject["id"], topic)
                    st.rerun()
            st.button("🗑️ Delete this subject", key=f"del_subject_{subject['id']}",
                      on_click=_delete_subject, args=(ctx, subject["id"]))


def _plan_tab(ctx: AppContext) -> None:
    with st.container(border=True):
        col1, col2 = st.columns(2)
        with col1:
            hours = st.slider("Study hours available per day", 0.5, 12.0, 3.0, 0.5, key="plan_hours")
        with col2:
            start = st.date_input("Start date", value=date.today(), min_value=date.today(), key="plan_start")
        st.caption(
            "The plan gives more time to topics you have not started and to topics where your quiz "
            "scores were low, and fills spare time with revision."
        )
        go = st.button("🗓️ Create my plan", type="primary", key="plan_go")

    if go:
        with friendly_errors():
            plan = ctx.planner.create_plan(hours, start=start)
            ctx.planner.save_plan(plan)
            st.session_state[WARNINGS_KEY] = plan.warnings

    for warning in st.session_state.get(WARNINGS_KEY, []):
        st.warning(warning)

    saved = ctx.db.latest_plan()
    if not saved:
        st.info("No plan yet. Set your hours and click **Create my plan**.")
        return

    days = saved["plan"]
    rows = [
        {"Date": d["date"], "Subject": i["subject"], "Topic": i["topic"], "Hours": i["hours"],
         "Type": "Learn" if i["kind"] == "learn" else "Revise"}
        for d in days for i in d["items"]
    ]
    total = sum(r["Hours"] for r in rows)
    learn = sum(r["Hours"] for r in rows if r["Type"] == "Learn")
    st.markdown(
        f"**Your plan** (created {saved['created_at'][:16].replace('T', ' ')}, "
        f"{saved['hours_per_day']:g} h/day): {len(days)} days · {total:g} study hours "
        f"({learn:g} h learning, {total - learn:g} h revision)"
    )
    if rows:
        st.download_button(
            "⬇️ Download plan (CSV)",
            data=pd.DataFrame(rows).to_csv(index=False),
            file_name="studymate_plan.csv",
            mime="text/csv",
            key="plan_csv",
        )

    today_iso = date.today().isoformat()
    for index, day in enumerate(days):
        hours_day = sum(i["hours"] for i in day["items"])
        day_date = date.fromisoformat(day["date"])
        title = f"{day_date:%a, %d %b} — {hours_day:g} h" + ("  ← today" if day["date"] == today_iso else "")
        with st.expander(title, expanded=(day["date"] == today_iso or index == 0 and today_iso < day["date"])):
            if not day["items"]:
                st.caption("Free day. Nothing scheduled.")
                continue
            table = pd.DataFrame(day["items"]).rename(
                columns={"subject": "Subject", "topic": "Topic", "hours": "Hours", "kind": "Type"}
            )
            table["Type"] = table["Type"].map({"learn": "Learn", "revise": "Revise"})
            st.dataframe(table, hide_index=True, use_container_width=True)


def render(ctx: AppContext) -> None:
    page_header("📅", "Study Planner", "Build your syllabus, then get a realistic daily plan before your exams.")
    syllabus, plan = st.tabs(["📚 My Syllabus", "🗓️ Create Plan"])
    with syllabus:
        _syllabus_tab(ctx)
    with plan:
        _plan_tab(ctx)
