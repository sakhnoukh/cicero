from abc import ABC, abstractmethod

from cicero.models import LiveTurnOutput, SessionState


class STTProvider(ABC):
    @abstractmethod
    async def transcribe(self, audio_bytes: bytes, mime_type: str) -> str: ...


class TTSProvider(ABC):
    @abstractmethod
    async def synthesize(self, text: str) -> tuple[bytes, str]: ...


class LLMProvider(ABC):
    @abstractmethod
    async def next_probe(self, state: SessionState) -> LiveTurnOutput: ...

    @abstractmethod
    async def generate_idea_log(self, state: SessionState) -> str: ...
