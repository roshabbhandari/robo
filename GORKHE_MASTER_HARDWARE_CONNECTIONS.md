# GORKHE Rover — Master Hardware Connections

## Evidence and scope

This is the consolidated firmware connection plan, not proof of physical
wiring. Pin numbers below are read from
[`firmware/s3/include/config.h`](./firmware/s3/include/config.h). The user-supplied
connection plan and existing firmware assignments are **configured/proposed**;
none were physically verified during this audit. Do not treat a configured
GPIO or successful firmware build as evidence that a module is connected.

The dashboard inventories 15 entries: the controller, optional setup button,
audio devices, sensors, displays/touchscreen, ESP32-CAM, motor driver, and one
aggregate entry for the four DC motors. No component was physically verified.

## Controller and build profile

| Item | Inspected configuration | Verification |
|---|---|---|
| Requested board | ESP32-S3 N16R8 | Physical board marking not inspected |
| PlatformIO board ID | `esp32-s3-devkitc1-n16r8` | Configured target |
| Installed PlatformIO board profile name | ESP32-S3-DevKitC-1-N16R8V | Profile says 16 MB Quad/QIO flash and 8 MB Octal/OPI PSRAM |
| Flash mode / PSRAM | `qio_opi`, flash mode `qio`, PSRAM type `opi` | Build metadata inspected; hardware not inspected |
| Partition table | `default_16MB.csv` | Configured in `firmware/s3/platformio.ini` |
| Firmware-reported variant | `ESP32-S3-N16R8` | A firmware string, not a physical identification |

The project’s board profile and the requested physical name differ by the
profile’s `V` suffix. Confirm the module/board marking before changing its
memory or board profile. No memory settings were changed.

## Connection map

All rows marked “proposed” need inspection against the installed module and
verification with power off before wiring. Signals entering ESP32-S3 GPIO must
be compatible with 3.3 V logic.

| Component | Component pin | ESP32-S3 / connection | Direction | Status / note |
|---|---|---:|---|---|
| INMP441 | VDD | 3.3 V | Power | Proposed; verify module pinout |
| INMP441 | GND | Common ground | Power | Proposed |
| INMP441 | SCK / BCLK | GPIO 1 | Clock output | Proposed; shared I2S clock |
| INMP441 | WS | GPIO 2 | Clock output | Proposed; shared I2S word-select |
| INMP441 | SD | GPIO 38 | Data input | Proposed |
| INMP441 | L/R | GND | Strap | Proposed; selects channel per module datasheet |
| MAX98357A | VIN | Regulated supply per module specification (often 5 V) | Power | Actual board rating/current unknown |
| MAX98357A | GND | Common ground | Power | Proposed |
| MAX98357A | BCLK | GPIO 1 | Clock output | Proposed; shared with microphone |
| MAX98357A | LRC | GPIO 2 | Clock output | Proposed; shared with microphone |
| MAX98357A | DIN | GPIO 7 | Data output | Proposed |
| MAX98357A | SPK+ / SPK- | Speaker + / - | Bridge output | Never connect either terminal to GND |
| MAX98357A | GAIN | Leave unconnected initially | — | As requested |
| Servo | Brown / black | Common ground | Power | Proposed |
| Servo | Red | External regulated 5 V sized for the actual servo | Power | Do not use ESP32 3.3 V |
| Servo | Orange / yellow | GPIO 6 | PWM output | Proposed; confirmation flags remain off |
| HC-SR04 | VCC | 5 V | Power | Verify installed module specification |
| HC-SR04 | GND | Common ground | Power | Proposed |
| HC-SR04 | TRIG | GPIO 15 | Output | Proposed |
| HC-SR04 | ECHO | GPIO 16 through level divider/translator | Input | Never connect 5 V ECHO directly |
| HC-SR04 divider | ECHO → 1.2 kΩ → GPIO16; GPIO16 → 2 kΩ → GND | As specified by user | — | Proposed values; measure resulting GPIO voltage |
| DHT11 | VCC | 3.3 V | Power | Proposed |
| DHT11 | DATA | GPIO 5 | Bidirectional | Proposed; check onboard pull-up |
| DHT11 | GND | Common ground | Power | Proposed |
| Left IR sensor | Signal | GPIO 17 | Input | Type, output level, polarity, and mounting unknown |
| Right IR sensor | Signal | GPIO 18 | Input | Type, output level, polarity, and mounting unknown |
| IR sensors | VCC / GND | Per actual module; common ground | Power | Do not assume a 5 V output is safe for GPIO |
| OLED | VCC / GND | 3.3 V / common ground | Power | Proposed; controller unknown; inactive in current build |
| OLED | SDA / SCL | GPIO 41 / GPIO 40 | I2C | Proposed; no device scan performed |
| TFT | CS / RST / DC | GPIO 10 / 8 / 9 | Output | Proposed |
| TFT | MOSI / SCK / MISO | GPIO 11 / 12 / 13 | SPI | Proposed |
| TFT | LED / BL | GPIO 4 | Output | Module voltage/current specification must be checked |
| TFT touch | CS | GPIO 14 | Output | Assigned, but touch driver is disabled |
| TFT touch | IRQ | Unassigned | — | No IRQ pin is invented |
| TFT | VCC / GND | Per actual module / common ground | Power | Module voltage unknown |
| ESP32-CAM | Power / ground | Regulated supply per exact board / common ground | Power | Board variant and current needs unverified |
| ESP32-CAM | Data | Wi-Fi to S3/backend | Network | No direct camera data wires planned |
| Four DC motors | Motor outputs | Through identified, rated motor driver | Power | Driver and output wiring unknown |
| Motor driver | GPIO control | All firmware motor pins are `-1` | — | No GPIO assignments made |
| Setup button | Onboard BOOT button, GPIO 0, `INPUT_PULLUP`, active LOW | Input | ESP32-S3 DevKitC-1 BOOT button; GPIO0 is a strapping pin |

