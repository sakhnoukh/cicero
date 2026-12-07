from pathlib import Path

import anthropic
import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from cicero.config import Settings
from cicero.idea_log import list_existing_topics
from cicero.models import CreateSessionRequest, SessionState, TurnResponse
from cicero.providers.anthropic_llm import AnthropicLLM
from cicero.providers.deepgram import DeepgramSTT, DeepgramTTS
from cicero.session_manager import InvalidTransition, SessionManager


STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
settings = Settings()
app = FastAPI(title="Cicero")
app.state.session_manager = SessionManager(
    settings, DeepgramSTT(settings.deepgram_api_key),
    DeepgramTTS(settings.deepgram_api_key, settings.deepgram_tts_voice),
    AnthropicLLM(settings.anthropic_api_key, settings.live_llm_model, settings.audit_llm_model),
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def manager(request: Request) -> SessionManager:
    return request.app.state.session_manager


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/topics")
def topics(request: Request):
    return list_existing_topics(manager(request).settings.idea_log_dir)


@app.post("/api/sessions", response_model=SessionState)
def create_session(body: CreateSessionRequest, request: Request):
    return manager(request).create_session(body.mode, body.topic, body.max_turns)


@app.get("/api/sessions/{session_id}", response_model=SessionState)
def get_session(session_id: str, request: Request):
    try:
        return manager(request).get_session(session_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found.") from None


@app.post("/api/sessions/{session_id}/turn", response_model=TurnResponse)
async def turn(session_id: str, request: Request, audio: UploadFile = File(...), mime_type: str = Form("")):
    try:
        return await manager(request).process_audio_turn(
            session_id, await audio.read(), mime_type or audio.content_type or "application/octet-stream",
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found.") from None
    except InvalidTransition as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (ValueError, httpx.HTTPError, anthropic.APIError) as error:
        detail = str(error) if isinstance(error, ValueError) else "A speech or language provider request failed."
        raise HTTPException(status_code=502, detail=detail) from error


@app.post("/api/sessions/{session_id}/redo-opening", response_model=SessionState)
async def redo_opening(session_id: str, request: Request):
    try:
        return await manager(request).redo_opening(session_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found.") from None
    except InvalidTransition as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
