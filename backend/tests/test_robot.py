import pytest

from app.models import RobotCommand
from app.robot import RobotState


def test_movement_requires_heartbeat_and_rejects_overlap():
    state = RobotState(max_speed=70, command_timeout_ms=2000)
    with pytest.raises(ValueError, match="unavailable"):
        state.validate_command(RobotCommand(action="FORWARD", speed=40))

    state.heartbeat()
    state.telemetry["motor_configured"] = True
    command = state.validate_command(RobotCommand(action="FORWARD", speed=90))
    assert command["speed"] == 70
    state.apply_command(command)
    with pytest.raises(ValueError, match="still active"):
        state.validate_command(RobotCommand(action="LEFT", speed=30))


def test_missing_speed_uses_conservative_default():
    state = RobotState(max_speed=70, command_timeout_ms=2000, default_speed=30)
    state.heartbeat()
    state.telemetry["motor_configured"] = True
    command = state.validate_command(RobotCommand(action="FORWARD"))
    assert command["speed"] == 30


def test_emergency_stop_clears_queued_motion_and_requires_manual_release():
    state = RobotState(max_speed=70, command_timeout_ms=2000)
    state.heartbeat()
    state.telemetry["motor_configured"] = True
    state.apply_command({"action": "FORWARD", "speed": 30})
    state.apply_command({"action": "EMERGENCY_STOP", "speed": 0})

    assert list(state.pending_controller_commands) == [
        {"action": "EMERGENCY_STOP", "speed": 0}
    ]
    with pytest.raises(ValueError, match="emergency stopped"):
        state.validate_command(RobotCommand(action="FORWARD"))

    state.clear_emergency_stop()
    assert state.emergency_stopped is True
    assert state.emergency_reset_pending is True
    assert list(state.pending_controller_commands) == [{"action": "STOP", "speed": 0}]


def test_stop_discards_stale_queued_actions():
    state = RobotState(max_speed=70, command_timeout_ms=2000)
    state.pending_controller_commands.extend([
        {"action": "SERVO_LEFT", "speed": None},
        {"action": "SERVO_RIGHT", "speed": None},
    ])
    state.apply_command({"action": "STOP", "speed": 0})
    assert list(state.pending_controller_commands) == [{"action": "STOP", "speed": 0}]


def test_queued_motion_is_not_reported_as_controller_motion():
    state = RobotState(max_speed=70, command_timeout_ms=2000)
    state.heartbeat()
    state.telemetry["motor_configured"] = True
    state.apply_command({"action": "FORWARD", "speed": 30})
    assert state.active_motion is None
    assert state.pending_motion == "FORWARD"


def test_stop_waits_for_controller_confirmation_before_clearing_motion():
    state = RobotState(max_speed=70, command_timeout_ms=2000)
    state.active_motion = "FORWARD"
    state.apply_command({"action": "STOP", "speed": 0})
    assert state.active_motion == "FORWARD"
    assert list(state.pending_controller_commands) == [{"action": "STOP", "speed": 0}]


def test_emergency_release_clears_only_after_controller_reports_stop():
    state = RobotState(max_speed=70, command_timeout_ms=2000)
    state.heartbeat()
    state.emergency_stopped = True
    state.clear_emergency_stop()
    state.report_movement("EMERGENCY_STOP")
    assert state.emergency_stopped is True
    assert state.emergency_reset_pending is True
    state.report_movement("STOP")
    assert state.emergency_stopped is False
    assert state.emergency_reset_pending is False



def test_display_commands_require_connected_controller_and_ready_display():
    state = RobotState(max_speed=70, command_timeout_ms=2000)

    with pytest.raises(ValueError, match="offline"):
        state.queue_display_command("screen", "SENSORS")

    state.heartbeat()
    state.telemetry["display_driver_ready"] = False
    with pytest.raises(ValueError, match="not reporting a ready display"):
        state.queue_display_command("screen", "SENSORS")

    state.telemetry["display_driver_ready"] = True
    queued = state.queue_display_command("screen", "SENSORS")
    assert queued == {
        "action": "DISPLAY_SCREEN",
        "value": "SENSORS",
        "speed": 0,
    }
    assert list(state.pending_controller_commands) == [queued]


def test_display_commands_cannot_request_motor_or_arbitrary_actions():
    state = RobotState(max_speed=70, command_timeout_ms=2000)
    state.heartbeat()
    state.telemetry["display_driver_ready"] = True

    with pytest.raises(ValueError, match="Unsupported display"):
        state.queue_display_command("screen", "FORWARD")
    with pytest.raises(ValueError, match="Unsupported display"):
        state.queue_display_command("motor", "FORWARD")
    assert not state.pending_controller_commands



def test_display_commands_stay_locked_during_emergency_stop():
    state = RobotState(max_speed=70, command_timeout_ms=2000)
    state.heartbeat()
    state.telemetry["display_driver_ready"] = True
    state.emergency_stopped = True

    with pytest.raises(ValueError, match="emergency stop"):
        state.queue_display_command("screen", "STATUS")
    assert not state.pending_controller_commands
