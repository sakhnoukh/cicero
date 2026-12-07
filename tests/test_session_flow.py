import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from cicero.config import Settings
from cicero.main import app
from cicero.models import LiveStumble, LiveTurnOutput
from cicero.prompts import CLOSING_PROMPTS
from cicero.providers.anthropic_llm import AnthropicLLM
from cicero.providers.base import LLMProvider, STTProvider, TTSProvider
from cicero.session_manager import SessionManager


AUDIT = """### Core thesis
The final position.

### Opening versus closing delta
More specific.

### Strongest lines
> A spoken line.

### Hesitation and gap log
Circular explanation of partitions.

### Next session prompts
- Test a network split.
- Explain a simpler alternative.
"""


class FakeSTT(STTProvider):
    async def transcribe(self, audio_bytes, mime_type):
        return audio_bytes.decode()


class FakeTTS(TTSProvider):
    async def synthesize(self, text):
        return text.encode(), "audio/mpeg"


class FakeLLM(LLMProvider):
    def __init__(self):
        self.contexts = []

    async def next_probe(self, state):
        self.contexts.append(state.revisit_context)
        return LiveTurnOutput(
            probe_used=state.available_probes[0], question="What does that depend on?",
            stumble=LiveStumble(issue="vagueness", excerpt="unclear") if not state.history else None,
        )

    async def generate_idea_log(self, state):
        assert state.closing_transcript
        assert all(turn.user_answer for turn in state.history)
        return AUDIT


@pytest.fixture
def client_and_manager(tmp_path):
    settings = Settings(_env_file=None, idea_log_dir=tmp_path / "logs", data_dir=tmp_path / "data")
    manager = SessionManager(settings, FakeSTT(), FakeTTS(), FakeLLM())
    previous = app.state.session_manager
    app.state.session_manager = manager
    with TestClient(app) as client:
        yield client, manager
    app.state.session_manager = previous


def send(client, session_id, text):
    return client.post(
        f"/api/sessions/{session_id}/turn",
        files={"audio": ("take.webm", text.encode(), "audio/webm")},
        data={"mime_type": "audio/webm;codecs=opus"},
    )


def test_full_flow_and_revisit(client_and_manager):
    client, manager = client_and_manager
    assert client.get("/").status_code == 200
    assert client.get("/api/topics").json() == []
    created = client.post("/api/sessions", json={"mode": "technical", "topic": "CAP theorem", "max_turns": 6})
    assert created.status_code == 200
    session = created.json()
    session_id = session["session_id"]
    assert session["stage"] == "opening"
    assert send(client, session_id, "  ").json()["empty_transcript"] is True
    assert client.get(f"/api/sessions/{session_id}").json() == session
    result = send(client, session_id, "First opening").json()
    assert result["stage"] == "probing" and result["turn_count"] == 1
    assert result["can_redo_opening"] and result["audio_mime"] == "audio/mpeg"
    reset = client.post(f"/api/sessions/{session_id}/redo-opening").json()
    assert reset["stage"] == "opening" and reset["history"] == [] and reset["stumble_log"] == []
    result = send(client, session_id, "Second opening").json()
    for turn in range(2, 7):
        result = send(client, session_id, f"Answer {turn - 1}").json()
        assert result["turn_count"] == turn and result["stage"] == "probing"
    assert client.post(f"/api/sessions/{session_id}/redo-opening").status_code == 400
    closing = send(client, session_id, "Answer 6").json()
    assert closing["stage"] == "closing"
    assert closing["coach_question"] == CLOSING_PROMPTS["technical"]
    assert closing["audio_b64"]
    completed = send(client, session_id, "Final synthesis").json()
    assert completed["stage"] == "completed" and completed["idea_log_markdown"] == AUDIT
    assert manager.settings.idea_log_dir.joinpath("cap-theorem.md").read_text().endswith(AUDIT)
    saved = json.loads(manager.settings.sessions_dir.joinpath(f"{session_id}.json").read_text())
    assert saved["stage"] == "completed" and len(saved["history"]) == 6
    assert saved["opening_transcript"] == "Second opening"
    assert not manager.settings.debug_audio_dir.exists()
    assert send(client, session_id, "Again").status_code == 400
    assert client.get("/api/topics").json()[0]["title"] == "CAP theorem"
    revisit = client.post("/api/sessions", json={"mode": "technical", "topic": "CAP theorem", "max_turns": 6}).json()
    assert revisit["session_id"] != session_id
    assert "Circular explanation of partitions." in revisit["revisit_context"]
    send(client, revisit["session_id"], "New opening")
    assert "Test a network split." in manager.llm.contexts[-1]
    assert client.get("/api/sessions/missing").status_code == 404
    assert client.post("/api/sessions", json={"mode": "argument", "topic": " ", "max_turns": 7}).status_code == 422


def test_debug_audio_is_opt_in(client_and_manager):
    client, manager = client_and_manager
    manager.settings.save_debug_audio = True
    state = client.post("/api/sessions", json={"mode": "argument", "topic": "A", "max_turns": 6}).json()
    send(client, state["session_id"], "Opening")
    paths = list((manager.settings.debug_audio_dir / state["session_id"]).glob("*.webm"))
    assert len(paths) == 1 and paths[0].read_bytes() == b"Opening"


def test_provider_failure_does_not_advance_state(client_and_manager):
    client, manager = client_and_manager
    state = client.post("/api/sessions", json={"mode": "argument", "topic": "A", "max_turns": 6}).json()

    async def fail(text):
        raise ValueError("TTS unavailable")

    manager.tts.synthesize = fail
    response = send(client, state["session_id"], "Opening")
    assert response.status_code == 502 and response.json()["detail"] == "TTS unavailable"
    assert client.get(f"/api/sessions/{state['session_id']}").json() == state


def test_missing_provider_key_is_reported(client_and_manager):
    from cicero.providers.deepgram import DeepgramSTT

    client, manager = client_and_manager
    manager.stt = DeepgramSTT("")
    state = client.post("/api/sessions", json={"mode": "argument", "topic": "A", "max_turns": 6}).json()
    response = send(client, state["session_id"], "Opening")
    assert response.status_code == 502 and "DEEPGRAM_API_KEY" in response.json()["detail"]


@pytest.mark.asyncio
async def test_anthropic_retry_and_fallback():
    class Block:
        type = "tool_use"
        name = "submit_coach_turn"
        id = "tool-1"

        def __init__(self, question):
            self.input = {"probe_used": "invalid", "question": question, "stumble": None}

        def model_dump(self, **kwargs):
            return {"type": self.type, "name": self.name, "id": self.id, "input": self.input}

    class Messages:
        def __init__(self):
            self.calls = []

        async def create(self, **kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(content=[Block("Great. Why? How?")])

    from cicero.models import SessionState

    messages = Messages()
    llm = AnthropicLLM("test", "live", "audit")
    llm._client = lambda: SimpleNamespace(messages=messages)
    state = SessionState(session_id="test", mode="argument", topic="Topic", topic_slug="topic", opening_transcript="Opening", available_probes=["hidden_premise"])
    result = await llm.next_probe(state)
    assert len(messages.calls) == 2
    assert result.question == "Why?" and result.probe_used == "hidden_premise"
    assert messages.calls[1]["messages"][-1]["content"][0]["type"] == "tool_result"
