"""StudyMate AI - the app's front door.

Run it with:   streamlit run app.py

Streamlit re-runs this file from top to bottom every time you click something.
So this file only does three things: set up the page, draw the sidebar, and
show the page you picked.
"""

import streamlit as st

# set_page_config must be the very first Streamlit command.
st.set_page_config(
    page_title="StudyMate AI",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="auto",  # open on computers, collapsed on phones
)

from services.errors import StudyMateError  # noqa: E402
from ui import dashboard, exam_page, flashcards_page, pdf_page, planner_page, quiz_page, tutor_page  # noqa: E402
from ui.state import (  # noqa: E402
    PAGE_DASHBOARD,
    PAGE_EXAM,
    PAGE_FLASHCARDS,
    PAGE_LABELS,
    PAGE_PDFS,
    PAGE_PLANNER,
    PAGE_QUIZ,
    PAGE_TUTOR,
    get_context,
)
from ui.theme import inject_css  # noqa: E402

PAGES = {
    PAGE_DASHBOARD: dashboard.render,
    PAGE_TUTOR: tutor_page.render,
    PAGE_PDFS: pdf_page.render,
    PAGE_EXAM: exam_page.render,
    PAGE_QUIZ: quiz_page.render,
    PAGE_FLASHCARDS: flashcards_page.render,
    PAGE_PLANNER: planner_page.render,
}


def main() -> None:
    inject_css()

    # The sidebar (typing a key here is kept only for this browser session).
    with st.sidebar:
        st.markdown(
            '<div class="sm-brand">Study<span>Mate</span> AI</div>'
            '<div class="sm-tagline">Your personal study assistant</div>',
            unsafe_allow_html=True,
        )
        st.radio("Navigate", PAGE_LABELS, key="nav_page", label_visibility="collapsed")
        st.divider()
        with st.expander("🔑 OpenAI API key"):
            st.text_input(
                "Paste your key (optional)",
                type="password",
                key="api_key_input",
                help="Used only for this session and never saved to disk. You can also put it in the .env file.",
            )

    try:
        ctx = get_context()
    except StudyMateError as exc:
        st.error(exc.user_message)
        st.stop()

    with st.sidebar:
        if ctx.llm.is_configured:
            st.markdown('<span class="sm-badge ok">AI connected</span>', unsafe_allow_html=True)
            st.caption(f"Model: {ctx.settings.chat_model}")
        else:
            st.markdown('<span class="sm-badge warn">No API key</span>', unsafe_allow_html=True)
            st.caption("AI features are off until you add a key.")

    PAGES[st.session_state["nav_page"]](ctx)


main()
