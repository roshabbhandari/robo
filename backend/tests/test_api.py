import io
import wave

from fastapi.testclient import TestClient

from app.main import app, automation_store, settings, state
from app.stt import STTProvider, STTResult
from app.tts import TTSProvider, TTSResult
from app.voice_pipeline import VoicePipeline


client = TestClient(app)


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_ai_connection_test_requires_catalog_access_and_makes_bounded_request(monkeypatch):
    async def fake_models(_settings):
        return [{"id": "test-model"}]

    async def fake_chat(_settings, messages, **kwargs):
        assert messages == [{"role": "user", "content": "Reply with the single word OK."}]
        assert kwargs["max_tokens"] == 8
        assert kwargs["timeout"] == 15
        return {"content": "OK"}

    monkeypatch.setattr(settings, "agentrouter_model", "test-model")
    monkeypatch.setattr("app.main.list_models", fake_models)
    monkeypatch.setattr("app.main.chat_completion", fake_chat)

    response = client.post("/api/ai/test")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "model": "test-model", "response": "OK"}


def test_ai_connection_test_does_not_call_unavailable_model(monkeypatch):
    async def fake_models(_settings):
        return [{"id": "another-model"}]

    async def unexpected_chat(*args, **kwargs):
        raise AssertionError("Unavailable model must not be sent a chat request.")

    monkeypatch.setattr(settings, "agentrouter_model", "private-model")
    monkeypatch.setattr("app.main.list_models", fake_models)
    monkeypatch.setattr("app.main.chat_completion", unexpected_chat)

    response = client.post("/api/ai/test")
    assert response.status_code == 409
    assert "private-model" in response.json()["detail"]


