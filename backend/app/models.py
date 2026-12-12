from pydantic import BaseModel, Field
from typing import Any, Literal


ALLOWED_ACTIONS = {
    "FORWARD",
    "BACKWARD",
    "LEFT",
    "RIGHT",
    "STOP",
    "EMERGENCY_STOP",
    "SERVO_LEFT",
    "SERVO_CENTER",
    "SERVO_RIGHT",
}


class RobotCommand(BaseModel):
    action: str = Field(min_length=1, max_length=32)
    speed: int | None = Field(default=None, ge=0, le=100)

    def validate_action(self) -> "RobotCommand":
        action = self.action.upper().strip()
        if action not in ALLOWED_ACTIONS:
            raise ValueError(f"Unsupported action: {action}")
        self.action = action
        if action == "EMERGENCY_STOP":
            self.speed = 0
        return self


class VisionRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=1000)
    media_type: Literal["image/jpeg", "image/png", "image/webp"]
    image_base64: str = Field(min_length=1, max_length=8_000_000)


class DeviceDisplayCommand(BaseModel):
    command: Literal["expression", "screen"]
    value: Literal[
        "IDLE", "LISTENING", "THINKING", "SPEAKING", "HAPPY",
        "CONFUSED", "SURPRISED", "SLEEPING", "ERROR", "MUSIC",
        "SEARCHING", "SUCCESS", "ESTOP", "FACE", "MUSIC_PLAYER",
        "STATUS", "SENSORS", "WEATHER", "TIME", "AI_ASSISTANT",
        "WIFI_STATUS", "NOTIFICATIONS"
    ]


class MemoryCreate(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    memory_type: str = Field(default="conversation", max_length=32)
    source: str = Field(default="dashboard", max_length=64)
    verified: bool = False
    related_id: str | None = Field(default=None, max_length=64)
    consent: bool = False


class MemoryUpdate(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    consent: bool = False


class MemorySettingsUpdate(BaseModel):
    enabled: bool


class MemoryImportItem(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    memory_type: str = Field(default="robot", max_length=32)
    source: str = Field(default="memory_import", max_length=64)


class MemoryImportRequest(BaseModel):
    consent: bool = False
    memories: list[MemoryImportItem] = Field(min_length=1, max_length=500)


class FeedbackCreate(BaseModel):
    command_id: str = Field(min_length=1, max_length=64)
    outcome: str = Field(pattern="^(correct|incorrect|failed|correction|helpful|unhelpful)$")
    correction: str | None = Field(default=None, max_length=4000)
    verified: bool = False


class NaturalCommand(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    speed: int | None = Field(default=None, ge=0, le=100)


class MotorSpeedUpdate(BaseModel):
    speed: int = Field(ge=1, le=100)


class WeatherSettingsUpdate(BaseModel):
    location: str = Field(min_length=1, max_length=120)


class AutomationDraftRequest(BaseModel):
    description: str = Field(min_length=5, max_length=500)


# --- Voice system models ---

class VoiceProcessRequest(BaseModel):
    audio_base64: str = Field(min_length=1, max_length=8_000_000)
    sample_rate: int = Field(default=16000, ge=8000, le=48000)
    language: str = Field(default="auto", max_length=16)  # auto, en, ne, hi
    mode: str = Field(default="push_to_talk", max_length=32)  # push_to_talk, wake_word, continuous
    conversation_id: str | None = Field(default=None, max_length=64)
    interrupt: bool = Field(default=False)


class VoiceProcessResponse(BaseModel):
    conversation_id: str
    transcript: str
    language: str
    confidence: float | None = None
    ai_response: str
    tool_calls: list[dict] = Field(default_factory=list)
    audio_url: str | None = None
    audio_format: str | None = None
    audio_error: str | None = None
    state: str = "idle"  # listening, thinking, speaking, idle, error
    latency_ms: int = 0


class VoiceStatus(BaseModel):
    enabled: bool
    microphone_available: bool
    microphone_status: str
    stt_provider: str
    stt_configured: bool
    tts_provider: str
    tts_configured: bool
    ai_provider: str
    ai_model: str
    wake_phrase: str
    wake_word_enabled: bool
    listening: bool
    speaking: bool
    interrupted: bool
    conversation_id: str | None = None
    audio_level: float = 0.0
    error: str | None = None


class VoiceSettings(BaseModel):
    stt_provider: str = ""
    stt_model: str = "tiny"
    stt_language: str = "auto"
    stt_vad_filter: bool = True
    stt_confidence_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    tts_provider: str = ""
    tts_voice: str = "en-US-AriaNeural"
    tts_rate: str = "+0%"
    tts_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    tts_language: str = "en"
    wake_phrase: str = "Hey Gorkhe"
    wake_word_enabled: bool = False
    voice_enabled: bool = False
    interruption_enabled: bool = True
    audio_retention_days: int = Field(default=7, ge=0, le=365)


class ToolCallRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    arguments: dict = Field(default_factory=dict)
    call_id: str | None = None


class ToolCallResponse(BaseModel):
    call_id: str
    name: str
    ok: bool
    result: Any = None
    error: str | None = None


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant", "tool"]
    content: str
    tool_call_id: str | None = None
    timestamp: float


