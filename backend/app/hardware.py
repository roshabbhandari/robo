from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIRMWARE_CONFIG = PROJECT_ROOT / "firmware" / "s3" / "include" / "config.h"
PLATFORMIO_CONFIG = PROJECT_ROOT / "firmware" / "s3" / "platformio.ini"
CAMERA_FIRMWARE = PROJECT_ROOT / "firmware" / "cam" / "esp32cam" / "esp32cam.ino"

ESP32_S3_GPIO_NUMBERS = set(range(0, 22)) | set(range(26, 49))
ESP32_S3_RESERVED_PINS = set(range(26, 38)) | {19, 20, 48}
ESP32_S3_VALID_PINS = ESP32_S3_GPIO_NUMBERS - ESP32_S3_RESERVED_PINS
ESP32_S3_STRAPPING_PINS = {0, 3, 45, 46}

STATUS_VALUES = {
    "Configured",
    "Connected and verified",
    "Disconnected",
    "Unavailable",
    "Not physically tested",
    "Configuration required",
    "Error",
}

_COMPONENTS: tuple[dict[str, Any], ...] = (
    {
        "id": "esp32_s3",
        "name": "ESP32-S3 N16R8 controller",
        "category": "Controller",
        "model": "ESP32-S3 N16R8 (physical module marking unverified)",
        "protocol": "Wi-Fi / HTTP telemetry",
        "kind": "controller",
        "pins": (),
    },
    {
        "id": "setup_button",
        "name": "Optional setup button",
        "category": "Input",
        "model": "Optional; physical button unconfirmed",
        "protocol": "GPIO",
        "kind": "setup_button",
        "pins": (("Signal", "SETUP_BUTTON_PIN", "Input", "3.3 V"),),
    },
    {
        "id": "inmp441",
        "name": "INMP441 microphone",
        "category": "Audio input",
        "model": "INMP441 (physical module unverified)",
        "protocol": "I2S RX",
        "kind": "microphone",
        "pins": (
            ("SCK / BCLK", "I2S_MIC_BCLK_PIN", "Clock output", "3.3 V logic"),
            ("WS / LRC", "I2S_MIC_LRC_PIN", "Clock output", "3.3 V logic"),
            ("SD", "I2S_MIC_DIN_PIN", "Data input", "3.3 V logic"),
        ),
    },
    {
        "id": "max98357a",
        "name": "MAX98357A amplifier",
        "category": "Audio output",
        "model": "MAX98357A (physical module unverified)",
        "protocol": "I2S TX",
        "kind": "speaker",
        "pins": (
            ("BCLK", "I2S_SPK_BCLK_PIN", "Clock output", "3.3 V logic"),
            ("LRC", "I2S_SPK_LRC_PIN", "Clock output", "3.3 V logic"),
            ("DIN", "I2S_SPK_DOUT_PIN", "Data output", "3.3 V logic"),
        ),
    },
    {
        "id": "servo",
        "name": "Servo",
        "category": "Actuator",
        "model": "Model and external supply unconfirmed",
        "protocol": "PWM",
        "kind": "servo",
        "pins": (("Signal", "SERVO_PIN", "Output", "3.3 V logic"),),
    },
    {
        "id": "hcsr04",
        "name": "HC-SR04 ultrasonic sensor",
        "category": "Distance sensor",
        "model": "HC-SR04 (physical module unverified)",
        "protocol": "GPIO pulse",
        "kind": "ultrasonic",
        "pins": (
            ("TRIG", "HCSR04_TRIG_PIN", "Output", "3.3 V logic"),
            ("ECHO", "HCSR04_ECHO_PIN", "Input", "Must be level-shifted to <=3.3 V"),
        ),
    },
    {
        "id": "ir_left",
        "name": "Left IR sensor",
        "category": "IR sensor",
        "model": "Type and voltage unconfirmed",
        "protocol": "GPIO digital input",
        "kind": "ir_left",
        "pins": (("Signal", "IR_LEFT_PIN", "Input", "Must be <=3.3 V"),),
    },
    {
        "id": "ir_right",
        "name": "Right IR sensor",
        "category": "IR sensor",
        "model": "Type and voltage unconfirmed",
        "protocol": "GPIO digital input",
        "kind": "ir_right",
        "pins": (("Signal", "IR_RIGHT_PIN", "Input", "Must be <=3.3 V"),),
    },
    {
        "id": "dht11",
        "name": "DHT11",
        "category": "Environment sensor",
        "model": "DHT11 (physical module unverified)",
        "protocol": "Single-wire digital",
        "kind": "dht",
        "pins": (("DATA", "DHT_PIN", "Bidirectional", "3.3 V logic"),),
    },
    {
        "id": "oled",
        "name": "OLED display",
        "category": "Display",
        "model": "Controller and resolution unconfirmed",
        "protocol": "I2C",
        "kind": "oled",
        "pins": (
            ("SDA", "OLED_SDA_PIN", "Bidirectional", "3.3 V logic"),
            ("SCL", "OLED_SCL_PIN", "Clock output", "3.3 V logic"),
        ),
    },
    {
        "id": "tft",
        "name": "TFT display",
        "category": "Display",
        "model": "Adafruit_ILI9341 driver configured; panel unverified",
        "protocol": "SPI",
        "kind": "tft",
        "pins": (
            ("CS", "TFT_CS_PIN", "Output", "3.3 V logic"),
            ("RST", "TFT_RST_PIN", "Output", "3.3 V logic"),
            ("DC", "TFT_DC_PIN", "Output", "3.3 V logic"),
            ("MOSI / SDA", "TFT_MOSI_PIN", "Output", "3.3 V logic"),
            ("SCK / SCL", "TFT_SCLK_PIN", "Clock output", "3.3 V logic"),
            ("MISO", "TFT_MISO_PIN", "Input", "3.3 V logic"),
            ("LED / BL", "TFT_BACKLIGHT_PIN", "Output", "Module voltage unconfirmed"),
        ),
    },
    {
        "id": "touchscreen",
        "name": "TFT touchscreen",
        "category": "Input",
        "model": "Controller and driver unconfirmed",
        "protocol": "SPI (CS only assigned)",
        "kind": "touchscreen",
        "pins": (("Touch CS", "TFT_TOUCH_CS_PIN", "Output", "3.3 V logic"),),
    },
    {
        "id": "esp32_cam",
        "name": "ESP32-CAM",
        "category": "Camera",
        "model": "Firmware source targets AI-Thinker; physical variant unverified",
        "protocol": "Wi-Fi",
        "kind": "camera",
        "pins": (),
    },
    {
        "id": "motor_driver",
        "name": "Motor driver",
        "category": "Actuator driver",
        "model": "L298N identified by the project owner; motor voltage, stall current, and wiring unverified",
        "protocol": "GPIO / PWM (not assigned)",
        "kind": "motor_driver",
        "pins": (
            ("IN1", "MOTOR_IN1_PIN", "Output", "3.3 V logic"),
            ("IN2", "MOTOR_IN2_PIN", "Output", "3.3 V logic"),
            ("IN3", "MOTOR_IN3_PIN", "Output", "3.3 V logic"),
            ("IN4", "MOTOR_IN4_PIN", "Output", "3.3 V logic"),
            ("Enable A", "MOTOR_ENABLE_A_PIN", "PWM output", "3.3 V logic"),
            ("Enable B", "MOTOR_ENABLE_B_PIN", "PWM output", "3.3 V logic"),
        ),
    },
    {
        "id": "dc_motors",
        "name": "Four geared DC motors",
        "category": "Actuator",
        "model": "Motor voltage, stall current, and wiring unknown",
        "protocol": "Motor-driver outputs (unverified)",
        "kind": "motors",
        "pins": (),
    },
)

