# GORKHE Rover — GPIO Configuration

## Source of truth

`firmware/s3/include/config.h` is the canonical ESP32-S3 GPIO map. The backend
reads its numeric `*_PIN` macros for `/api/hardware/status`; it does not copy
GPIO numbers into a second live configuration. The dashboard’s “saved inventory”
registry is legacy metadata and is deliberately not rewritten or treated as
firmware configuration. New registry defaults are generated from the firmware
header.

## Board and memory profile

| Setting | Configured value |
|---|---|
| PlatformIO board ID | `esp32-s3-devkitc1-n16r8` |
| Installed board definition name | ESP32-S3-DevKitC-1-N16R8V |
| Flash | 16 MB Quad/QIO; `flash_mode=qio` |
| PSRAM | 8 MB Octal/OPI; `psram_type=opi` |
| Memory type | `qio_opi` |
| Partitions | `default_16MB.csv` |
| Physical board identification | Not performed |

The installed target profile is not a physical inspection. Confirm the exact
module marking before changing flash/PSRAM settings.

## Configured/proposed GPIO table

These are firmware values supplied by the existing project/user plan. Every
physical connection remains **Not physically tested**.

| Peripheral | Signal | Macro | GPIO | Direction |
|---|---|---|---:|---|
| OLED (inactive) | SDA | `OLED_SDA_PIN` | 41 | Bidirectional |
| OLED (inactive) | SCL | `OLED_SCL_PIN` | 40 | Clock |
| TFT | CS | `TFT_CS_PIN` | 10 | Output |
| TFT | RST | `TFT_RST_PIN` | 8 | Output |
| TFT | DC | `TFT_DC_PIN` | 9 | Output |
| TFT | MOSI | `TFT_MOSI_PIN` | 11 | Output |
| TFT | SCK | `TFT_SCLK_PIN` | 12 | Clock |
| TFT | MISO | `TFT_MISO_PIN` | 13 | Input |
| TFT | Backlight | `TFT_BACKLIGHT_PIN` | 4 | Output |
| Touchscreen | CS only | `TFT_TOUCH_CS_PIN` | 14 | Output; driver disabled |
| DHT11 | DATA | `DHT_PIN` | 5 | Bidirectional |
| Servo | PWM signal | `SERVO_PIN` | 6 | Output; model/power gates are off |
| HC-SR04 | TRIG | `HCSR04_TRIG_PIN` | 15 | Output |
| HC-SR04 | ECHO | `HCSR04_ECHO_PIN` | 16 | Input through a divider |
| Left IR | OUT | `IR_LEFT_PIN` | 17 | Input |
| Right IR | OUT | `IR_RIGHT_PIN` | 18 | Input |
| INMP441 | BCLK | `I2S_MIC_BCLK_PIN` | 1 | Shared clock |
| INMP441 | WS | `I2S_MIC_LRC_PIN` | 2 | Shared clock |
| INMP441 | SD | `I2S_MIC_DIN_PIN` | 38 | Input |
| MAX98357A | BCLK | `I2S_SPK_BCLK_PIN` | 1 | Shared clock |
| MAX98357A | LRC | `I2S_SPK_LRC_PIN` | 2 | Shared clock |
| MAX98357A | DIN | `I2S_SPK_DOUT_PIN` | 7 | Output |
| Setup button | Signal | `SETUP_BUTTON_PIN` | 0 | Onboard BOOT button; input-pullup, active LOW; GPIO0 is a strapping pin |
| Motor driver | IN1/IN2/IN3/IN4 | `MOTOR_IN1_PIN` etc. | `-1` | Unassigned |
| Motor driver | Enable A/B | `MOTOR_ENABLE_A_PIN`, `MOTOR_ENABLE_B_PIN` | `-1` | Unassigned |

The firmware uses the board's onboard BOOT button on GPIO0. Press and release
it once after normal firmware startup to enter setup mode; press/release again
to exit. Do not hold BOOT while powering on or resetting, because GPIO0 is a
strapping pin and may select ROM download mode.

## ESP32-S3 pin constraints used by validation

| GPIO range / pins | Rule |
|---|---|
| 0–21, 26–48 | GPIO numbers exposed by the ESP32-S3 silicon |
| 22–25 | Do not exist |
| 19–20 | Reserved for USB functions in this board configuration |
| 26–37 | Conservatively reserved for flash/PSRAM on the selected memory profile |
| 48 | Reserved for the DevKitC-1 onboard RGB LED |
| 0, 3, 45, 46 | Strapping pins; validator warns if assigned |

The backend’s usable-pin set is derived from these board constraints and
rejects nonexistent, reserved, and duplicate signal pins. It allows exactly
the two intentional I2S shared-clock pairs (GPIO1 BCLK and GPIO2 WS/LRC).

## Peripheral state and controls

- TFT is selected by `DISPLAY_TYPE`; OLED is inactive. `OLED_CONTROLLER_UNKNOWN`
  is correctly set to `1`; the OLED controller is not assumed to be SSD1306
  until verified.
- `TFT_HAS_TOUCH=0`; GPIO14 is only a provisional touch-CS assignment. No touch
  IRQ is assigned and no touchscreen driver is present.
- IR sensor type is unknown (`IR_SENSOR_TYPE=0`); active levels are unknown
  (`IR_LEFT_ACTIVE_LEVEL=-1`, `IR_RIGHT_ACTIVE_LEVEL=-1`). Firmware reports
  raw digital levels only. Line-following behavior is not enabled.
- `MOTOR_*_PIN=-1`, `MOTOR_SPECS_CONFIRMED=0`, and
  `MOTOR_POWER_CONFIRMED=0`; motors cannot be enabled from the current map.
- `SERVO_MODEL_CONFIRMED=0` and `SERVO_POWER_CONFIRMED=0`. When later confirmed,
  the firmware attaches the servo only in response to an explicit command;
  startup and diagnostics do not command a position.
- Setup uses GPIO0 through the onboard BOOT button. GPIO0 is a strapping pin:
  use it only after normal startup and do not hold it during reset/power-on.
- `CAMERA_ENABLED_BUILD=false`; the source’s AI-Thinker pin map is a disabled
  target, not proof of the installed ESP32-CAM variant.

## Bus notes

| Bus | GPIOs | Current configuration |
|---|---|---|
| I2S | BCLK 1, WS/LRC 2 | RX/TX channel pair; mic SD 38, speaker DIN 7 |
| SPI | SCK 12, MISO 13, MOSI 11 | TFT CS 10; touch CS 14 has no driver |
| I2C | SDA 41, SCL 40 | OLED bus defined but inactive in the TFT build |

The I2S channels use matching shared clocks. The current speech flow pauses
microphone capture during speaker playback; simultaneous audio operation has
not been tested or claimed.