After the firmware has booted, press and release the onboard BOOT button once
to enter setup mode; press and release it again to exit. The input is debounced
for 50 ms, so no five-second hold or external GPIO21 button is required. Do not
hold BOOT while powering on or resetting: GPIO0 is a strapping pin and that
can select the ROM download mode instead of starting the application. The setup
AP uses a fixed local-configured WPA2 password when configured, otherwise a
generated password; its approval code is always random. Its local page displays live
firmware/sensor status, network settings, and an authenticated OTA upload form.
Firmware configuration does not prove the physical button or OTA operation.
GPIO22 is not a valid ESP32-S3 GPIO.

## Shared buses and conflicts

- **I2S:** INMP441 and MAX98357A intentionally share GPIO 1 (BCLK) and GPIO 2
  (WS/LRC). Microphone data is GPIO 38; amplifier data is GPIO 7. Firmware
  creates paired TX/RX channels on common clocks and now rejects mismatched
  BCLK/WS assignments. Voice capture and speaker playback are time-multiplexed;
  simultaneous full-duplex audio has not been demonstrated.
- **SPI:** TFT uses GPIO 12/13/11 for SCK/MISO/MOSI, with CS GPIO 10. Touch CS
  GPIO 14 is reserved but has no touch driver.
- **I2C:** OLED SDA/SCL are GPIO 41/40, but the OLED driver is not selected in
  the current TFT build. No I2C scan or physical initialization test occurred.
- Firmware pin validation found no accidental collisions in the current map.
  The only duplicate GPIO values are the deliberate I2S clock pairs.
- GPIO22–25 do not exist on ESP32-S3. This target reserves GPIO19/20 for USB
  functions, GPIO26–37 for module flash/PSRAM, and GPIO48 for the DevKitC-1
  onboard RGB LED. GPIO0/3/45/46 are strapping pins and require boot-level
  review if assigned.
- Motor GPIOs remain `-1`; no motor-driver model is assumed.

## Current firmware and status interfaces

`GET /api/hardware/status` reports the canonical header’s pin assignments,
GPIO validation, component statuses, current sensor samples, and bus notes.
The dashboard uses this endpoint. Status is based on telemetry and initialization
results; a GPIO assignment alone never yields “Connected and verified.”
Natural-language hardware queries and text/voice assistant context use the same
status data.

Firmware now samples DHT11, HC-SR04, and raw IR inputs in a separate
two-second sensor task rather than blocking the controller network loop. HC-SR04
readings outside 2–400 cm or without an echo are not reported as valid. The
servo is attached only after an explicit servo command and only when its model
and power confirmation flags are enabled; it is not moved at startup.

## Missing physical information

Confirm the exact board/module marking; all sensor/display/audio module
variants; IR sensor type and mounting; motor-driver model and current/voltage
limits; motor voltage and stall current; servo specifications; camera variant;
all supply/regulator ratings; and battery chemistry, voltage, and capacity.
No battery configuration is assumed.

See [`GORKHE_GPIO_CONFIGURATION.md`](./GORKHE_GPIO_CONFIGURATION.md),
[`GORKHE_POWER_ARCHITECTURE.md`](./GORKHE_POWER_ARCHITECTURE.md), and
[`GORKHE_HARDWARE_VALIDATION_CHECKLIST.md`](./GORKHE_HARDWARE_VALIDATION_CHECKLIST.md)
for detailed pin validation, power constraints, and the required physical tests.