_PIN_COMPONENT_ROLES = {
    "I2S_MIC_BCLK_PIN": ("inmp441", "bclk"),
    "I2S_SPK_BCLK_PIN": ("max98357a", "bclk"),
    "I2S_MIC_LRC_PIN": ("inmp441", "lrc"),
    "I2S_SPK_LRC_PIN": ("max98357a", "lrc"),
}
_ALLOWED_SHARED_COMPONENT_ROLES = {
    frozenset({("inmp441", "bclk"), ("max98357a", "bclk")}),
    frozenset({("inmp441", "lrc"), ("max98357a", "lrc")}),
}


def load_firmware_config(path: Path = FIRMWARE_CONFIG) -> dict[str, int]:
    text = path.read_text(encoding="utf-8")
    values: dict[str, int] = {}
    for line in text.splitlines():
        match = re.match(r"\s*#define\s+([A-Z0-9_]+)\s+(-?\d+)\s*(?://.*)?$", line)
        if match:
            values[match.group(1)] = int(match.group(2))
    for line in text.splitlines():
        match = re.match(r"\s*#define\s+([A-Z0-9_]+)\s+([A-Z][A-Z0-9_]*)\s*(?://.*)?$", line)
        if match and match.group(2) in values:
            values[match.group(1)] = values[match.group(2)]
    return values


