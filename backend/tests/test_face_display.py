from app.intents import parse_intent
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_face_and_display_intents():
    # Show face (Nepali)
    r_nep = parse_intent("गोर्खे, आफ्नो अनुहार देखाऊ")
    assert r_nep["intent"] == "display"
    assert r_nep["action"] == "switch_screen"
    assert r_nep["screen"] == "face"

    # Music player screen (Nepali)
    r_mus = parse_intent("Music player खोल")
    assert r_mus["intent"] == "display"
    assert r_mus["action"] == "switch_screen"
    assert r_mus["screen"] == "music_player"

    # Main screen / Home
    r_home = parse_intent("मुख्य स्क्रीनमा फर्क")
    assert r_home["intent"] == "display"
    assert r_home["action"] == "switch_screen"
    assert r_home["screen"] == "face"

    # Expression intent
    r_expr = parse_intent("खुसी होऊ")
    assert r_expr["intent"] == "display"
    assert r_expr["action"] == "set_expression"
    assert r_expr["expression"] == "happy"


def test_face_api_endpoints():
    # Get config
    r = client.get("/api/face/config")
    assert r.status_code == 200
    assert "display_type" in r.json()

    # Update config
    r_up = client.post(
        "/api/face/config",
        json={"display_type": "TFT", "eye_shape": "CyberHex", "eye_color": "Cyan", "animation_speed_ms": 35},
    )
    assert r_up.status_code == 200
    assert r_up.json()["eye_shape"] == "CyberHex"

    # Set expression
    r_ex = client.post("/api/face/expression/THINKING")
    assert r_ex.status_code == 200
    assert r_ex.json()["expression"] == "THINKING"

    # Assistant command route
    r_ast = client.post("/api/assistant/command", json={"text": "गोर्खे, आफ्नो अनुहार देखाऊ"})
    assert r_ast.status_code == 200
    assert r_ast.json()["intent"]["intent"] == "display"


def test_animation_priority_and_idle_fallback():
    from app.animation import AnimationStateManager

    manager = AnimationStateManager()
    assert manager.derive(emergency=False, movement="FORWARD", telemetry={}, camera_status="disabled")["state"] == "MOVING_FORWARD"
    assert manager.derive(emergency=True, movement="FORWARD", telemetry={}, camera_status="disabled")["state"] == "EMERGENCY_STOP"
    assert manager.derive(emergency=False, movement=None, telemetry={}, camera_status="disabled")["state"] == "IDLE"


def test_transient_animation_events_yield_to_motion_and_emergency_stop(monkeypatch):
    import app.animation as animation

    now = [100.0]
    monkeypatch.setattr(animation.time, "monotonic", lambda: now[0])
    manager = animation.AnimationStateManager()
    manager.set("THINKING", "voice", "Preparing a response", duration_seconds=10)

    assert manager.derive(
        emergency=False,
        movement=None,
        telemetry={},
        camera_status="disabled",
    )["state"] == "THINKING"
    assert manager.derive(
        emergency=False,
        movement="FORWARD",
        telemetry={},
        camera_status="disabled",
    )["state"] == "MOVING_FORWARD"
    assert manager.derive(
        emergency=True,
        movement="FORWARD",
        telemetry={},
        camera_status="disabled",
    )["state"] == "EMERGENCY_STOP"

    now[0] = 111.0
    assert manager.derive(
        emergency=False,
        movement=None,
        telemetry={},
        camera_status="disabled",
    )["state"] == "IDLE"
