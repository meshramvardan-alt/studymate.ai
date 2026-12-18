"""Flashcards page: create cards from a topic or your PDFs, then study them."""

from __future__ import annotations

import random

import streamlit as st

from ui.components import ai_banner, friendly_errors, page_header, pick_source, pick_subject_and_topic
from ui.state import AppContext

DECK_KEY = "fc_deck"  # list of card ids in this study session
POS_KEY = "fc_pos"  # position inside the deck
SHOW_KEY = "fc_show_answer"
STATS_KEY = "fc_session_stats"


# --------------------------------------------------------------- callbacks
def _start_session(ctx: AppContext, subject: str | None, only_due: bool, shuffle: bool) -> None:
    cards = ctx.db.list_flashcards(subject=subject, only_due=only_due)
    ids = [c["id"] for c in cards]
    if shuffle:
        random.shuffle(ids)
    st.session_state[DECK_KEY] = ids
    st.session_state[POS_KEY] = 0
    st.session_state[SHOW_KEY] = False
    st.session_state[STATS_KEY] = {"known": 0, "again": 0}


def _reveal() -> None:
    st.session_state[SHOW_KEY] = True


def _answer(ctx: AppContext, card_id: int, knew_it: bool) -> None:
    ctx.db.record_flashcard_review(card_id, knew_it)
    st.session_state[STATS_KEY]["known" if knew_it else "again"] += 1
    st.session_state[POS_KEY] += 1
    st.session_state[SHOW_KEY] = False


def _end_session() -> None:
    for key in (DECK_KEY, POS_KEY, SHOW_KEY, STATS_KEY):
        st.session_state.pop(key, None)


def _delete(ctx: AppContext, card_id: int) -> None:
    ctx.db.delete_flashcard(card_id)


# -------------------------------------------------------------------- tabs
def _create_tab(ctx: AppContext) -> None:
    with st.container(border=True):
        selection = pick_subject_and_topic(ctx, "fc")
        count = st.slider("How many cards?", 5, 30, 10, key="fc_count")
        use_pdfs, doc_ids = pick_source(ctx, "fc")
        go = st.button("✨ Create flashcards", type="primary", key="fc_go")

    if not go:
        return
    with friendly_errors():
        if not selection.ready:
            st.error("Please choose or type a subject and a topic first.")
            return
        with st.spinner("Creating flashcards…"):
            context = None
            if use_pdfs:
                query = None if selection.is_all else selection.topic_text
                context = ctx.rag.study_context(doc_ids, topic=query)
            cards = ctx.flashcards.generate(selection.subject, selection.topic_text, count, context)
        topic_label = "All topics" if selection.is_all else selection.topic_text
        source = "PDF" if use_pdfs else "AI"
        saved = ctx.db.add_flashcards(cards, selection.subject, topic_label, source)
        st.success(f"Saved {saved} new flashcards. Open the **Study** tab to practise them.")
        for card in cards[:3]:
            st.markdown(f"**Q:** {card['question']}")
            st.caption(f"A: {card['answer']}")


def _study_tab(ctx: AppContext) -> None:
    stats = ctx.db.flashcard_stats()
    if stats["total"] == 0:
        st.info("You have no flashcards yet. Create some in the **Create** tab.")
        return

    deck = st.session_state.get(DECK_KEY)
    if deck is None:
        subjects = sorted({c["subject"] for c in ctx.db.list_flashcards() if c["subject"]})
        col1, col2, col3 = st.columns(3)
        with col1:
            subject = st.selectbox("Deck", ["All subjects"] + subjects, key="fc_deck_subject")
        with col2:
            only_due = st.checkbox(f"Only cards due ({stats['due']})", value=stats["due"] > 0, key="fc_only_due")
        with col3:
            shuffle = st.checkbox("Shuffle", value=True, key="fc_shuffle")
        st.button(
            "▶️ Start studying",
            type="primary",
            on_click=_start_session,
            args=(ctx, None if subject == "All subjects" else subject, only_due, shuffle),
            key="fc_start",
        )
        return

    position = st.session_state[POS_KEY]
    session = st.session_state[STATS_KEY]

    if not deck:
        st.info("No cards match this deck. Try turning off 'Only cards due'.")
        st.button("⬅️ Back", on_click=_end_session, key="fc_back_empty")
        return

    if position >= len(deck):
        st.success(f"🎉 Session complete! You knew **{session['known']}** and need to practise **{session['again']}**.")
        st.button("🏁 Finish", on_click=_end_session, type="primary", key="fc_finish")
        return

    cards = {c["id"]: c for c in ctx.db.list_flashcards()}
    card = cards.get(deck[position])
    if card is None:  # deleted while studying
        st.session_state[POS_KEY] += 1
        st.rerun()

    st.progress(position / len(deck), text=f"Card {position + 1} of {len(deck)}")
    with st.container(border=True):
        st.caption(f"{card['subject'] or ''} · {card['topic'] or ''}")
        st.markdown(f"### {card['question']}")
        if st.session_state.get(SHOW_KEY):
            st.divider()
            st.markdown(card["answer"])

    if not st.session_state.get(SHOW_KEY):
        st.button("👁️ Show answer", on_click=_reveal, type="primary", use_container_width=True, key="fc_show")
    else:
        col1, col2 = st.columns(2)
        with col1:
            st.button(
                "😕 Need more practice",
                on_click=_answer,
                args=(ctx, card["id"], False),
                use_container_width=True,
                key="fc_again",
            )
        with col2:
            st.button(
                "✅ I knew it",
                on_click=_answer,
                args=(ctx, card["id"], True),
                type="primary",
                use_container_width=True,
                key="fc_known",
            )
    st.button("⏹️ End session", on_click=_end_session, key="fc_end")


def _library_tab(ctx: AppContext) -> None:
    cards = ctx.db.list_flashcards()
    if not cards:
        st.caption("Your cards will appear here.")
        return
    st.caption(f"{len(cards)} cards. Showing the newest 50.")
    for card in reversed(cards[-50:]):
        with st.expander(f"{card['question']}"):
            st.markdown(card["answer"])
            st.caption(
                f"{card['subject'] or '-'} · {card['topic'] or '-'} · reviewed {card['times_reviewed']}x · "
                f"known {card['times_known']}x"
            )
            st.button("🗑️ Delete", on_click=_delete, args=(ctx, card["id"]), key=f"fc_del_{card['id']}")


def render(ctx: AppContext) -> None:
    page_header("🃏", "Flashcards", "Make question-and-answer cards, then practise until you know them.")
    ai_banner(ctx)
    create, study, library = st.tabs(["✨ Create", "🔁 Study", "📚 All cards"])
    with create:
        _create_tab(ctx)
    with study:
        _study_tab(ctx)
    with library:
        _library_tab(ctx)
