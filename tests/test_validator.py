import pytest

from cicero.validator import fallback_sanitize_question, validate_coach_question


@pytest.mark.parametrize("question", [
    "What assumption does your claim depend on?",
    "Can you trace one request through the system?",
])
def test_valid_questions(question):
    assert validate_coach_question(question).ok


@pytest.mark.parametrize("question", [
    "", "No question here", "Why? How?", "Why? Actually.", "word " * 25 + "why?",
    "Great point, what follows?", "Interesting. What follows?", "Makes sense — what follows?",
    "That is a claim. What follows?", "Something happened! What follows?",
    "That's a fair point, what follows?",
])
def test_invalid_questions(question):
    assert not validate_coach_question(question).ok


@pytest.mark.parametrize("text", [
    "", "Great point, what is the assumption?", "Interesting. What follows?",
    "Makes sense — how does this work?", "Why? How?", "First sentence. What now?",
    "word " * 50 + "?", "Okay", "!!!", "Good, nice, thanks, how does it work?",
])
def test_fallback_is_always_valid(text):
    result = fallback_sanitize_question(text)
    assert validate_coach_question(result).ok
    assert len(result.split()) <= 25
