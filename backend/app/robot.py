import asyncio
import time
from collections import deque
from typing import Any

from .models import RobotCommand


class RobotState:
    def __init__(self, max_speed: int, command_timeout_ms: int, default_speed: int = 35) -> None:
        self.max_speed = max(0, min(100, max_speed))
        self.default_speed = max(0, min(self.max_speed, default_speed))
        self.command_timeout_ms = command_timeout_ms
        self.mode = "MANUAL"
        self.emergency_stopped = False
        self.emergency_reset_pending = False
        self.active_motion: str | None = None
        self.pending_motion: str | None = None
        self.controller_connected = False
        self.last_controller_heartbeat = 0.0
        self.telemetry: dict[str, Any] = {}
        self.logs: deque[dict[str, str]] = deque(maxlen=500)
        self.pending_controller_commands: deque[dict[str, Any]] = deque(maxlen=50)
        self.vision_verified_model: str | None = None

    def heartbeat(self) -> None:
        self.last_controller_heartbeat = time.monotonic()
        self.controller_connected = True

    def set_default_speed(self, speed: int) -> int:
        if not 1 <= speed <= self.max_speed:
            raise ValueError(f"Speed must be between 1 and {self.max_speed} percent.")
        self.default_speed = speed
        self.add_log("configuration", f"Default requested PWM set to {speed}%")
        return self.default_speed

    def stale_command_state(self) -> bool:
        if not self.last_controller_heartbeat:
            return True
        return (time.monotonic() - self.last_controller_heartbeat) * 1000 > self.command_timeout_ms

    def report_movement(self, movement: str | None) -> None:
        if movement in {"FORWARD", "BACKWARD", "LEFT", "RIGHT"}:
            self.active_motion = movement
            if self.pending_motion == movement:
                self.pending_motion = None
        elif movement == "STOP":
            self.active_motion = None
            self.pending_motion = None
            if self.emergency_reset_pending:
                self.emergency_stopped = False
                self.emergency_reset_pending = False
        elif movement == "EMERGENCY_STOP":
            self.active_motion = None
            self.pending_motion = None
            self.emergency_stopped = True

    def clear_emergency_stop(self) -> None:
        if not self.controller_connected or self.stale_command_state():
            raise ValueError("Cannot clear emergency stop while the ESP32-S3 is disconnected.")
        self.emergency_reset_pending = True
        self.pending_motion = None
        self.pending_controller_commands.clear()
        self.pending_controller_commands.append({"action": "STOP", "speed": 0})

    def validate_command(self, command: RobotCommand) -> dict[str, Any]:
        command = command.validate_action()
        if self.emergency_stopped and command.action != "EMERGENCY_STOP":
            raise ValueError("Robot is emergency stopped. Clear the stop before movement.")
        if command.action in {"FORWARD", "BACKWARD", "LEFT", "RIGHT"}:
            if not self.controller_connected or self.stale_command_state():
                raise ValueError("ESP32-S3 controller is unavailable or not heartbeating.")
            if not self.telemetry.get("motor_configured", False):
                raise ValueError("Motor GPIO, driver enable pins, and motor power/specifications are not confirmed.")
            if self.active_motion or self.pending_motion:
                raise ValueError(
                    f"{self.active_motion or self.pending_motion} is still active or awaiting controller confirmation; stop it before issuing another movement command."
                )
        if command.action.startswith("SERVO_") and (
            not self.controller_connected or self.stale_command_state()
        ):
            raise ValueError("ESP32-S3 controller is unavailable or not heartbeating.")
        if command.action.startswith("SERVO_") and not self.telemetry.get("servo_configured", False):
            raise ValueError("Servo model, signal pin, and power requirements are not confirmed.")
        speed = command.speed
        if command.action in {"FORWARD", "BACKWARD", "LEFT", "RIGHT"}:
            speed = self.default_speed if speed is None else speed
            if speed == 0:
                raise ValueError("Movement speed must be greater than zero; use STOP to halt.")
            speed = min(speed, self.max_speed)
        return {"action": command.action, "speed": speed}

    def apply_command(self, command: dict[str, Any]) -> dict[str, Any]:
        action = command["action"]
        if action == "EMERGENCY_STOP":
            self.emergency_stopped = True
            self.emergency_reset_pending = False
            self.mode = "MANUAL"
            self.active_motion = None
            self.pending_motion = None
            self.pending_controller_commands.clear()
            self.pending_controller_commands.append({"action": action, "speed": 0})
        elif action == "STOP":
            self.emergency_stopped = False
            self.pending_motion = None
            self.pending_controller_commands.clear()
            self.pending_controller_commands.append({"action": action, "speed": 0})
        elif action in {"FORWARD", "BACKWARD", "LEFT", "RIGHT"}:
            self.emergency_stopped = False
            self.pending_motion = action
            self.mode = "MANUAL"
            self.pending_controller_commands.append(command)
        elif action in {"SERVO_LEFT", "SERVO_CENTER", "SERVO_RIGHT"}:
            self.pending_controller_commands.append(command)
        self.add_log("command", action)
        return {"ok": True, "applied": command}

    def queue_display_command(self, command: str, value: str) -> dict[str, Any]:
        expressions = {
            "IDLE", "LISTENING", "THINKING", "SPEAKING", "HAPPY",
            "CONFUSED", "SURPRISED", "SLEEPING", "ERROR", "MUSIC",
            "SEARCHING", "SUCCESS",
        }
        screens = {
            "FACE", "MUSIC_PLAYER", "STATUS", "SENSORS", "WEATHER",
            "TIME", "AI_ASSISTANT", "WIFI_STATUS", "NOTIFICATIONS",
        }
        if self.emergency_stopped:
            raise ValueError("Display changes are locked while the emergency stop is active.")

        if command == "expression":
            if value not in expressions:
                raise ValueError("Unsupported display expression.")
            action = "DISPLAY_EXPRESSION"
        elif command == "screen":
            if value not in screens:
                raise ValueError("Unsupported display screen.")
            action = "DISPLAY_SCREEN"
        else:
            raise ValueError("Unsupported display command.")

        if not self.controller_connected or self.stale_command_state():
            raise ValueError("ESP32-S3 controller is offline; display command was not queued.")
        if not self.telemetry.get("display_driver_ready", False):
            raise ValueError("ESP32 display is not reporting a ready display driver.")
        if self.pending_controller_commands.maxlen and len(self.pending_controller_commands) >= self.pending_controller_commands.maxlen:
            raise ValueError("Controller command queue is full; try again after it reconnects.")
        queued = {"action": action, "value": value, "speed": 0}
        self.pending_controller_commands.append(queued)
        self.add_log("display", f"Queued {command}: {value}")
        return queued

    def add_log(self, kind: str, message: str) -> None:
        self.logs.append({"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                          "kind": kind, "message": message})
