from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from pathlib import Path

router = APIRouter(prefix="/api/face", tags=["face"])


class FaceSettings(BaseModel):
    display_type: Literal["OLED", "TFT", "NONE"] = "OLED"
    eye_shape: Literal["Round", "CyberHex", "Viper", "TechRect"] = "Round"
    eye_color: Literal["Cyan", "Green", "White", "Amber", "Red"] = "Cyan"
    eye_size: int = Field(default=24, ge=10, le=48)
    eye_spacing: int = Field(default=16, ge=4, le=40)
    pupil_radius: int = Field(default=5, ge=2, le=12)
    animation_speed_ms: int = Field(default=40, ge=15, le=100)
    glow_enabled: bool = True
    default_screen: Literal["Face", "MusicPlayer", "Status"] = "Face"
    current_expression: str = "IDLE"


_settings_file = Path(__file__).resolve().parents[1] / "data" / "face_settings.json"


def _load_settings() -> FaceSettings:
    try:
        return FaceSettings.model_validate_json(_settings_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return FaceSettings()


_face_config = _load_settings()


@router.get("/config")
def get_face_config() -> FaceSettings:
    return _face_config


@router.post("/config")
def update_face_config(cfg: FaceSettings) -> FaceSettings:
    global _face_config
    _face_config = cfg
    _settings_file.parent.mkdir(parents=True, exist_ok=True)
    temporary = _settings_file.with_suffix(".tmp")
    try:
        temporary.write_text(cfg.model_dump_json(indent=2), encoding="utf-8")
        temporary.replace(_settings_file)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise
    return _face_config


@router.post("/expression/{expr}")
def set_expression(expr: str):
    valid = {"IDLE", "LISTENING", "THINKING", "SPEAKING", "HAPPY", "CONFUSED", "SURPRISED", "SLEEPING", "ERROR", "MUSIC", "SEARCHING", "SUCCESS", "ESTOP", "EMERGENCY_STOP", "MOVING_FORWARD", "MOVING_BACKWARD", "TURNING_LEFT", "TURNING_RIGHT", "WARNING", "DIAGNOSTICS", "UPDATING"}
    upper = expr.upper()
    if upper in valid:
        _face_config.current_expression = upper
        return {"ok": True, "expression": upper}
    raise HTTPException(status_code=422, detail=f"Invalid expression {expr}")
