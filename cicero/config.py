from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    deepgram_api_key: str = ""
    anthropic_api_key: str = ""
    live_llm_model: str = "claude-haiku-4-5"
    audit_llm_model: str = "claude-sonnet-4-6"
    deepgram_tts_voice: str = "aura-2-orion-en"
    idea_log_dir: Path = Path("./idea_logs")
    data_dir: Path = Path("./data")
    save_debug_audio: bool = False

    @property
    def idea_log_path(self) -> Path:
        return self.idea_log_dir

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"

    @property
    def debug_audio_dir(self) -> Path:
        return self.data_dir / "debug_audio"
