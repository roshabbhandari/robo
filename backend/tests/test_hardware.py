from app.hardware import (
    STATUS_VALUES,
    build_hardware_status,
    load_firmware_config,
    validate_gpio_configuration,
)


def test_firmware_pin_map_has_only_valid_assignments_and_expected_shared_i2s():
    config = load_firmware_config()
    validation = validate_gpio_configuration(config)

    assert validation["valid"] is True
    assert validation["errors"] == []
    assert config["I2S_MIC_BCLK_PIN"] == config["I2S_SPK_BCLK_PIN"] == 1
    assert config["I2S_MIC_LRC_PIN"] == config["I2S_SPK_LRC_PIN"] == 2
    assert config["SETUP_BUTTON_PIN"] == 0
    assert any("strapping GPIO0" in message for message in validation["warnings"])
    assert config["MOTOR_IN1_PIN"] == -1


def test_unassigned_firmware_gpio_macros_are_reported():
    status = build_hardware_status()

    assert {
        "MOTOR_IN1_PIN",
        "MOTOR_IN2_PIN",
        "MOTOR_IN3_PIN",
        "MOTOR_IN4_PIN",
        "MOTOR_ENABLE_A_PIN",
        "MOTOR_ENABLE_B_PIN",
    }.issubset(status["unassigned_gpio_macros"])


def test_gpio_validator_rejects_nonexistent_and_conflicting_pins():
    missing_gpio = validate_gpio_configuration({"TEST_PIN": 22})
    collision = validate_gpio_configuration({"LEFT_PIN": 5, "RIGHT_PIN": 5})

    assert any("nonexistent" in message for message in missing_gpio["errors"])
    assert any("assigned more than once" in message for message in collision["errors"])


def test_hardware_status_never_infers_physical_presence_from_pin_configuration():
    offline = build_hardware_status({}, controller_connected=False)
    offline_components = {component["id"]: component for component in offline["components"]}

    assert offline_components["esp32_s3"]["status"] == "Disconnected"
    assert offline_components["inmp441"]["status"] == "Disconnected"
    assert offline_components["tft"]["status"] == "Disconnected"
    assert offline_components["motor_driver"]["status"] == "Configuration required"
    assert offline_components["esp32_cam"]["status"] == "Unavailable"
    assert all(component["status"] in STATUS_VALUES for component in offline["components"])


def test_hardware_status_uses_samples_but_keeps_driver_only_devices_unverified():
    telemetry = {
        "board_variant": "ESP32-S3-N16R8",
        "firmware_version": "test",
        "microphone_configured": True,
        "microphone_signal_detected": True,
        "speaker_configured": True,
        "display_driver_ready": True,
        "display_initialization_attempted": True,
        "sensor_sampled": True,
        "dht_reading_valid": True,
        "temperature_c": 24,
        "humidity_percent": 45,
        "ultrasonic_reading_valid": True,
        "distance_cm": 80,
        "left_ir": 1,
        "right_ir": 0,
    }
    data = build_hardware_status(telemetry, controller_connected=True)
    components = {component["id"]: component for component in data["components"]}

    assert components["esp32_s3"]["status"] == "Connected and verified"
    assert components["dht11"]["status"] == "Connected and verified"
    assert components["hcsr04"]["status"] == "Connected and verified"
    assert components["inmp441"]["status"] == "Not physically tested"
    assert components["max98357a"]["status"] == "Not physically tested"
    assert components["tft"]["status"] == "Not physically tested"
    assert components["ir_left"]["status"] == "Configuration required"
