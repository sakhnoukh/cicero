from typing import Literal

from pydantic import BaseModel, Field, field_validator

Mode = Literal["argument", "technical"]
Stage = Literal["opening", "probing", "closing", "completed"]


class StumbleEntry(BaseModel):
    turn: int
    issue: str
    excerpt: str


class TurnRecord(BaseModel):
    turn: int
    probe: str
    coach_question: str
    user_answer: str = ""


class SessionState(BaseModel):
    session_id: str
    mode: Mode
    topic: str
    topic_slug: str
    stage: Stage = "opening"
    turn_count: int = 0
    max_turns: int = 7
    opening_transcript: str = ""
    closing_transcript: str = ""
    used_probes: list[str] = Field(default_factory=list)
    available_probes: list[str] = Field(default_factory=list)
    stumble_log: list[StumbleEntry] = Field(default_factory=list)
    history: list[TurnRecord] = Field(default_factory=list)
    revisit_context: str = ""
    idea_log_markdown: str = ""
    idea_log_path: str = ""


class LiveStumble(BaseModel):
    issue: str
    excerpt: str


class LiveTurnOutput(BaseModel):
    probe_used: str
    question: str
    stumble: LiveStumble | None = None


class CreateSessionRequest(BaseModel):
    mode: Mode
    topic: str = Field(min_length=1, max_length=200)
    max_turns: int = Field(default=7, ge=6, le=8)

    @field_validator("topic")
    @classmethod
    def strip_topic(cls, value: str) -> str:
        value = value.strip()
        if not value or "\n" in value or "\r" in value:
            raise ValueError("Topic must be a non-empty single line.")
        return value


class TurnResponse(BaseModel):
    session_id: str
    stage: Stage
    turn_count: int
    max_turns: int
    coach_question: str = ""
    audio_b64: str = ""
    audio_mime: str = ""
    empty_transcript: bool = False
    message: str = ""
    idea_log_markdown: str = ""
    idea_log_path: str = ""
    can_redo_opening: bool = False