def validate_gpio_configuration(
    values: dict[str, int] | None = None,
) -> dict[str, Any]:
    config = values if values is not None else load_firmware_config()
    errors: list[str] = []
    warnings: list[str] = []
    assigned: dict[int, list[str]] = {}
    for name, pin in config.items():
        if not name.endswith("_PIN") or name == "BOARD_RGB_LED_PIN" or pin < 0:
            continue
        if pin not in ESP32_S3_GPIO_NUMBERS:
            errors.append(f"{name} uses nonexistent ESP32-S3 GPIO{pin}.")
            continue
        if pin in ESP32_S3_RESERVED_PINS:
            errors.append(f"{name} uses reserved GPIO{pin} on the selected board profile.")
            continue
        assigned.setdefault(pin, []).append(name)
        if pin in ESP32_S3_STRAPPING_PINS:
            warnings.append(f"{name} uses strapping GPIO{pin}; verify boot-level requirements.")

    for pin, names in assigned.items():
        if len(names) < 2:
            continue
        if all(name in _PIN_COMPONENT_ROLES for name in names) and is_allowed_shared_pin_roles(
            [_PIN_COMPONENT_ROLES[name] for name in names]
        ):
            continue
        errors.append(f"GPIO{pin} is assigned more than once: {', '.join(names)}.")

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "available_gpio": sorted(ESP32_S3_VALID_PINS),
        "reserved_gpio": sorted(ESP32_S3_RESERVED_PINS),
        "strapping_gpio": sorted(ESP32_S3_STRAPPING_PINS),
    }


