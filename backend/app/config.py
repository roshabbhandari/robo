import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE) if _ENV_FILE.exists() else ".env",
        extra="ignore"
    )

    agentrouter_api_key: str = ""
    agentrouter_base_url: str = "https://co.agentrouter.org/v1"
    agentrouter_model: str = "deepseek-v4-flash"
    agentrouter_vision_model: str = "gpt-5.6-sol"
    memory_db_path: str = "data/gorkhe.sqlite3"
    memory_chroma_path: str = "data/chroma"
    memory_embedding_model: str = ""
    assistant_name: str = "Gorkhe"
    assistant_personality: str = "helpful, concise, safety-conscious"
    personality_mode: str = "Friendly"
    roast_mode_enabled: bool = False
    timezone_name: str = "Asia/Kathmandu"
    weather_location: str = "Kathmandu"
    web_search_region: str = "wt-wt"
    weather_cache_ttl_seconds: int = Field(default=900, ge=60, le=86400)
    weather_forecast_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_geocoding_url: str = "https://geocoding-api.open-meteo.com/v1/search"
    wake_phrase: str = "Hey Gorkhe"
    wake_listening_timeout_seconds: int = Field(default=8, ge=1, le=60)
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_origins: list[str] = Field(default_factory=list)
    admin_api_token: str = ""
    robot_id: str = "gorkhe-rover"
    robot_max_speed: int = Field(default=70, ge=0, le=100)
    robot_default_speed: int = Field(default=35, ge=0, le=100)
    command_timeout_ms: int = Field(default=2000, ge=500, le=30000)
    camera_enabled: bool = False
    camera_stream_url: str = ""
    voice_enabled: bool = False
    stt_provider: str = ""
    wake_word_engine: str = ""
    soundcloud_client_id: str = ""
    jamendo_client_id: str = ""

    # --- Voice / STT / TTS configuration ---
    stt_model: str = "tiny"  # tiny, base, small, medium, large-v3 (faster-whisper)
    stt_language: str = "auto"  # auto, en, ne, hi
    stt_vad_filter: bool = True
    stt_timeout_seconds: int = Field(default=60, ge=10, le=300)
    stt_confidence_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    tts_provider: str = ""
    tts_voice: str = "en-US-AriaNeural"
    tts_rate: str = "+0%"
    tts_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    tts_language: str = "en"  # en, ne, hi, auto
    tts_streaming: bool = True
    audio_retention_days: int = Field(default=7, ge=0, le=365)
    conversation_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    interruption_enabled: bool = True

    @model_validator(mode="after")
    def require_token_for_network_bind(self):
        if self.admin_api_token and len(self.admin_api_token) < 32:
            raise ValueError("ADMIN_API_TOKEN must contain at least 32 characters")
        loopback_hosts = {"127.0.0.1", "localhost", "::1"}
        if self.backend_host.lower() not in loopback_hosts and not self.admin_api_token:
            raise ValueError("ADMIN_API_TOKEN is required when BACKEND_HOST is not loopback")
        return self



    def missing_configuration(self) -> list[str]:
        missing = []
        if not self.agentrouter_api_key:
            missing.append("AGENTROUTER_API_KEY")
        if not self.memory_embedding_model:
            missing.append("MEMORY_EMBEDDING_MODEL")
        if not self.camera_enabled or not self.camera_stream_url:
            missing.append("CAMERA_STREAM_URL (camera disabled)")
        if not self.voice_enabled or not self.stt_provider:
            missing.append("STT_PROVIDER (voice disabled)")
        if not self.wake_word_engine:
            missing.append("WAKE_WORD_ENGINE")
        if not self.soundcloud_client_id:
            missing.append("SOUNDCLOUD_CLIENT_ID (optional)")
        if not self.jamendo_client_id:
            missing.append("JAMENDO_CLIENT_ID (optional)")
        return missing

@lru_cache
def get_settings() -> Settings:
    return Settings()
