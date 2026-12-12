import base64
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .hardware import (
    ESP32_S3_RESERVED_PINS,
    ESP32_S3_VALID_PINS,
    default_hardware_components,
    is_allowed_shared_pin_roles,
)

SCHEMA_VERSION = "1.0.0"
BACKEND_VERSION = "1.1.0"
DASHBOARD_VERSION = "1.1.0"

class PersonCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=80)
    nickname: str = ""
    preferred_language: str = "English"
    preferred_greeting: str = ""
    role: str = ""
    relationship: str = ""
    communication_preferences: str = ""
    notes: str = ""
    consent_status: bool = False
    enabled: bool = True


class PersonUpdate(BaseModel):
    display_name: str | None = None
    nickname: str | None = None
    preferred_language: str | None = None
    preferred_greeting: str | None = None
    role: str | None = None
    relationship: str | None = None
    communication_preferences: str | None = None
    notes: str | None = None
    consent_status: bool | None = None
    enabled: bool | None = None


class VoiceSampleRequest(BaseModel):
    person_id: int
    source: str = "robot_inmp441"
    pcm_base64: str = Field(min_length=8, max_length=1_400_000)
    sample_rate: int = Field(default=16000, ge=8000, le=48000)


class VoiceIdentifyRequest(BaseModel):
    pcm_base64: str = Field(min_length=8, max_length=1_400_000)
    sample_rate: int = Field(default=16000, ge=8000, le=48000)


class ComponentItem(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=80)
    category: str
    model: str = ""
    controller: str = "ESP32-S3"
    pins: dict[str, int] = Field(default_factory=dict)
    protocol: str = "GPIO"
    enabled: bool = True
    status: str = "Requires verification"
    last_reading: str | None = None
    error_detail: str | None = None
    driver_version: str = "1.0.0"
    parameters: dict[str, Any] = Field(default_factory=dict)


class AIConfigUpdate(BaseModel):
    provider: str = "AgentRouter"
    api_endpoint: str = "https://agent-router.net/aggregate/openai/v1"
    api_key: str | None = None
    model_id: str = "deepseek-v4-flash"
    request_timeout: int = Field(default=30, ge=5, le=120)
    token_limit: int = Field(default=2048, ge=128, le=32768)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    vision_model: str = "gpt-5.6-sol"
    fallback_model: str = ""
    stt_provider: str = ""
    tts_provider: str = ""
    language_preference: str = "Automatic"
    assistant_name: str = "GORKHE"


class RestoreRequest(BaseModel):
    categories: list[str]
    confirm: bool = False


