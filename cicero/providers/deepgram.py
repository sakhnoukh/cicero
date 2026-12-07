import httpx

from cicero.providers.base import STTProvider, TTSProvider


class DeepgramSTT(STTProvider):
    def __init__(self, api_key: str):
        self.api_key = api_key

    async def transcribe(self, audio_bytes: bytes, mime_type: str) -> str:
        if not self.api_key:
            raise ValueError("DEEPGRAM_API_KEY is not configured.")
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.deepgram.com/v1/listen",
                params={"model": "nova-3", "smart_format": "true", "language": "en"},
                headers={"Authorization": f"Token {self.api_key}", "Content-Type": mime_type.split(";")[0].strip()},
                content=audio_bytes,
            )
            response.raise_for_status()
            return response.json()["results"]["channels"][0]["alternatives"][0]["transcript"]


class DeepgramTTS(TTSProvider):
    def __init__(self, api_key: str, voice: str):
        self.api_key = api_key
        self.voice = voice

    async def synthesize(self, text: str) -> tuple[bytes, str]:
        if not self.api_key:
            raise ValueError("DEEPGRAM_API_KEY is not configured.")
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.deepgram.com/v1/speak",
                params={"model": self.voice, "encoding": "mp3"},
                headers={"Authorization": f"Token {self.api_key}"},
                json={"text": text},
            )
            response.raise_for_status()
            return response.content, "audio/mpeg"
