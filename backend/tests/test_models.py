import pytest

from app.models import RobotCommand


def test_valid_movement_command():
    command = RobotCommand(action="forward", speed=40).validate_action()
    assert command.action == "FORWARD"
    assert command.speed == 40


def test_unknown_action_rejected():
    with pytest.raises(ValueError, match="Unsupported"):
        RobotCommand(action="DELETE_ALL").validate_action()


def test_emergency_stop_sets_zero_speed():
    command = RobotCommand(action="EMERGENCY_STOP", speed=100).validate_action()
    assert command.action == "EMERGENCY_STOP"
    assert command.speed == 0