def test_ai_automation_draft_is_allowlisted_and_not_saved(monkeypatch):
    async def fake_chat(_settings, _messages, **_kwargs):
        return {
            "content": (
                '{"name":"Water reminder","trigger":{"type":"manual"},'
                '"actions":[{"type":"notify","params":{"message":"Drink some water."}}]}'
            )
        }

    monkeypatch.setattr("app.main.chat_completion", fake_chat)
    before = {item["id"] for item in automation_store.list()}
    response = client.post(
        "/api/automations/draft",
        json={"description": "Remind me to drink water"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["saved"] is False
    assert result["requires_operator_review"] is True
    assert result["draft"]["actions"][0]["type"] == "notify"
    after = {item["id"] for item in automation_store.list()}
    assert after == before


def test_ai_automation_draft_rejects_hardware_actions(monkeypatch):
    async def fake_chat(_settings, _messages, **_kwargs):
        return {
            "content": (
                '{"name":"Move","trigger":{"type":"manual"},'
                '"actions":[{"type":"move","params":{"direction":"forward"}}]}'
            )
        }

    monkeypatch.setattr("app.main.chat_completion", fake_chat)
    response = client.post(
        "/api/automations/draft",
        json={"description": "Move the rover forward"},
    )

    assert response.status_code == 502
    assert "unsupported" in response.json()["detail"]


def test_stop_roasting_disables_saved_opt_in_without_calling_ai(tmp_path, monkeypatch):
    from app.control_center import ControlCenterStore, PersonalitySettingsUpdate

    store = ControlCenterStore(tmp_path)
    store.update_personality_settings(
        PersonalitySettingsUpdate(mode="Funny", roast_enabled=True)
    )
    monkeypatch.setattr("app.main.cc_store", store)
    monkeypatch.setattr(settings, "personality_mode", "Funny")

    async def unexpected_chat(*args, **kwargs):
        raise AssertionError("Disabling roast mode should be handled locally.")

    monkeypatch.setattr("app.main.chat_completion", unexpected_chat)
    response = client.post("/api/ai/chat", json={"message": "Stop roasting"})

    assert response.status_code == 200
    assert response.json()["source"] == "local_personality_setting"
    assert store.get_personality_settings()["roast_enabled"] is False


def test_hardware_status_endpoint_exposes_live_configuration_and_physical_limits():
    response = client.get("/api/hardware/status")
    assert response.status_code == 200
    data = response.json()
    assert data["board"]["platformio_board_id"] == "esp32-s3-devkitc1-n16r8"
    assert data["validation"]["valid"] is True
    assert any(component["id"] == "motor_driver" for component in data["components"])
    assert any(
        item["macro"] == "MOTOR_IN1_PIN" and item["gpio"] is None
        for item in data["gpio_assignments"]
    )


def test_hardware_language_query_uses_live_status_not_pin_presence(tmp_path, monkeypatch):
    from app.memory import MemoryStore

    monkeypatch.setattr(
        "app.main.memory_store",
        MemoryStore(str(tmp_path / "hardware.sqlite3"), str(tmp_path / "chroma")),
    )
    monkeypatch.setattr(state, "controller_connected", False)
    monkeypatch.setattr(state, "telemetry", {})

    response = client.post(
        "/api/assistant/command",
        json={"text": "Gorkhe, check all hardware"},
    )
    assert response.status_code == 200
    answer = response.json()["answer"]
    assert "live telemetry; not a physical self-test" in answer
    assert "INMP441 microphone: Disconnected" in answer


def test_diagnostics_do_not_present_stale_sensor_values_as_live(monkeypatch):
    monkeypatch.setattr(state, "controller_connected", False)
    monkeypatch.setattr(
        state,
        "telemetry",
        {"dht_configured": True, "temperature_c": 24, "humidity_percent": 45},
    )

    response = client.get("/api/status")
    sensor = response.json()["diagnostics"]["sensor_status"]["temperature"]
    assert sensor["reading_available"] is False
    assert sensor["status"] == "controller_disconnected"


def test_automation_receives_backend_generated_hardware_status(monkeypatch):
    captured = {}

    class FakeAutomationStore:
        def execute(self, aid, trigger, context, robot_state, broadcast):
            captured.update(context)
            return {"status": "skipped"}

    monkeypatch.setattr("app.main.automation_store", FakeAutomationStore())
    response = client.post(
        "/api/automations/test/execute",
        json={"context": {"hardware": {"fake": True}}},
    )

    assert response.status_code == 200
    assert captured["hardware"]["validation"]["valid"] is True
    assert captured["hardware"]["components"][0]["id"] == "esp32_s3"


def test_unknown_command(tmp_path, monkeypatch):
    from app.memory import MemoryStore

    monkeypatch.setattr(
        "app.main.memory_store",
        MemoryStore(str(tmp_path / "commands.sqlite3"), str(tmp_path / "chroma")),
    )
    response = client.post("/api/command", json={"action": "ROTATE_FOREVER"})
    assert response.status_code == 422 or response.status_code == 409


def test_vision_endpoint_is_disabled_before_live_verification():
    state.vision_verified_model = None
    response = client.post(
        "/api/ai/vision",
        json={
            "prompt": "Describe this",
            "media_type": "image/png",
            "image_base64": "aGVsbG8=",
        },
    )
    assert response.status_code == 409
    assert "disabled until" in response.json()["detail"]


def test_voice_is_disabled_honestly_without_voice_configuration(monkeypatch):
    monkeypatch.setattr("app.main.settings.voice_enabled", False)
    response = client.get("/api/voice/status")
    assert response.status_code == 200
    assert response.json()["state"] == "disabled"
    assert response.json()["microphone_configured"] is False

    audio = client.post("/api/voice/audio")
    assert audio.status_code == 503


def test_voice_audio_endpoint_returns_transcript_and_transient_speech(monkeypatch):
    captured_messages = []

    class FakeSTT(STTProvider):
        async def transcribe(self, pcm16, sample_rate, language="auto"):
            return STTResult("hello", "en", 0.9)

    class FakeTTS(TTSProvider):
        async def synthesize(self, text, **kwargs):
            output = io.BytesIO()
            with wave.open(output, "wb") as stream:
                stream.setnchannels(1)
                stream.setsampwidth(2)
                stream.setframerate(16000)
                stream.writeframes(b"\x02\x00" * 800)
            return TTSResult(output.getvalue(), "wav", 16000, provider="test")

    async def fake_chat_completion(settings, messages, **kwargs):
        captured_messages.extend(messages)
        return {"content": "Hello there."}

    monkeypatch.setattr("app.main.settings.voice_enabled", True)
    monkeypatch.setattr("app.ai_tools.chat_completion", fake_chat_completion)
    monkeypatch.setattr(
        "app.main.voice_pipeline",
        VoicePipeline(
            settings,
            stt_provider=FakeSTT(),
            tts_provider=FakeTTS(),
        ),
    )
    response = client.post(
        "/api/voice/audio",
        content=b"\x00\x00" * 1600,
        headers={
            "Content-Type": "application/octet-stream",
            "X-Audio-Sample-Rate": "16000",
            "X-Conversation-Id": "route-test",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["transcript"] == "hello"
    assert data["ai_response"] == "Hello there."
    assert data["state"] == "speaking"
    assert any("Current hardware evidence" in message["content"] for message in captured_messages)
    speech = client.get(data["audio_url"])
    assert speech.status_code == 200
    assert speech.content == b"\x02\x00" * 800


def test_natural_language_rotation_is_rejected_without_hardware(tmp_path, monkeypatch):
    from app.memory import MemoryStore

    monkeypatch.setattr(
        "app.main.memory_store",
        MemoryStore(str(tmp_path / "rotation.sqlite3"), str(tmp_path / "chroma")),
    )
    response = client.post(
        "/api/assistant/command",
        json={"text": "spin 360 degrees"},
    )
    assert response.status_code == 200
    assert response.json()["intent"]["supported"] is False
    assert "IMU" in response.json()["message"]


def test_memory_endpoints_use_sqlite_and_redact_secrets(tmp_path, monkeypatch):
    from app.memory import MemoryStore

    replacement = MemoryStore(
        str(tmp_path / "api-memories.sqlite3"),
        str(tmp_path / "chroma"),
    )
    monkeypatch.setattr("app.main.memory_store", replacement)
    assert replacement.memory_enabled() is False
    replacement.set_memory_enabled(True)
    response = client.post(
        "/api/memory",
        json={
            "content": "The password=supersecret must not be remembered",
            "memory_type": "robot",
            "source": "test",
            "consent": True,
        },
    )
    assert response.status_code == 200
    assert response.json()["redactions"] == 1
    assert "supersecret" not in response.json()["memory"]["content"]

    searched = client.get("/api/memory", params={"q": "remembered"})
    assert searched.status_code == 200
    assert searched.json()["memories"]


def test_memory_settings_require_consent_and_control_chat_retention(tmp_path, monkeypatch):
    from app.memory import MemoryStore

    replacement = MemoryStore(
        str(tmp_path / "memory-settings.sqlite3"),
        str(tmp_path / "chroma"),
    )
    monkeypatch.setattr("app.main.memory_store", replacement)
    denied = client.post(
        "/api/memory",
        json={"content": "Remember this preference", "consent": True},
    )
    assert denied.status_code == 409

    enabled = client.put("/api/memory/settings", json={"enabled": True})
    assert enabled.status_code == 200
    saved = client.post(
        "/api/memory",
        json={"content": "Remember this preference", "consent": True},
    )
    assert saved.status_code == 200

    replacement.set_memory_enabled(False)
    assert client.get("/api/memory/settings").json()["enabled"] is False
    assert replacement.memory_enabled() is False


def test_memory_studio_api_edits_exports_imports_and_deletes(tmp_path, monkeypatch):
    from app.memory import MemoryStore

    replacement = MemoryStore(
        str(tmp_path / "memory-studio.sqlite3"),
        str(tmp_path / "chroma"),
    )
    replacement.set_memory_enabled(True)
    monkeypatch.setattr("app.main.memory_store", replacement)
    created = client.post(
        "/api/memory",
        json={
            "content": "Prefers concise English responses",
            "memory_type": "robot",
            "consent": True,
        },
    )
    assert created.status_code == 200
    memory_id = created.json()["memory"]["id"]

    updated = client.put(
        f"/api/memory/{memory_id}",
        json={"content": "Prefers concise Nepali responses", "consent": True},
    )
    assert updated.status_code == 200
    assert updated.json()["memory"]["content"] == "Prefers concise Nepali responses"

    archive = client.get("/api/memory/export")
    assert archive.status_code == 200
    assert archive.json()["memories"][0]["id"] == memory_id
    imported = client.post(
        "/api/memory/import",
        json={
            "consent": True,
            "memories": [
                {
                    "content": "Imported user preference",
                    "memory_type": "robot",
                    "verified": True,
                }
            ],
        },
    )
    assert imported.status_code == 200
    imported_memory = replacement.get_memory(imported.json()["imported"][0]["id"])
    assert imported_memory["verified"] is False

    deleted = client.delete(f"/api/memory/{memory_id}")
    assert deleted.status_code == 200


def test_time_endpoint_reports_timezone_and_host_clock_sync(monkeypatch):
    monkeypatch.setattr(
        "app.time_service.host_time_sync_status",
        lambda: {
            "status": "synchronized",
            "last_successful_sync": "test-sync",
            "source": "test-time-server",
            "checked_at": "test-check",
            "detail": "Host reports synchronized.",
        },
    )
    response = client.get("/api/time")
    assert response.status_code == 200
    data = response.json()
    assert data["timezone"] == "Asia/Kathmandu"
    assert data["synchronization"] == "synchronized"
    assert data["synchronization_note"] == "Host reports synchronized."
    assert data["clock_source"] == "backend system clock"


def test_weather_location_setting_is_persistent_and_validated(tmp_path, monkeypatch):
    from app.control_center import ControlCenterStore

    store = ControlCenterStore(tmp_path)
    monkeypatch.setattr("app.main.cc_store", store)
    assert client.get("/api/weather/settings").json()["location"] == "Kathmandu"
    saved = client.put(
        "/api/weather/settings",
        json={"location": "Pokhara"},
    )
    assert saved.status_code == 200
    assert ControlCenterStore(tmp_path).get_weather_location("Kathmandu") == "Pokhara"
    invalid = client.put("/api/weather/settings", json={"location": "   "})
    assert invalid.status_code == 400


def test_motor_speed_settings_are_bounded_and_do_not_enable_motors(tmp_path, monkeypatch):
    from app.control_center import ControlCenterStore

    original_speed = state.default_speed
    original_connected = state.controller_connected
    original_telemetry = state.telemetry
    store = ControlCenterStore(tmp_path)
    try:
        monkeypatch.setattr("app.main.cc_store", store)
        monkeypatch.setattr(state, "controller_connected", False)
        monkeypatch.setattr(state, "telemetry", {})
        response = client.post(
            "/api/assistant/command",
            json={"text": "Gorkhe, speed 30 percent"},
        )
        assert response.status_code == 200
        assert response.json()["default_speed_percent"] == 30
        assert response.json()["motor_control_available"] is False

        assert client.get("/api/motors/speed").json()["measured_speed_available"] is False
        invalid = client.put("/api/motors/speed", json={"speed": 100})
        assert invalid.status_code == 400
    finally:
        state.default_speed = original_speed
        state.controller_connected = original_connected
        state.telemetry = original_telemetry


def test_ai_weather_question_uses_real_weather_route_without_provider(monkeypatch, tmp_path):
    from app.memory import MemoryStore

    replacement = MemoryStore(
        str(tmp_path / "weather-command.sqlite3"),
        str(tmp_path / "chroma"),
    )
    monkeypatch.setattr("app.main.memory_store", replacement)
    forecast = {
        "location": "Kathmandu",
        "data": {
            "current": {
                "temperature_2m": 22,
                "relative_humidity_2m": 50,
                "wind_speed_10m": 3,
                "weather_code": 2,
            },
            "daily": {
                "time": ["2026-12-01", "2026-12-02"],
                "temperature_2m_max": [24, 23],
                "temperature_2m_min": [12, 11],
                "precipitation_probability_max": [5, 15],
            },
        },
        "fetched_at": "2026-12-01T12:00:00+00:00",
        "stale": False,
    }

    async def fake_fetch_weather(location, configured_settings):
        assert location == configured_settings.weather_location
        return forecast

    monkeypatch.setattr("app.main.fetch_weather", fake_fetch_weather)
    response = client.post("/api/ai/chat", json={"message": "Will it rain tomorrow?"})
    assert response.status_code == 200
    assert response.json()["source"] == "local_validated_capability"
    assert "precipitation probability 15%" in response.json()["answer"]


def test_ai_chat_uses_bounded_safe_tool_registry(monkeypatch):
    captured = {}

    async def fake_completion(configured_settings, messages, **kwargs):
        captured["tools"] = kwargs["tools"]
        captured["messages"] = messages
        return {"content": "I can check the live system status.", "tool_calls": None}

    monkeypatch.setattr("app.ai_tools.chat_completion", fake_completion)
    response = client.post("/api/ai/chat", json={"message": "Can you help me?"})
    assert response.status_code == 200
    names = {tool["function"]["name"] for tool in captured["tools"]}
    assert names == {
        "get_local_time",
        "get_weather",
        "get_hardware_status",
        "get_system_diagnostics",
        "get_music_status",
        "search_web",
        "search_music",
        "play_music_result",
        "queue_music_result",
        "control_music",
        "set_display_expression",
        "set_display_screen",
    }
    assert "Backend clock:" in captured["messages"][0]["content"]


def test_estop_reset_requires_confirmation_and_live_controller():
    response = client.post("/api/emergency-stop/reset", json={"confirm": False})
    assert response.status_code == 400
    disconnected = client.post("/api/emergency-stop/reset", json={"confirm": True})
    assert disconnected.status_code == 409

def test_browser_search_endpoint_uses_configured_region(monkeypatch):
    captured = {}

    async def fake_search(query, *, category, region, limit):
        captured.update(
            query=query,
            category=category,
            region=region,
            limit=limit,
        )
        return [{
            "title": "GORKHE search result",
            "url": "https://example.test/result",
            "snippet": "Test result",
        }]

    monkeypatch.setattr("app.main.search_web", fake_search)
    response = client.get("/api/search/web?q=GORKHE&category=news&limit=3")

    assert response.status_code == 200
    assert captured == {
        "query": "GORKHE",
        "category": "news",
        "region": settings.web_search_region,
        "limit": 3,
    }
    assert response.json()["results"][0]["url"] == "https://example.test/result"


def test_device_display_endpoint_is_online_gated_and_allowlisted(monkeypatch):
    import time
    from collections import deque

    monkeypatch.setattr(state, "controller_connected", True)
    monkeypatch.setattr(state, "last_controller_heartbeat", time.monotonic())
    monkeypatch.setattr(state, "telemetry", {"display_driver_ready": True})
    monkeypatch.setattr(state, "pending_controller_commands", deque(maxlen=50))

    response = client.post(
        "/api/device/display",
        json={"command": "screen", "value": "SENSORS"},
    )

    assert response.status_code == 200
    assert response.json()["queued"] == {
        "action": "DISPLAY_SCREEN",
        "value": "SENSORS",
        "speed": 0,
    }

    invalid = client.post(
        "/api/device/display",
        json={"command": "screen", "value": "FORWARD"},
    )
    assert invalid.status_code == 422

    monkeypatch.setattr(state, "controller_connected", False)
    disconnected = client.post(
        "/api/device/display",
        json={"command": "screen", "value": "STATUS"},
    )
    assert disconnected.status_code == 409

