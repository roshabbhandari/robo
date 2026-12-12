import base64
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.control_center import (
    ControlCenterStore,
    PersonCreate,
    NotificationSettingsUpdate,
    PersonalitySettingsUpdate,
    build_control_center_router,
)
from fastapi import FastAPI


def _make_client(tmp_path: Path) -> TestClient:
    store = ControlCenterStore(tmp_path)
    app = FastAPI()
    app.include_router(build_control_center_router(store))
    return TestClient(app)



def test_voice_identity_consent_is_opt_in_by_default(tmp_path: Path) -> None:
    store = ControlCenterStore(tmp_path)
    schema = store._connect()
    try:
        consent_column = next(
            column for column in schema.execute("PRAGMA table_info(people)").fetchall()
            if column["name"] == "consent_status"
        )
        assert consent_column["dflt_value"] == "0"
    finally:
        schema.close()

    created = store.create_person(
        __import__("app.control_center", fromlist=["PersonCreate"]).PersonCreate(
            display_name="No consent by default"
        )
    )
    assert created["consent_status"] == 0


def test_people_and_voice_identity(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    # Voice identity is opt-in: profiles without explicit consent cannot enroll.
    no_consent = client.post("/api/cc/people", json={"display_name": "No Consent"})
    assert no_consent.status_code == 200
    no_consent_id = no_consent.json()["person"]["id"]
    pcm = base64.b64encode(bytes([(i * 7) % 256 for i in range(256)])).decode()
    blocked = client.post(
        "/api/cc/voice/enroll",
        json={"person_id": no_consent_id, "source": "robot_inmp441", "pcm_base64": pcm},
    )
    assert blocked.status_code == 403
    assert PersonCreate(display_name="Default Consent").consent_status is False

    res = client.post(
        "/api/cc/people",
        json={"display_name": "Resham", "preferred_language": "Nepali", "consent_status": True},
    )
    assert res.status_code == 200
    pid = res.json()["person"]["id"]

    # Reject non-robot microphone source
    pcm = base64.b64encode(bytes([(i * 7) % 256 for i in range(256)])).decode()
    bad = client.post("/api/cc/voice/enroll", json={"person_id": pid, "source": "browser_mic", "pcm_base64": pcm})
    assert bad.status_code == 400

    # Enroll from robot INMP441
    ok = client.post("/api/cc/voice/enroll", json={"person_id": pid, "source": "robot_inmp441", "pcm_base64": pcm})
    assert ok.status_code == 200
    assert ok.json()["raw_audio_saved"] is False

    # Identify known speaker
    ident = client.post("/api/cc/voice/identify", json={"pcm_base64": pcm})
    assert ident.status_code == 200
    assert ident.json()["identified"] is True
    assert "नमस्ते Resham!" in ident.json()["greeting"]

    # Unknown speaker
    other_pcm = base64.b64encode(bytes([255 if i % 16 == 0 else 128 for i in range(256)])).decode()
    unk = client.post("/api/cc/voice/identify", json={"pcm_base64": other_pcm})
    assert unk.status_code == 200
    assert unk.json()["identified"] is False

    # Delete person
    assert client.delete(f"/api/cc/people/{pid}").status_code == 200


def test_component_pin_validation_and_rollback(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    # Reserved ESP32-S3 N16R8 pin (GPIO 30)
    bad_pin = client.post(
        "/api/cc/components",
        json={"id": "dht11", "name": "DHT11", "category": "Sensor", "controller": "ESP32-S3", "pins": {"data": 30}},
    )
    assert bad_pin.status_code == 400
    nonexistent_pin = client.post(
        "/api/cc/components",
        json={"id": "dht11", "name": "DHT11", "category": "Sensor", "controller": "ESP32-S3", "pins": {"data": 22}},
    )
    assert nonexistent_pin.status_code == 400

    # Duplicate pin with OLED SDA (GPIO 41)
    dup_pin = client.post(
        "/api/cc/components",
        json={"id": "dht11", "name": "DHT11", "category": "Sensor", "controller": "ESP32-S3", "pins": {"data": 41}},
    )
    assert dup_pin.status_code == 400

    # Valid pin (GPIO 5)
    ok = client.post(
        "/api/cc/components",
        json={"id": "dht11", "name": "DHT11", "category": "Sensor", "controller": "ESP32-S3", "pins": {"data": 5}},
    )
    assert ok.status_code == 200

    # Rollback
    rb = client.post("/api/cc/components/rollback")
    assert rb.status_code == 200


def test_only_the_two_i2s_clock_pairs_can_share_gpio(tmp_path: Path) -> None:
    store = ControlCenterStore(tmp_path)
    shared_pair = [
        {"id": "inmp441", "controller": "ESP32-S3", "pins": {"bclk": 1}},
        {"id": "max98357a", "controller": "ESP32-S3", "pins": {"bclk": 1}},
    ]
    shared_triple = shared_pair + [
        {"id": "max98357a", "controller": "ESP32-S3", "pins": {"bclk": 1}},
    ]

    assert store.validate_components(shared_pair) == []
    assert any("Duplicate GPIO 1" in error for error in store.validate_components(shared_triple))


def test_default_registry_uses_firmware_pins_and_existing_registry_is_preserved(tmp_path: Path) -> None:
    store = ControlCenterStore(tmp_path)
    assert store.validate_components(store.get_components()) == []

    existing = {"components": [{"id": "keep-me", "pins": {"custom": 22}}]}
    store.hw_path.write_text(json.dumps(existing), encoding="utf-8")
    ControlCenterStore(tmp_path)
    assert json.loads(store.hw_path.read_text(encoding="utf-8")) == existing


def test_ai_config_masks_secret(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    res = client.post("/api/cc/ai-config", json={"provider": "AgentRouter", "api_key": "sk-secret-1234"})
    assert res.status_code == 200
    data = res.json()
    assert data["api_key_configured"] is True
    assert data["api_key_masked"] == "****1234"
    assert "sk-secret-1234" not in str(data)


def test_ai_config_update_notifies_runtime_without_returning_secret(tmp_path: Path) -> None:
    store = ControlCenterStore(tmp_path)
    runtime_configs = []
    app = FastAPI()
    app.include_router(build_control_center_router(store, runtime_configs.append))
    client = TestClient(app)

    response = client.post(
        "/api/cc/ai-config",
        json={
            "provider": "AgentRouter",
            "api_endpoint": "https://co.agentrouter.org/v1",
            "api_key": "runtime-secret-5678",
            "model_id": "deepseek-v4-flash",
        },
    )

    assert response.status_code == 200
    assert "runtime-secret-5678" not in response.text
    assert runtime_configs[0]["api_key"] == "runtime-secret-5678"
    assert runtime_configs[0]["runtime_configured"] is True


def test_weather_and_speed_settings_survive_backup_restore(tmp_path: Path) -> None:
    store = ControlCenterStore(tmp_path)
    store.set_weather_location("Pokhara")
    store.set_default_speed(42, 70)
    backup = store.create_backup()

    store.set_weather_location("Kathmandu")
    store.set_default_speed(25, 70)
    restored = store.restore_backup(
        backup,
        categories=["weather", "motor_profile"],
        confirm=True,
    )

    assert restored["restored"] == ["weather", "motor_profile"]
    assert store.get_weather_location("Kathmandu") == "Pokhara"
    assert store.get_default_speed(35, 70) == 42


def test_notification_preferences_persist_and_enforce_quiet_hours(tmp_path: Path) -> None:
    store = ControlCenterStore(tmp_path)
    preferences = NotificationSettingsUpdate(
        enabled=True,
        quiet_hours_enabled=True,
        quiet_start="22:00",
        quiet_end="07:00",
        timezone="Asia/Kathmandu",
        topics={"automation": True},
    )
    store.update_notification_settings(preferences)

    before_quiet = datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc)
    in_quiet = datetime(2026, 12, 1, 16, 30, tzinfo=timezone.utc)
    assert store.notification_allowed("automation", before_quiet) is True
    assert store.notification_allowed("automation", in_quiet) is False
    assert store.notification_allowed("weather", before_quiet) is False
    assert ControlCenterStore(tmp_path).get_notification_settings()["timezone"] == "Asia/Kathmandu"


def test_personality_settings_are_persisted_and_roast_is_opt_in(tmp_path: Path) -> None:
    store = ControlCenterStore(tmp_path)
    store.update_personality_settings(
        PersonalitySettingsUpdate(mode="Playful", roast_enabled=False)
    )
    saved = ControlCenterStore(tmp_path).get_personality_settings()
    assert saved == {"mode": "Playful", "roast_enabled": False}


def test_backup_download_and_memory_restore_are_integrity_checked(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    connection = sqlite3.connect(tmp_path / "gorkhe.sqlite3")
    connection.execute("CREATE TABLE memories (id TEXT PRIMARY KEY)")
    connection.close()
    backup_response = client.post("/api/cc/backup")
    assert backup_response.status_code == 200
    backup_name = backup_response.json()["backup_file"]

    download = client.get(f"/api/cc/backups/{backup_name}")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/zip"
    assert backup_name in client.get("/api/cc/backups").json()["backups"]

    restore = client.post(
        f"/api/cc/restore/{backup_name}",
        json={"categories": ["memory"], "confirm": True},
    )
    assert restore.status_code == 200, restore.text
    assert restore.json()["restored"] == ["memory"]

    invalid_category = client.post(
        f"/api/cc/restore/{backup_name}",
        json={"categories": ["secrets"], "confirm": True},
    )
    assert invalid_category.status_code == 400


def test_firmware_validation_and_backup_restore(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    bad_fw = client.post(
        "/api/cc/firmware/validate",
        data={"board": "ESP32-S3-N16R8", "version": "1.1.0-s3"},
        files={"file": ("fw.bin", b"NOT_ESP32_IMAGE_12345", "application/octet-stream")},
    )
    assert bad_fw.status_code == 400

    good_fw = client.post(
        "/api/cc/firmware/validate",
        data={"board": "ESP32-S3-N16R8", "version": "1.1.0-s3"},
        files={"file": ("fw.bin", b"\xE9" + b"\x00" * 31, "application/octet-stream")},
    )
    assert good_fw.status_code == 200
    assert good_fw.json()["valid"] is True

    traversal_fw = client.post(
        "/api/cc/firmware/validate",
        data={"board": "ESP32-S3-N16R8", "version": "..\\outside"},
        files={"file": ("fw.bin", b"\xE9" + b"\x00" * 31, "application/octet-stream")},
    )
    assert traversal_fw.status_code == 400

    bkp = client.post("/api/cc/backup")
    assert bkp.status_code == 200
    bkp_name = bkp.json()["backup_file"]
    traversal_restore = client.post(
        "/api/cc/restore/..%2Foutside.zip",
        json={"categories": ["people"], "confirm": True},
    )
    assert traversal_restore.status_code in {400, 404}

    # Restore requires confirm=True
    no_conf = client.post(f"/api/cc/restore/{bkp_name}", json={"categories": ["people"], "confirm": False})
    assert no_conf.status_code == 400

    conf = client.post(f"/api/cc/restore/{bkp_name}", json={"categories": ["people", "hardware"], "confirm": True})
    assert conf.status_code == 200