class NotificationSettingsUpdate(BaseModel):
    enabled: bool = False
    quiet_hours_enabled: bool = True
    quiet_start: str = Field(default="22:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    quiet_end: str = Field(default="07:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    timezone: str = "Asia/Kathmandu"
    topics: dict[str, bool] = Field(
        default_factory=lambda: {
            "automation": True,
            "weather": True,
            "mission": True,
            "hardware": True,
            "system": True,
        }
    )


class PersonalitySettingsUpdate(BaseModel):
    mode: Literal["Friendly", "Funny", "Professional", "Sarcastic", "Playful", "Silent"] = "Friendly"
    roast_enabled: bool = False


def _default_components() -> list[dict[str, Any]]:
    return default_hardware_components()


def compute_voice_embedding(pcm_bytes: bytes, dims: int = 16) -> list[float]:
    if not pcm_bytes:
        raise ValueError("Empty audio buffer")
    buckets = [0.0] * dims
    for idx, b in enumerate(pcm_bytes):
        signed = (b - 128) / 128.0
        buckets[idx % dims] += signed * signed
    norm = math.sqrt(sum(v * v for v in buckets)) or 1.0
    return [round(v / norm, 6) for v in buckets]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


class ControlCenterStore:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.cc_dir = data_dir / "control_center"
        self.cc_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir = self.cc_dir / "backups"
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        self.fw_dir = self.cc_dir / "firmware_uploads"
        self.fw_dir.mkdir(parents=True, exist_ok=True)

        self.db_path = self.cc_dir / "people.sqlite3"
        self.hw_path = self.cc_dir / "hardware_config.json"
        self.hw_backup_path = self.cc_dir / "hardware_config.bak.json"
        self.ai_path = self.cc_dir / "ai_config.json"
        self.secrets_path = self.cc_dir / "secrets.json"
        self.weather_path = self.cc_dir / "weather_config.json"
        self.motor_path = self.cc_dir / "motor_config.json"
        self.notifications_path = self.cc_dir / "notifications.json"
        self.personality_path = self.cc_dir / "personality.json"

        self._init_db()
        self._init_files()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS people (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    display_name TEXT NOT NULL,
                    nickname TEXT DEFAULT '',
                    preferred_language TEXT DEFAULT 'English',
                    preferred_greeting TEXT DEFAULT '',
                    role TEXT DEFAULT '',
                    relationship TEXT DEFAULT '',
                    communication_preferences TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    consent_status INTEGER NOT NULL DEFAULT 1,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS voice_embeddings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    person_id INTEGER NOT NULL,
                    embedding_json TEXT NOT NULL,
                    sample_rate INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY(person_id) REFERENCES people(id) ON DELETE CASCADE
                )
                """
            )

    def _init_files(self) -> None:
        if not self.hw_path.exists():
            self.hw_path.write_text(json.dumps({"components": _default_components()}, indent=2), encoding="utf-8")
        if not self.ai_path.exists():
            self.ai_path.write_text(
                json.dumps(
                    {
                        "provider": "AgentRouter",
                        "api_endpoint": "https://agent-router.net/aggregate/openai/v1",
                        "model_id": "deepseek-v4-flash",
                        "request_timeout": 30,
                        "token_limit": 2048,
                        "temperature": 0.7,
                        "vision_model": "gpt-5.6-sol",
                        "fallback_model": "",
                        "stt_provider": "",
                        "tts_provider": "",
                        "language_preference": "Automatic",
                        "assistant_name": "GORKHE",
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        if not self.secrets_path.exists():
            self.secrets_path.write_text(json.dumps({"api_key": ""}, indent=2), encoding="utf-8")
        if not self.notifications_path.exists():
            defaults = NotificationSettingsUpdate().model_dump()
            self.notifications_path.write_text(json.dumps(defaults, indent=2), encoding="utf-8")
        if not self.personality_path.exists():
            defaults = PersonalitySettingsUpdate().model_dump()
            self.personality_path.write_text(json.dumps(defaults, indent=2), encoding="utf-8")

    def get_notification_settings(self) -> dict[str, Any]:
        return json.loads(self.notifications_path.read_text(encoding="utf-8"))

    def update_notification_settings(
        self,
        payload: NotificationSettingsUpdate,
    ) -> dict[str, Any]:
        allowed_topics = {"automation", "weather", "mission", "hardware", "system"}
        invalid_topics = sorted(set(payload.topics) - allowed_topics)
        if invalid_topics:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported notification topics: {', '.join(invalid_topics)}",
            )
        try:
            ZoneInfo(payload.timezone)
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(status_code=400, detail=f"Unknown timezone: {payload.timezone}") from exc
        self.notifications_path.write_text(
            json.dumps(payload.model_dump(), indent=2),
            encoding="utf-8",
        )
        return self.get_notification_settings()

    def notification_allowed(self, topic: str, now: datetime | None = None) -> bool:
        settings = self.get_notification_settings()
        if not settings.get("enabled") or not settings.get("topics", {}).get(topic, False):
            return False
        if not settings.get("quiet_hours_enabled"):
            return True
        zone = ZoneInfo(settings["timezone"])
        local_now = (now or datetime.now(zone)).astimezone(zone)
        current = local_now.strftime("%H:%M")
        start = settings["quiet_start"]
        end = settings["quiet_end"]
        quiet = start <= current < end if start < end else current >= start or current < end
        return not quiet

    def get_personality_settings(self) -> dict[str, Any]:
        return json.loads(self.personality_path.read_text(encoding="utf-8"))

    def update_personality_settings(
        self,
        payload: PersonalitySettingsUpdate,
    ) -> dict[str, Any]:
        data = payload.model_dump()
        self.personality_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return data

    def get_weather_location(self, default: str) -> str:
        if not self.weather_path.exists():
            return default
        data = json.loads(self.weather_path.read_text(encoding="utf-8"))
        location = data.get("location") if isinstance(data, dict) else None
        if not isinstance(location, str) or not location.strip():
            raise ValueError("Saved weather location is invalid.")
        return location.strip()

    def set_weather_location(self, location: str) -> str:
        normalized = location.strip()
        if not normalized or len(normalized) > 120:
            raise ValueError("Weather location must be 1 to 120 characters.")
        self.weather_path.write_text(
            json.dumps({"location": normalized}, indent=2),
            encoding="utf-8",
        )
        return normalized

    def get_default_speed(self, default: int, maximum: int) -> int:
        if not self.motor_path.exists():
            return min(default, maximum)
        data = json.loads(self.motor_path.read_text(encoding="utf-8"))
        speed = data.get("default_speed_percent") if isinstance(data, dict) else None
        if isinstance(speed, bool) or not isinstance(speed, int):
            raise ValueError("Saved motor speed setting is invalid.")
        if not 1 <= speed <= maximum:
            raise ValueError(
                f"Saved motor speed {speed}% is outside the configured 1-{maximum}% limit."
            )
        return speed

    def set_default_speed(self, speed: int, maximum: int) -> int:
        if isinstance(speed, bool) or not 1 <= speed <= maximum:
            raise ValueError(f"Speed must be between 1 and {maximum} percent.")
        self.motor_path.write_text(
            json.dumps({"default_speed_percent": speed}, indent=2),
            encoding="utf-8",
        )
        return speed

    # --- People & Voice ---
    def list_people(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT p.*, COUNT(v.id) AS voice_samples
                FROM people p
                LEFT JOIN voice_embeddings v ON v.person_id = p.id
                GROUP BY p.id
                ORDER BY p.id ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def create_person(self, payload: PersonCreate) -> dict[str, Any]:
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO people (display_name, nickname, preferred_language, preferred_greeting,
                    role, relationship, communication_preferences, notes, consent_status, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.display_name,
                    payload.nickname,
                    payload.preferred_language,
                    payload.preferred_greeting,
                    payload.role,
                    payload.relationship,
                    payload.communication_preferences,
                    payload.notes,
                    int(payload.consent_status),
                    int(payload.enabled),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM people WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def delete_person(self, person_id: int) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM voice_embeddings WHERE person_id = ?", (person_id,))
            cur = conn.execute("DELETE FROM people WHERE id = ?", (person_id,))
            return cur.rowcount > 0

    def enroll_voice(self, req: VoiceSampleRequest) -> dict[str, Any]:
        if req.source != "robot_inmp441":
            raise HTTPException(status_code=400, detail="Only robot INMP441 microphone recordings are accepted")
        try:
            pcm = base64.b64decode(req.pcm_base64, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid base64 audio") from exc
        if len(pcm) < 64 or len(pcm) % 2:
            raise HTTPException(status_code=400, detail="PCM must contain at least 32 aligned 16-bit samples")
        emb = compute_voice_embedding(pcm)
        with self._connect() as conn:
            person = conn.execute("SELECT id, consent_status FROM people WHERE id = ?", (req.person_id,)).fetchone()
            if not person:
                raise HTTPException(status_code=404, detail="Person not found")
            if not person["consent_status"]:
                raise HTTPException(status_code=403, detail="Consent is required before enrolling voice")
            conn.execute(
                "INSERT INTO voice_embeddings (person_id, embedding_json, sample_rate, created_at) VALUES (?, ?, ?, ?)",
                (req.person_id, json.dumps(emb), req.sample_rate, time.time()),
            )
        return {"ok": True, "person_id": req.person_id, "embedding_dims": len(emb), "raw_audio_saved": False}

    def identify_voice(self, req: VoiceIdentifyRequest) -> dict[str, Any]:
        try:
            pcm = base64.b64decode(req.pcm_base64, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid base64 audio") from exc
        if len(pcm) < 64 or len(pcm) % 2:
            raise HTTPException(status_code=400, detail="PCM must contain at least 32 aligned 16-bit samples")
        probe = compute_voice_embedding(pcm)
        best_score = -1.0
        best_person: dict[str, Any] | None = None
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT p.*, v.embedding_json
                FROM voice_embeddings v
                JOIN people p ON p.id = v.person_id
                WHERE p.enabled = 1 AND p.consent_status = 1
                """
            ).fetchall()
            for r in rows:
                score = cosine_similarity(probe, json.loads(r["embedding_json"]))
                if score > best_score:
                    best_score = score
                    best_person = dict(r)
        if best_person and best_score >= 0.85:
            lang = (best_person.get("preferred_language") or "").lower()
            name = best_person.get("nickname") or best_person["display_name"]
            greeting = (
                f"नमस्ते {name}! फेरि भेट भयो। आज के नयाँ छ?"
                if "nepali" in lang
                else f"{best_person.get('preferred_greeting') or 'Hello ' + name + '!'}"
            )
            return {"identified": True, "person_id": best_person["id"], "display_name": best_person["display_name"], "confidence": round(best_score, 4), "greeting": greeting}
        return {
            "identified": False,
            "confidence": round(max(best_score, 0.0), 4),
            "greeting": "नमस्ते! तपाईंको आवाज दर्ता भएको प्रोफाइलमा भेटिएन।",
        }

    # --- Hardware & Pin Validation ---
    def get_components(self) -> list[dict[str, Any]]:
        data = json.loads(self.hw_path.read_text(encoding="utf-8"))
        return data.get("components", [])

    def validate_components(self, components: list[dict[str, Any]]) -> list[str]:
        errors: list[str] = []
        used_pins: dict[tuple[str, int], list[tuple[str, str]]] = {}
        for comp in components:
            ctrl = comp.get("controller", "ESP32-S3")
            for pin_name, pin in (comp.get("pins") or {}).items():
                if pin is None or pin < 0:
                    continue
                if ctrl == "ESP32-S3":
                    if pin in ESP32_S3_RESERVED_PINS:
                        errors.append(f"Pin GPIO {pin} ({comp['id']}.{pin_name}) is reserved on ESP32-S3 N16R8")
                    if pin not in ESP32_S3_VALID_PINS:
                        errors.append(f"Pin GPIO {pin} ({comp['id']}.{pin_name}) is out of range for ESP32-S3")
                key = (ctrl, pin)
                role = (comp["id"], re.sub(r"[^a-z0-9]", "", pin_name.lower()))
                existing = used_pins.setdefault(key, [])
                if existing:
                    if not is_allowed_shared_pin_roles(existing + [role]):
                        names = ", ".join(f"{component_id}.{name}" for component_id, name in existing)
                        errors.append(f"Duplicate GPIO {pin} on {ctrl}: {names} conflicts with {comp['id']}.{pin_name}")
                existing.append(role)
        return errors

    def save_components(self, components: list[dict[str, Any]]) -> dict[str, Any]:
        errors = self.validate_components(components)
        if errors:
            raise HTTPException(status_code=400, detail={"validation_errors": errors})
        if self.hw_path.exists():
            shutil.copy2(self.hw_path, self.hw_backup_path)
        self.hw_path.write_text(json.dumps({"components": components}, indent=2), encoding="utf-8")
        return {"ok": True, "count": len(components), "backup_created": self.hw_backup_path.exists()}

    def rollback_components(self) -> dict[str, Any]:
        if not self.hw_backup_path.exists():
            raise HTTPException(status_code=404, detail="No hardware backup available")
        shutil.copy2(self.hw_backup_path, self.hw_path)
        return {"ok": True, "restored": True}

    # --- AI Config (secrets never returned) ---
    def get_ai_config(self) -> dict[str, Any]:
        cfg = json.loads(self.ai_path.read_text(encoding="utf-8"))
        sec = json.loads(self.secrets_path.read_text(encoding="utf-8"))
        key = sec.get("api_key", "")
        cfg["api_key_configured"] = bool(key)
        cfg["api_key_masked"] = f"****{key[-4:]}" if len(key) >= 4 else ("****" if key else "")
        return cfg

    def get_runtime_ai_config(self) -> dict[str, Any]:
        cfg = json.loads(self.ai_path.read_text(encoding="utf-8"))
        sec = json.loads(self.secrets_path.read_text(encoding="utf-8"))
        return {**cfg, "api_key": sec.get("api_key", "")}

    def update_ai_config(self, payload: AIConfigUpdate) -> dict[str, Any]:
        if payload.provider != "AgentRouter":
            raise HTTPException(status_code=400, detail="Only the AgentRouter provider is supported.")
        data = payload.model_dump(exclude={"api_key"})
        data["runtime_configured"] = True
        self.ai_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        if payload.api_key is not None:
            self.secrets_path.write_text(json.dumps({"api_key": payload.api_key}, indent=2), encoding="utf-8")
        return self.get_ai_config()

    # --- Backup & Restore ---
    def create_backup(self, include_embeddings: bool = False) -> Path:
        ts = int(time.time())
        zip_path = self.backups_dir / f"gorkhe-backup-{ts}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("metadata.json", json.dumps({"schema_version": SCHEMA_VERSION, "created_at": ts}))
            if self.db_path.exists():
                zf.write(self.db_path, "people.sqlite3")
            if self.hw_path.exists():
                zf.write(self.hw_path, "hardware_config.json")
            if self.ai_path.exists():
                zf.write(self.ai_path, "ai_config.json")
            if self.weather_path.exists():
                zf.write(self.weather_path, "weather_config.json")
            if self.motor_path.exists():
                zf.write(self.motor_path, "motor_config.json")
            if self.notifications_path.exists():
                zf.write(self.notifications_path, "notifications.json")
            if self.personality_path.exists():
                zf.write(self.personality_path, "personality.json")
            main_db = self.data_dir / "gorkhe.sqlite3"
            if main_db.exists():
                zf.write(main_db, "gorkhe.sqlite3")
        return zip_path

    def list_backups(self) -> list[str]:
        return sorted(
            path.name
            for path in self.backups_dir.iterdir()
            if path.is_file() and path.name.startswith("gorkhe-backup-") and path.suffix == ".zip"
        )

    def restore_backup(self, zip_path: Path, categories: list[str], confirm: bool) -> dict[str, Any]:
        if not confirm:
            raise HTTPException(status_code=400, detail="Explicit confirmation required for restore")
        if not zip_path.exists():
            raise HTTPException(status_code=404, detail="Backup file not found")
        allowed_categories = {
            "people",
            "hardware",
            "ai_config",
            "weather",
            "motor_profile",
            "notifications",
            "personality",
            "memory",
        }
        invalid_categories = sorted(set(categories) - allowed_categories)
        if invalid_categories:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported backup categories: {', '.join(invalid_categories)}",
            )
        with zipfile.ZipFile(zip_path, "r") as zf:
            meta = json.loads(zf.read("metadata.json"))
            if meta.get("schema_version") != SCHEMA_VERSION:
                raise HTTPException(status_code=400, detail="Incompatible backup schema version")
            restored: list[str] = []
            if "people" in categories and "people.sqlite3" in zf.namelist():
                self.db_path.write_bytes(zf.read("people.sqlite3"))
                restored.append("people")
            if "hardware" in categories and "hardware_config.json" in zf.namelist():
                self.hw_path.write_bytes(zf.read("hardware_config.json"))
                restored.append("hardware")
            if "ai_config" in categories and "ai_config.json" in zf.namelist():
                self.ai_path.write_bytes(zf.read("ai_config.json"))
                restored.append("ai_config")
            if "weather" in categories and "weather_config.json" in zf.namelist():
                self.weather_path.write_bytes(zf.read("weather_config.json"))
                restored.append("weather")
            if "motor_profile" in categories and "motor_config.json" in zf.namelist():
                self.motor_path.write_bytes(zf.read("motor_config.json"))
                restored.append("motor_profile")
            if "notifications" in categories and "notifications.json" in zf.namelist():
                self.notifications_path.write_bytes(zf.read("notifications.json"))
                restored.append("notifications")
            if "personality" in categories and "personality.json" in zf.namelist():
                self.personality_path.write_bytes(zf.read("personality.json"))
                restored.append("personality")
            if "memory" in categories and "gorkhe.sqlite3" in zf.namelist():
                staging_path = self.data_dir / "gorkhe.sqlite3.restore"
                try:
                    staging_path.write_bytes(zf.read("gorkhe.sqlite3"))
                    connection = sqlite3.connect(staging_path)
                    try:
                        integrity = connection.execute("PRAGMA integrity_check").fetchone()
                    finally:
                        connection.close()
                    if not integrity or integrity[0] != "ok":
                        staging_path.unlink(missing_ok=True)
                        raise HTTPException(status_code=400, detail="Memory database failed integrity validation.")
                    os.replace(staging_path, self.data_dir / "gorkhe.sqlite3")
                except HTTPException:
                    raise
                except (OSError, sqlite3.Error) as exc:
                    try:
                        staging_path.unlink(missing_ok=True)
                    except OSError:
                        pass
                    raise HTTPException(
                        status_code=500,
                        detail=f"Memory database restore failed: {exc}",
                    ) from exc
                restored.append("memory")
        return {"ok": True, "restored": restored}


