from app.intents import parse_intent


def test_wake_phrase_and_speed_are_parsed():
    intent = parse_intent("Hey Gorkhe, move slowly forward")
    assert intent["intent"] == "move"
    assert intent["action"] == "FORWARD"
    assert intent["speed"] == 25
    assert intent["requires_validation"] is True


def test_rotation_is_not_reported_as_exact_or_supported():
    intent = parse_intent("spin 360 degrees")
    assert intent["intent"] == "rotate"
    assert intent["supported"] is False
    assert "IMU" in intent["message"]


def test_multi_step_mission_is_explicitly_unavailable():
    intent = parse_intent("move forward, then scan left")
    assert intent["intent"] == "mission"
    assert intent["supported"] is False


def test_sensor_questions_are_structured():
    intent = parse_intent("How far is the obstacle?")
    assert intent["intent"] == "sensor_query"
    assert intent["target"] == "distance"


def test_weather_and_time_questions_route_to_local_capabilities():
    assert parse_intent("Will it rain tomorrow?") == {
        "intent": "weather_query",
        "horizon": "tomorrow",
        "requires_validation": True,
    }
    assert parse_intent("What day is tomorrow?")["intent"] == "time_query"


def test_line_following_is_explicitly_blocked_until_hardware_is_verified():
    intent = parse_intent("Gorkhe, follow the line")
    assert intent["intent"] == "line_follow"
    assert intent["supported"] is False
    assert "motor GPIO/driver" in intent["message"]


def test_speed_requests_change_only_the_bounded_default_pwm_profile():
    assert parse_intent("Gorkhe, speed 30 percent")["speed"] == 30
    assert parse_intent("set speed 150 percent")["supported"] is False
