import random

import pytest

from agents.exam_agent import ExamAgent
from agents.flashcard_agent import FlashcardAgent
from agents.quiz_agent import QuizAgent, QuizQuestion
from agents.tutor_agent import MAX_HISTORY_MESSAGES, TutorAgent
from services.errors import InputValidationError, LLMError
from tests.helpers import FakeLLM


def _item(question="What is a pointer?", options=None, correct=0, topic="Pointers", explanation="It stores an address."):
    return {
        "question": question,
        "options": options or ["Address holder", "Loop", "Array", "Comment"],
        "correct_index": correct,
        "explanation": explanation,
        "topic": topic,
    }


# ------------------------------------------------------------------ Quiz
def test_parse_questions_keeps_correct_answer_after_shuffle():
    for seed in range(20):
        questions = QuizAgent.parse_questions(
            {"questions": [_item(correct=2, options=["a", "b", "right", "d"])]},
            allowed_topics=["Pointers"],
            rng=random.Random(seed),
        )
        q = questions[0]
        assert q.options[q.correct_index] == "right"
        assert sorted(q.options) == ["a", "b", "d", "right"]


def test_parse_questions_drops_broken_items_and_fixes_topics():
    data = {
        "questions": [
            _item(topic="pointers"),  # wrong capitalisation: still mapped to "Pointers"
            _item(question="Q2", options=["only", "three", "options"]),  # 3 options -> dropped
            _item(question="Q3", options=["a", "a", "b", "c"]),  # duplicate options -> dropped
            _item(question="Q4", correct=7),  # index out of range -> dropped
            {"nonsense": True},  # missing fields -> dropped
            _item(question="Q6", topic="Something else"),  # unknown topic -> fallback
        ]
    }
    questions = QuizAgent.parse_questions(data, allowed_topics=["Pointers", "Loops"])
    assert [q.question for q in questions] == ["What is a pointer?", "Q6"]
    assert questions[0].topic == "Pointers"
    assert questions[1].topic == "General"


def test_parse_questions_with_nothing_valid_raises():
    with pytest.raises(LLMError):
        QuizAgent.parse_questions({"questions": []}, allowed_topics=["X"])


def _question(correct_index, topic):
    return QuizQuestion("Q", ["a", "b", "c", "d"], correct_index, "because", topic)


def test_grading_scores_topics_and_unanswered():
    questions = [_question(0, "Loops"), _question(1, "Loops"), _question(2, "Pointers"), _question(3, "Pointers")]
    result = QuizAgent.grade(questions, {0: 0, 1: 0, 2: 2, 3: None})
    assert (result.score, result.total, result.percent) == (2, 4, 50)
    assert result.by_topic == {"Loops": (1, 2), "Pointers": (1, 2)}
    assert [d["correct"] for d in result.details] == [True, False, True, False]
    assert result.details[3]["chosen"] is None


def test_generate_validates_input_and_limits_count():
    llm = FakeLLM(json_data={"questions": [_item(question=f"Q{i}") for i in range(6)]})
    agent = QuizAgent(llm, rng=random.Random(1))
    assert len(agent.generate("C Programming", ["Pointers"], num_questions=3)) == 3
    assert "Pointers" in llm.calls[0]["user"]
    with pytest.raises(InputValidationError):
        agent.generate("C Programming", ["Pointers"], num_questions=99)
    with pytest.raises(InputValidationError):
        agent.generate("", ["Pointers"])


# ------------------------------------------------------------- Flashcards
def test_flashcards_are_cleaned():
    cards = FlashcardAgent.parse_cards(
        {
            "cards": [
                {"question": "What is RAM?", "answer": "Temporary memory"},
                {"question": "what is ram?", "answer": "duplicate"},
                {"question": "No answer", "answer": ""},
                "not a dict",
            ]
        }
    )
    assert cards == [{"question": "What is RAM?", "answer": "Temporary memory"}]
    with pytest.raises(LLMError):
        FlashcardAgent.parse_cards({"cards": []})


def test_flashcard_generation_passes_pdf_context():
    llm = FakeLLM(json_data={"cards": [{"question": "Q?", "answer": "A."}]})
    FlashcardAgent(llm).generate("C", "Loops", 5, context="[1] loops text")
    assert "Use ONLY the study material" in llm.calls[0]["user"]
    assert "[1] loops text" in llm.calls[0]["user"]


# ------------------------------------------------------------------- Exam
def test_exam_agent_builds_the_right_prompt():
    llm = FakeLLM("exam text")
    agent = ExamAgent(llm)
    assert agent.generate("5-mark questions", "Physics", "Laser", count=3) == "exam text"
    user = llm.calls[0]["user"]
    assert "3 five-mark questions" in user and "Laser" in user
    assert "STUDY MATERIAL MODE" not in user

    agent.generate("MCQs", "Physics", "Laser", count=2, context="[1] laser notes")
    assert "STUDY MATERIAL MODE" in llm.calls[1]["user"]


def test_exam_agent_rejects_bad_input():
    agent = ExamAgent(FakeLLM())
    with pytest.raises(InputValidationError):
        agent.generate("Essay about life", "Physics", "Laser")
    with pytest.raises(InputValidationError):
        agent.generate("MCQs", "Physics", "")
    with pytest.raises(InputValidationError):
        agent.generate("MCQs", "Physics", "Laser", count=100)
    assert agent.needs_count("MCQs") and not agent.needs_count("Revision summary")


# ------------------------------------------------------------------ Tutor
def test_tutor_limits_history_and_uses_mode():
    llm = FakeLLM("explained")
    history = [("user" if i % 2 == 0 else "assistant", f"m{i}") for i in range(30)]
    TutorAgent(llm).respond("Explain loops", mode="Quick revision notes", subject="C", history=history)
    call = llm.calls[0]
    assert len(call["history"]) == MAX_HISTORY_MESSAGES
    assert call["history"][-1] == ("assistant", "m29")
    assert "revision notes" in call["user"].lower() and "Subject: C" in call["user"]


def test_tutor_rejects_empty_question():
    with pytest.raises(InputValidationError):
        TutorAgent(FakeLLM()).respond("   ")
