import asyncio
import base64
import re
from datetime import date
from pathlib import Path
from uuid import uuid4

from cicero.config import Settings
from cicero.idea_log import append_idea_log, load_revisit_context, slugify_topic
from cicero.models import LiveTurnOutput, SessionState, StumbleEntry, TurnRecord, TurnResponse
from cicero.probes import PROBES_BY_MODE, advance_probe_pool, coerce_probe
from cicero.prompts import CLOSING_PROMPTS
from cicero.providers.base import LLMProvider, STTProvider, TTSProvider


class InvalidTransition(ValueError):
    pass


class SessionManager:
    def __init__(self, settings: Settings, stt: STTProvider, tts: TTSProvider, llm: LLMProvider):
        self.settings, self.stt, self.tts, self.llm = settings, stt, tts, llm
        self._locks: dict[str, asyncio.Lock] = {}

    def _path(self, session_id: str) -> Path:
        if not re.fullmatch(r"[a-z0-9-]+", session_id):
            raise FileNotFoundError("Session not found.")
        return self.settings.sessions_dir / f"{session_id}.json"

    def _save(self, state: SessionState) -> None:
        path = self._path(state.session_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f".{uuid4().hex}.tmp")
        try:
            temporary.write_text(state.model_dump_json(indent=2), encoding="utf-8")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)

    def get_session(self, session_id: str) -> SessionState:
        return SessionState.model_validate_json(self._path(session_id).read_text(encoding="utf-8"))

    def create_session(self, mode: str, topic: str, max_turns: int) -> SessionState:
        slug = slugify_topic(topic)
        state = SessionState(
            session_id=f"{date.today().isoformat()}-{slug}-{uuid4().hex[:12]}",
            mode=mode, topic=topic, topic_slug=slug, max_turns=max_turns,
            available_probes=list(PROBES_BY_MODE[mode]),
            revisit_context=load_revisit_context(self.settings.idea_log_dir, slug),
        )
        self._save(state)
        return state

    def _response(self, state: SessionState, **kwargs) -> TurnResponse:
        return TurnResponse(
            session_id=state.session_id, stage=state.stage, turn_count=state.turn_count,
            max_turns=state.max_turns, idea_log_markdown=state.idea_log_markdown,
            idea_log_path=state.idea_log_path,
            can_redo_opening=(state.stage == "probing" and state.turn_count == 1 and not state.history[-1].user_answer),
            **kwargs,
        )

    async def _coach_turn(self, state: SessionState) -> tuple[str, bytes, str]:
        result: LiveTurnOutput = await self.llm.next_probe(state)
        probe = coerce_probe(state.available_probes, result.probe_used)
        audio, mime = await self.tts.synthesize(result.question)
        state.turn_count += 1
        state.stage = "probing"
        state.used_probes, state.available_probes = advance_probe_pool(
            state.mode, state.used_probes, state.available_probes, probe,
        )
        state.history.append(TurnRecord(turn=state.turn_count, probe=probe, coach_question=result.question))
        if result.stumble:
            state.stumble_log.append(StumbleEntry(turn=state.turn_count, **result.stumble.model_dump()))
        return result.question, audio, mime

    async def process_audio_turn(self, session_id: str, audio_bytes: bytes, mime_type: str) -> TurnResponse:
        async with self._locks.setdefault(session_id, asyncio.Lock()):
            state = self.get_session(session_id)
            if state.stage == "completed":
                raise InvalidTransition("This session is already completed.")
            if self.settings.save_debug_audio:
                directory = self.settings.debug_audio_dir / state.session_id
                directory.mkdir(parents=True, exist_ok=True)
                ext = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/mpeg": "mp3"}.get(mime_type.split(";")[0].strip(), "bin")
                (directory / f"turn_{state.turn_count}_{state.stage}_{uuid4().hex[:8]}.{ext}").write_bytes(audio_bytes)
            transcript = (await self.stt.transcribe(audio_bytes, mime_type)).strip()
            if not transcript:
                return self._response(state, empty_transcript=True, message="Didn't catch that. Hold spacebar and try again.")
            if state.stage == "opening":
                state.opening_transcript = transcript
                question, audio, audio_mime = await self._coach_turn(state)
            elif state.stage == "probing":
                state.history[-1].user_answer = transcript
                if state.turn_count < state.max_turns:
                    question, audio, audio_mime = await self._coach_turn(state)
                else:
                    question = CLOSING_PROMPTS[state.mode]
                    audio, audio_mime = await self.tts.synthesize(question)
                    state.stage = "closing"
            else:
                state.closing_transcript = transcript
                markdown = await self.llm.generate_idea_log(state)
                path = append_idea_log(
                    self.settings.idea_log_dir, state.topic, state.topic_slug,
                    state.mode, markdown, date.today().isoformat(),
                )
                state.idea_log_markdown = markdown
                state.idea_log_path = str(path)
                state.stage = "completed"
                self._save(state)
                return self._response(state)
            self._save(state)
            return self._response(
                state, coach_question=question,
                audio_b64=base64.b64encode(audio).decode("ascii"), audio_mime=audio_mime,
            )

    async def redo_opening(self, session_id: str) -> SessionState:
        async with self._locks.setdefault(session_id, asyncio.Lock()):
            state = self.get_session(session_id)
            if state.stage != "probing" or state.turn_count != 1 or state.history[-1].user_answer:
                raise InvalidTransition("Opening can only be redone before answering the first question.")
            state.stage = "opening"
            state.turn_count = 0
            state.opening_transcript = ""
            state.used_probes = []
            state.available_probes = list(PROBES_BY_MODE[state.mode])
            state.stumble_log = []
            state.history = []
            self._save(state)
            return state