def is_allowed_shared_pin_roles(roles: list[tuple[str, str]]) -> bool:
    if len(roles) != 2:
        return False
    normalized = []
    for component_id, pin_name in roles:
        pin_role = re.sub(r"[^a-z0-9]", "", pin_name.lower())
        if "bclk" in pin_role:
            pin_role = "bclk"
        elif "lrc" in pin_role or pin_role == "ws":
            pin_role = "lrc"
        normalized.append((component_id, pin_role))
    return frozenset(normalized) in _ALLOWED_SHARED_COMPONENT_ROLES


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _integer(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return int(value)
    return 0


def _pin_values(spec: dict[str, Any], config: dict[str, int]) -> dict[str, int | None]:
    return {
        signal: config.get(macro, -1)
        for signal, macro, _direction, _voltage in spec["pins"]
    }


def default_hardware_components() -> list[dict[str, Any]]:
    config = load_firmware_config()
    return [
        {
            "id": spec["id"],
            "name": spec["name"],
            "category": spec["category"],
            "model": spec["model"],
            "controller": "ESP32-S3" if spec["kind"] not in {"camera"} else "ESP32-CAM",
            "pins": _pin_values(spec, config),
            "protocol": spec["protocol"],
            "enabled": True,
            "status": "Not physically tested",
            "last_reading": None,
            "error_detail": None,
            "driver_version": "1.1.0-s3",
            "parameters": {},
        }
        for spec in _COMPONENTS
    ]


def _platformio_settings() -> dict[str, str | None]:
    text = PLATFORMIO_CONFIG.read_text(encoding="utf-8")
    board_match = re.search(r"(?m)^\s*board\s*=\s*([^\s#]+)", text)
    partition_match = re.search(r"(?m)^\s*board_build\.partitions\s*=\s*([^\s#]+)", text)
    return {
        "board_id": board_match.group(1) if board_match else None,
        "partition_file": partition_match.group(1) if partition_match else None,
    }


def _camera_build_enabled() -> bool:
    text = CAMERA_FIRMWARE.read_text(encoding="utf-8")
    match = re.search(r"(?m)^\s*#define\s+CAMERA_ENABLED_BUILD\s+(true|false)\b", text)
    return bool(match and match.group(1) == "true")


def _component_status(
    kind: str,
    config: dict[str, int],
    telemetry: dict[str, Any],
    controller_connected: bool,
) -> tuple[str, str, str | None]:
    if kind == "controller":
        if controller_connected:
            return (
                "Connected and verified",
                "Firmware telemetry has reached the backend; the physical module marking is not verified.",
                telemetry.get("firmware_version"),
            )
        return "Disconnected", "No current ESP32-S3 firmware telemetry is available.", None

    if kind == "camera":
        if not _camera_build_enabled():
            return "Unavailable", "Camera firmware is disabled; the installed ESP32-CAM variant is unconfirmed.", None
        return "Not physically tested", "Camera firmware is enabled, but no verified camera telemetry is available.", None

    if kind == "touchscreen":
        if not config.get("TFT_HAS_TOUCH", 0):
            return "Unavailable", "Touch support is disabled and no touch controller or IRQ pin is configured.", None
        if not controller_connected:
            return "Disconnected", "The controller is not reporting live telemetry.", None
        return "Not physically tested", "Touch driver initialization and panel response are not verified.", None

    if kind == "motor_driver":
        return (
            "Configuration required",
            "L298N identified by the project owner; GPIO assignments, motor stall current, and power design still require verification.",
            None,
        )

    if kind == "motors":
        return (
            "Configuration required",
            "Motor voltage, combined stall current, wiring, and compatibility with the L298N have not been verified.",
            None,
        )

    if kind == "servo":
        if not config.get("SERVO_MODEL_CONFIRMED", 0) or not config.get("SERVO_POWER_CONFIRMED", 0):
            return "Configuration required", "Servo model and external power must be confirmed before use.", None
        if not controller_connected:
            return "Disconnected", "No current controller telemetry is available.", None
        return (
            "Not physically tested",
            "Servo activation is command-only; no position feedback or physical test is available.",
            None,
        )

    if not controller_connected:
        return "Disconnected", "No current controller telemetry is available.", None

    if kind == "setup_button":
        return "Not physically tested", "Uses the onboard BOOT button on strapping GPIO0. Press/release after firmware startup; holding it during reset enters ROM download mode.", None

    if kind == "microphone":
        error = _integer(telemetry.get("i2s_initialization_error_code", 0))
        if error:
            return "Error", f"I2S initialization reported error code {error}.", None
        if telemetry.get("microphone_configured"):
            note = "I2S RX initialized; acoustic path and simultaneous full-duplex operation are not physically tested."
            if telemetry.get("microphone_signal_detected"):
                note += " Signal energy was observed, but this is not a controlled microphone test."
            return "Not physically tested", note, None
        return "Configuration required", "I2S microphone channel is not initialized.", None

    if kind == "speaker":
        error = _integer(telemetry.get("i2s_initialization_error_code", 0))
        if error:
            return "Error", f"I2S initialization reported error code {error}.", None
        if telemetry.get("speaker_configured"):
            return "Not physically tested", "I2S TX initialized; amplifier power, speaker wiring, and audible output are unverified.", None
        return "Configuration required", "I2S speaker channel is not initialized.", None

    if kind == "dht":
        temperature = _number(telemetry.get("temperature_c"))
        humidity = _number(telemetry.get("humidity_percent"))
        valid = (
            telemetry.get("dht_reading_valid") is True
            and temperature is not None
            and 0 <= temperature <= 50
            and humidity is not None
            and 0 <= humidity <= 100
        )
        if valid:
            return "Connected and verified", "Valid DHT11 temperature and humidity samples are reported by firmware.", f"{temperature:g} °C, {humidity:g}% RH"
        if telemetry.get("sensor_sampled"):
            return "Error", "Firmware sampled the DHT11 but did not report a valid reading.", None
        return "Not physically tested", "GPIO and driver are configured; no valid physical sample has been reported.", None

    if kind == "ultrasonic":
        distance = _number(telemetry.get("distance_cm"))
        if (
            telemetry.get("ultrasonic_reading_valid") is True
            and distance is not None
            and 2 <= distance <= 400
        ):
            return "Connected and verified", "A valid HC-SR04 echo measurement is reported by firmware.", f"{distance:g} cm"
        if telemetry.get("sensor_sampled"):
            return "Not physically tested", "No valid echo in the supported 2–400 cm range; sensor, divider, target, and wiring need a physical check.", None
        return "Not physically tested", "GPIO is configured; no physical echo sample has been reported.", None

    if kind in {"ir_left", "ir_right"}:
        sensor_type = config.get("IR_SENSOR_TYPE", 0)
        level_name = "IR_LEFT_ACTIVE_LEVEL" if kind == "ir_left" else "IR_RIGHT_ACTIVE_LEVEL"
        raw_name = "left_ir" if kind == "ir_left" else "right_ir"
        raw = telemetry.get(raw_name)
        if sensor_type == 0 or config.get(level_name, -1) not in {0, 1}:
            return (
                "Configuration required",
                "Raw GPIO level is available, but module type, voltage compatibility, active polarity, and mounting are unconfirmed.",
                f"raw={raw}" if raw in (0, 1) else None,
            )
        if raw in (0, 1):
            return "Connected and verified", "A digital sample is available with a configured type and active level; physical calibration remains recommended.", f"raw={raw}"
        return "Not physically tested", "IR input is configured but no sample is available.", None

    if kind in {"tft", "oled"}:
        selected = config.get("DISPLAY_TYPE", 0)
        target_type = config.get("DISPLAY_TYPE_TFT" if kind == "tft" else "DISPLAY_TYPE_OLED", -1)
        if selected != target_type:
            return "Unavailable", "This display is not selected by the current firmware build.", None
        if kind == "oled" and config.get("OLED_CONTROLLER_UNKNOWN", 1):
            return "Configuration required", "I2C pins are assigned, but the OLED controller is unknown.", None
        if telemetry.get("display_driver_ready"):
            return "Not physically tested", "Driver initialization completed; there is no display-panel acknowledgement or visual test result.", None
        if telemetry.get("display_initialization_attempted"):
            return "Error", "Firmware did not initialize the selected display driver.", None
        return "Not physically tested", "No display initialization result has been reported.", None

    return "Unavailable", "No firmware status interface is defined for this component.", None


def build_hardware_status(
    telemetry: dict[str, Any] | None = None,
    controller_connected: bool = False,
) -> dict[str, Any]:
    config = load_firmware_config()
    live = telemetry or {}
    validation = validate_gpio_configuration(config)
    components: list[dict[str, Any]] = []
    for spec in _COMPONENTS:
        status, detail, reading = _component_status(
            spec["kind"], config, live, controller_connected
        )
        components.append(
            {
                "id": spec["id"],
                "name": spec["name"],
                "category": spec["category"],
                "model": spec["model"],
                "protocol": spec["protocol"],
                "status": status,
                "detail": detail,
                "last_reading": reading,
                "pins": _pin_values(spec, config),
            }
        )

    assignments: list[dict[str, Any]] = []
    for spec in _COMPONENTS:
        for signal, macro, direction, voltage in spec["pins"]:
            pin = config.get(macro, -1)
            assignments.append(
                {
                    "component": spec["name"],
                    "signal": signal,
                    "macro": macro,
                    "gpio": pin if pin >= 0 else None,
                    "direction": direction,
                    "logic_voltage": voltage,
                    "shared": macro in {"I2S_MIC_BCLK_PIN", "I2S_SPK_BCLK_PIN", "I2S_MIC_LRC_PIN", "I2S_SPK_LRC_PIN"},
                    "assignment": "Configured" if pin >= 0 else "Unassigned",
                    "physical_status": "Not physically tested",
                }
            )

    unassigned = [
        name
        for name, pin in sorted(config.items())
        if name.endswith("_PIN") and pin < 0
    ]
    profile = _platformio_settings()
    camera_enabled = _camera_build_enabled()
    return {
        "board": {
            "name": "ESP32-S3 N16R8 (requested board; physical marking unverified)",
            "firmware_variant_reported": live.get("board_variant"),
            "firmware_version_reported": live.get("firmware_version"),
            "controller_status": "Connected and verified" if controller_connected else "Disconnected",
            "platformio_board_id": profile["board_id"],
            "partition_file": profile["partition_file"],
            "memory_configuration_note": (
                "The installed target metadata selects 16 MB Quad/QIO flash and 8 MB Octal/OPI PSRAM "
                "(qio_opi, flash mode qio, PSRAM type opi); the physical module marking is unverified."
            ),
            "physical_board_verified": False,
        },
        "components": components,
        "gpio_assignments": assignments,
        "unassigned_gpio_macros": unassigned,
        "validation": validation,
        "buses": [
            {
                "name": "I2S",
                "pins": {"BCLK": config.get("I2S_MIC_BCLK_PIN"), "WS/LRC": config.get("I2S_MIC_LRC_PIN")},
                "consumers": ["INMP441 RX", "MAX98357A TX"],
                "shared_clocking": True,
                "simultaneous_audio_verified": False,
                "detail": "Firmware creates paired TX/RX channels on common clocks; capture and playback are currently time-multiplexed.",
            },
            {
                "name": "SPI",
                "pins": {
                    "SCK": config.get("TFT_SCLK_PIN"),
                    "MOSI": config.get("TFT_MOSI_PIN"),
                    "MISO": config.get("TFT_MISO_PIN"),
                    "TFT_CS": config.get("TFT_CS_PIN"),
                    "Touch_CS": config.get("TFT_TOUCH_CS_PIN"),
                },
                "consumers": ["TFT driver", "Touch CS assigned; no touch driver"],
                "detail": "SPI.begin uses the configured TFT pins; panel/touch response is not physically verified.",
            },
            {
                "name": "I2C",
                "pins": {"SDA": config.get("OLED_SDA_PIN"), "SCL": config.get("OLED_SCL_PIN")},
                "consumers": ["OLED (inactive in current TFT build)"],
                "detail": "No I2C device scan or physical initialization test has been performed.",
            },
        ],
        "power_notes": [
            "Motor, logic, servo, amplifier, and camera supply specifications are not confirmed; battery chemistry, voltage, and capacity are unknown.",
            "All connected grounds need a common reference; do not route motor or speaker outputs into ESP32 GPIO or ground.",
            "HC-SR04 ECHO requires a verified level divider/translator before GPIO16; never connect its 5 V output directly.",
            "IR module outputs must be checked to remain within the ESP32-S3 3.3 V GPIO limit.",
        ],
        "camera_build_enabled": camera_enabled,
        "live_telemetry_received": controller_connected,
    }
