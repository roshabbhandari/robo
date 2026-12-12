"""Event-driven visual state selection shared by the dashboard and display API."""
from dataclasses import dataclass
import time


PRIORITY = {
    "BOOTING": 5,
    "IDLE": 0,
    "WAKEUP": 20,
    "SLEEPING": 5,
    "MUSIC": 10,
    "SUCCESS": 20,
    "HAPPY": 20,
    "CURIOUS": 20,
    "SAD": 20,
    "SURPRISED": 20,
    "SPEECH_DETECTED": 35,
    "TRANSCRIBING": 30,
    "SPEAKING": 30,
    "THINKING": 30,
    "LISTENING": 30,
    "AI_RESPONDING": 30,
    "INTERRUPTED": 40,
    "SCANNING": 35,
    "LINE_FOLLOWING": 40,
    "OFFLINE": 60,
    "OBSTACLE_WARNING": 60,
    "MOVING_FORWARD": 40,
    "MOVING_BACKWARD": 40,
    "TURNING_LEFT": 40,
    "TURNING_RIGHT": 40,
    "WARNING": 60,
    "ERROR": 80,
    "EMERGENCY_STOP": 100,
}

MOTION_STATES = {
    "FORWARD": "MOVING_FORWARD",
    "BACKWARD": "MOVING_BACKWARD",
    "LEFT": "TURNING_LEFT",
    "RIGHT": "TURNING_RIGHT",
}


@dataclass
class AnimationStateManager:
    state: str = "IDLE"
    source: str = "system"
    message: str = "Ready"
    priority: int = 0
    event_expires_at: float | None = None

    def set(
        self,
        state: str,
        source: str,
        message: str = "",
        duration_seconds: float | None = None,
    ) -> dict:
        state = state.upper()
        self.state = state
        self.source = source
        self.message = message or state.replace("_", " ").title()
        self.priority = PRIORITY.get(state, 25)
        self.event_expires_at = (
            time.monotonic() + duration_seconds
            if duration_seconds is not None
            else None
        )
        return self.snapshot()

    def derive(self, *, emergency: bool, movement: str | None, telemetry: dict,
               camera_status: str, music_playing: bool = False,
               music_paused: bool = False) -> dict:
        if emergency:
            return self.set("EMERGENCY_STOP", "safety", "Emergency stop active")
        obstacle = telemetry.get("obstacle_detected") is True
        if obstacle:
            return self.set("OBSTACLE_WARNING", "sensor", "Obstacle reported by controller")
        if movement in MOTION_STATES:
            base = (MOTION_STATES[movement], "controller", f"Controller reports {movement.lower()}")
        elif camera_status in {"disconnected", "error"}:
            base = ("WARNING", "camera", f"Camera {camera_status}")
        elif music_playing and not music_paused:
            base = ("MUSIC", "music", "Music playback active")
        else:
            base = ("IDLE", "system", "Ready")

        if (
            self.event_expires_at is not None
            and self.event_expires_at > time.monotonic()
            and self.priority > PRIORITY.get(base[0], 0)
        ):
            return self.snapshot()
        return self.set(*base)

    def snapshot(self) -> dict:
        return {"state": self.state, "source": self.source,
                "message": self.message, "priority": self.priority}
