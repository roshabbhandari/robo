import asyncio
import io
import wave
from types import SimpleNamespace

from app import agentrouter
from app.models import VoiceProcessResponse
from app.stt import STTProvider, STTResult
from app.tts import TTSProvider, TTSResult
from app.voice_pipeline import VoicePipeline, _decode_to_pcm16


class FakeSTT(STTProvider):
    def __init__(self, text="hello Gorkhe"):
        self.text = text

    async def transcribe(self, pcm16, sample_rate, language="auto"):
        return STTResult(self.text, "en", 0.99)


class FakeTTS(TTSProvider):
    async def synthesize(self, text, **kwargs):
        output = io.BytesIO()
        with wave.open(output, "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(16000)
            stream.writeframes(b"\x01\x00" * 1600)
        return TTSResult(output.getvalue(), "wav", 16000, provider="test")


def _settings():
    return SimpleNamespace(
        voice_enabled=True,
        stt_provider="test-stt",
        tts_provider="test-tts",
        agentrouter_model="deepseek-v4-flash",
        agentrouter_api_key="configured-for-test",
        assistant_name="Gorkhe",
        assistant_personality="friendly",
        conversation_ttl_seconds=3600,
        tts_voice="test",
        tts_rate="+0%",
        tts_volume=1.0,
    )


def test_pipeline_sends_transcript_and_recent_turns_to_agentrouter(monkeypatch):
    calls = []

    async def fake_chat_completion(settings, messages, **kwargs):
        calls.append(messages)
        return {"content": "Hello! Nice to hear from you."}

    monkeypatch.setattr("app.voice_pipeline.chat_completion", fake_chat_completion)
    pipeline = VoicePipeline(
        _settings(), stt_provider=FakeSTT(), tts_provider=FakeTTS()
    )

    async def run():
        first = await pipeline.process_audio(
            b"\x00\x00" * 1600, conversation_id="test-session"
        )
        second = await pipeline.process_audio(
            b"\x00\x00" * 1600, conversation_id="test-session"
        )
        speech_id = first.audio_url.rsplit("/", 1)[-1].removesuffix(".pcm")
        return first, second, await pipeline.get_speech_audio(speech_id)

    first, second, audio = asyncio.run(run())
    assert first.state == "speaking"
    assert second.conversation_id == first.conversation_id
    assert calls[1][1]["role"] == "user"
    assert calls[1][2]["role"] == "assistant"
    assert audio == b"\x01\x00" * 1600
    assert isinstance(first, VoiceProcessResponse)


def test_audio_decode_returns_mono_16khz_pcm():
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(8000)
        stream.writeframes(b"\x01\x00" * 800)

    pcm16 = _decode_to_pcm16(output.getvalue())
    assert len(pcm16) == 1600 * 2


def test_chat_does_not_invent_response_when_agentrouter_fails(monkeypatch):
    async def unavailable(*args, **kwargs):
        raise agentrouter.AIAuthenticationError("invalid test credentials")

    monkeypatch.setattr(agentrouter, "_completion", unavailable)
    try:
        asyncio.run(agentrouter.chat(_settings(), "hello"))
    except agentrouter.AIAuthenticationError as exc:
        assert "invalid test credentials" in str(exc)
    else:
        raise AssertionError("Provider errors must be returned to the caller.")


def test_recognized_voice_command_uses_validated_executor_without_ai(monkeypatch):
    async def unexpected_ai(*args, **kwargs):
        raise AssertionError("A recognized local command must not require cloud AI.")

    calls = []
    states = []

    async def execute(text):
        calls.append(text)
        return {"message": "Distance reading unavailable: controller disconnected"}

    async def record_state(state, message, duration):
        states.append(state)

    monkeypatch.setattr("app.voice_pipeline.chat_completion", unexpected_ai)
    pipeline = VoicePipeline(
        _settings(),
        stt_provider=FakeSTT("Hey Gorkhe, what is the distance?"),
        tts_provider=FakeTTS(),
    )
    response = asyncio.run(
        pipeline.process_audio(
            b"\x00\x00" * 1600,
            command_executor=execute,
            state_handler=record_state,
        )
    )

    assert calls == ["Hey Gorkhe, what is the distance?"]
    assert response.ai_response.startswith("Distance reading unavailable")
    assert response.tool_calls[0]["name"] == "execute_supported_local_intent"
    assert response.state == "speaking"
    assert states == [
        "TRANSCRIBING",
        "SPEECH_DETECTED",
        "THINKING",
        "AI_RESPONDING",
    ]


def test_voice_provider_failure_publishes_error_state(monkeypatch):
    states = []

    async def unavailable(*args, **kwargs):
        raise agentrouter.AIAuthenticationError("invalid test credentials")

    async def record_state(state, message, duration):
        states.append(state)

    monkeypatch.setattr("app.voice_pipeline.chat_completion", unavailable)
    pipeline = VoicePipeline(
        _settings(),
        stt_provider=FakeSTT("Tell me something"),
        tts_provider=FakeTTS(),
    )
    try:
        asyncio.run(
            pipeline.process_audio(
                b"\x00\x00" * 1600,
                state_handler=record_state,
            )
        )
    except agentrouter.AIAuthenticationError:
        pass
    else:
        raise AssertionError("Provider errors must be returned to the caller.")

    assert states == ["TRANSCRIBING", "SPEECH_DETECTED", "THINKING", "ERROR"]


def test_unavailable_line_following_is_not_sent_to_ai_or_executor(monkeypatch):
    async def unexpected(*args, **kwargs):
        raise AssertionError("Known unavailable hardware commands must not be guessed.")

    monkeypatch.setattr("app.voice_pipeline.chat_completion", unexpected)
    pipeline = VoicePipeline(
        _settings(),
        stt_provider=FakeSTT("Gorkhe, follow the line"),
        tts_provider=FakeTTS(),
    )
    response = asyncio.run(
        pipeline.process_audio(
            b"\x00\x00" * 1600,
            command_executor=unexpected,
        )
    )

    assert "Line following is disabled" in response.ai_response
    assert response.tool_calls == []