def build_control_center_router(
    store: ControlCenterStore,
    on_ai_config_update: Callable[[dict[str, Any]], None] | None = None,
    on_personality_update: Callable[[dict[str, Any]], None] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/cc", tags=["control-center"])

    @router.get("/software-info")
    def software_info() -> dict[str, Any]:
        return {
            "backend_version": BACKEND_VERSION,
            "dashboard_version": DASHBOARD_VERSION,
            "schema_version": SCHEMA_VERSION,
            "firmware_compatibility": ["1.1.0-s3", "1.0.0-cam"],
            "migration_version": "001_initial",
        }

    @router.get("/people")
    def get_people() -> dict[str, Any]:
        return {"people": store.list_people()}

    @router.post("/people")
    def add_person(payload: PersonCreate) -> dict[str, Any]:
        return {"person": store.create_person(payload)}

    @router.delete("/people/{person_id}")
    def remove_person(person_id: int) -> dict[str, Any]:
        if not store.delete_person(person_id):
            raise HTTPException(status_code=404, detail="Person not found")
        return {"ok": True}

    @router.post("/voice/enroll")
    def enroll_voice(req: VoiceSampleRequest) -> dict[str, Any]:
        return store.enroll_voice(req)

    @router.post("/voice/identify")
    def identify_voice(req: VoiceIdentifyRequest) -> dict[str, Any]:
        return store.identify_voice(req)

    @router.get("/components")
    def get_components() -> dict[str, Any]:
        return {"components": store.get_components()}

    @router.post("/components")
    def upsert_component(item: ComponentItem) -> dict[str, Any]:
        comps = store.get_components()
        idx = next((i for i, c in enumerate(comps) if c["id"] == item.id), None)
        if idx is None:
            comps.append(item.model_dump())
        else:
            comps[idx] = item.model_dump()
        return store.save_components(comps)

    @router.delete("/components/{component_id}")
    def delete_component(component_id: str) -> dict[str, Any]:
        comps = [c for c in store.get_components() if c["id"] != component_id]
        return store.save_components(comps)

    @router.post("/components/rollback")
    def rollback_components() -> dict[str, Any]:
        return store.rollback_components()

    @router.get("/ai-config")
    def get_ai_config() -> dict[str, Any]:
        return store.get_ai_config()

    @router.post("/ai-config")
    def update_ai_config(payload: AIConfigUpdate) -> dict[str, Any]:
        result = store.update_ai_config(payload)
        if on_ai_config_update is not None:
            on_ai_config_update(store.get_runtime_ai_config())
        return result

    @router.get("/notification-settings")
    def get_notification_settings() -> dict[str, Any]:
        return store.get_notification_settings()

    @router.put("/notification-settings")
    def update_notification_settings(
        payload: NotificationSettingsUpdate,
    ) -> dict[str, Any]:
        return store.update_notification_settings(payload)

    @router.get("/personality-settings")
    def get_personality_settings() -> dict[str, Any]:
        return store.get_personality_settings()

    @router.put("/personality-settings")
    def update_personality_settings(
        payload: PersonalitySettingsUpdate,
    ) -> dict[str, Any]:
        settings_payload = store.update_personality_settings(payload)
        if on_personality_update is not None:
            on_personality_update(settings_payload)
        return settings_payload

    @router.post("/firmware/validate")
    async def validate_firmware(
        board: str = Form(...),
        version: str = Form(...),
        file: UploadFile = File(...),
    ) -> dict[str, Any]:
        if board not in {"ESP32-S3-N16R8", "ESP32-CAM-AI-THINKER"}:
            raise HTTPException(status_code=400, detail="Unsupported target board")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", version):
            raise HTTPException(status_code=400, detail="Invalid firmware version label")
        content = await file.read(16 * 1024 * 1024 + 1)
        if len(content) > 16 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Firmware image exceeds the 16 MiB upload limit")
        if len(content) < 16 or content[0] != 0xE9:
            raise HTTPException(status_code=400, detail="Invalid ESP32 firmware binary (missing 0xE9 magic byte)")
        sha256 = hashlib.sha256(content).hexdigest()
        dest = store.fw_dir / f"{board}-{version}.bin"
        dest.write_bytes(content)
        return {"valid": True, "board": board, "version": version, "size_bytes": len(content), "sha256": sha256}

    @router.post("/backup")
    def create_backup() -> dict[str, Any]:
        path = store.create_backup()
        return {"ok": True, "backup_file": path.name}

    @router.get("/backups")
    def list_backups() -> dict[str, Any]:
        return {"backups": store.list_backups()}

    @router.get("/backups/{backup_file}")
    def download_backup(backup_file: str):
        if Path(backup_file).name != backup_file or not backup_file.endswith(".zip"):
            raise HTTPException(status_code=400, detail="Invalid backup file name")
        path = store.backups_dir / backup_file
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Backup file not found")
        return FileResponse(path, media_type="application/zip", filename=backup_file)

    @router.post("/restore/{backup_file}")
    def restore_backup(backup_file: str, req: RestoreRequest) -> dict[str, Any]:
        if Path(backup_file).name != backup_file or not backup_file.endswith(".zip"):
            raise HTTPException(status_code=400, detail="Invalid backup file name")
        result = store.restore_backup(
            store.backups_dir / backup_file,
            req.categories,
            req.confirm,
        )
        if "ai_config" in result["restored"] and on_ai_config_update is not None:
            on_ai_config_update(store.get_runtime_ai_config())
        if "personality" in result["restored"] and on_personality_update is not None:
            on_personality_update(store.get_personality_settings())
        return result

    return router
