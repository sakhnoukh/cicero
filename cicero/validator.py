import re
from dataclasses import dataclass


_OPENERS = (
    "great point", "good point", "fair point", "that makes sense", "makes sense",
    "i understand", "i see", "got it", "thank you", "thanks", "so basically",
    "to summarize", "in summary", "you mentioned", "you said", "great", "good",
    "nice", "interesting", "excellent", "awesome", "fascinating", "exactly",
    "totally", "definitely", "absolutely", "right", "sure", "okay", "ok", "well",
    "that's a fair point",
)
_OPENER = re.compile(
    r"^(?:" + "|".join(re.escape(phrase) for phrase in _OPENERS) + r")\b",
    re.IGNORECASE,
)
_FALLBACK = "What is the core assumption your claim depends on?"


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    violations: list[str]


def validate_coach_question(text: str, max_words: int = 25) -> ValidationResult:
    text = text.strip()
    violations = []
    if not text:
        violations.append("Question is empty.")
    if len(text.split()) > max_words:
        violations.append(f"Question exceeds {max_words} words.")
    if text.count("?") != 1 or not text.endswith("?"):
        violations.append("Use exactly one question mark at the end.")
    if _OPENER.match(text):
        violations.append("Remove the banned opener.")
    if re.search(r"[.!]\s+", text):
        violations.append("Remove the sentence before the question.")
    return ValidationResult(not violations, violations)


def fallback_sanitize_question(text: str, max_words: int = 25) -> str:
    if max_words < 1:
        raise ValueError("max_words must be positive")
    text = text.strip()
    if "?" in text:
        text = text[:text.index("?") + 1]
    sentences = re.split(r"(?<=[.!])\s+", text)
    text = sentences[-1].strip()
    while match := _OPENER.match(text):
        remainder = text[match.end():].lstrip(" \t,.:;!—–-")
        if remainder == text:
            break
        text = remainder
    text = text.strip(" \t\r\n.,!?:;—–-")
    if not text:
        text = _FALLBACK.rstrip("?")
    words = text.split()[:max_words]
    result = " ".join(words).rstrip(".,!?:;—–-") + "?"
    if not validate_coach_question(result, max_words).ok:
        result = " ".join(_FALLBACK.rstrip("?").split()[:max_words]) + "?"
    return result
