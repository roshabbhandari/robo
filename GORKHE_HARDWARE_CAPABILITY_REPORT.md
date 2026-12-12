# GORKHE Rover — Hardware Capability Report

## Evidence boundary

This report distinguishes **source configuration**, **firmware telemetry**, and
**physical verification**. The project workspace contains no bench/robot test
evidence. A configured pin or successful compile is not proof of a connected
device. Physical module markings, wiring, electrical levels, and all sensor,
display, audio, actuator, camera, battery, and motor-driver behavior remain
unverified.

The firmware build target is `esp32-s3-devkitc1-n16r8` with
`default_16MB.csv`. Installed PlatformIO metadata previously inspected for
this target describes 16 MB Quad/QIO flash and 8 MB Octal/OPI PSRAM. That is
profile metadata, not visual confirmation of the physical board marking.

## Component inventory

| Component | Source-configured GPIO / connection | Driver or firmware implementation | Backend integration | Dashboard integration | Capability available in source | Physical verification / missing information |
|---|---|---|---|---|---|---|
| ESP32-S3 controller | No external signal GPIO in this row; Wi-Fi/HTTP to backend | `firmware/s3/src/main.cpp`; PlatformIO S3 environment | Heartbeat, telemetry, pending commands; `/api/status`, `/api/hardware/status` | Overview, controller state, hardware status | Telemetry and command polling code; watchdog behavior | Controller telemetry is not physical proof of exact module marking. Confirm N16R8 marking and target before flashing. |
| Setup button | Onboard BOOT button, GPIO0 input pull-up, active LOW; one press/release | `SetupPortalManager::begin/pollButton` configures and debounces the pin | No FastAPI action; enters/exits local setup AP | Network page links to portal | A single press/release after startup toggles setup mode; no external button wiring is required | GPIO0 is a strapping pin: holding BOOT during reset can enter ROM download mode. Physical behavior still needs confirmation on the board. |
| INMP441 microphone | GPIO1 BCLK, GPIO2 WS/LRC, GPIO38 SD | ESP-IDF I2S standard RX in `speaker_playback.h`; energy VAD and bounded PCM capture | `/api/voice/audio`; voice status | Voice status only; no browser capture UI | Capture code and provider route exist; no wake-word gate | Module, 3.3 V supply/logic, L/R strap, audio quality, and capture are untested. |
| MAX98357A amplifier/speaker | GPIO1 BCLK, GPIO2 LRC, GPIO7 DIN; I2S clocks shared with mic | I2S TX and PCM stream writer in `speaker_playback.h` | `/api/music/stream.pcm`, `/api/voice/speech/{id}.pcm` | Online Music Center controls | PCM playback path exists; simultaneous input/output is not used as a verified capability | Amplifier, supply, speaker, output wiring, and audible result untested. Never ground `SPK+`/`SPK-`; verify module supply requirements. |
| Servo | GPIO6 PWM signal | `ESP32Servo`; attach/movement only after model and power flags | Queued servo commands | No functional servo page | Left/center/right positions are coded; no position feedback | Model, voltage/current, external 5 V regulator, linkage, and actual movement unconfirmed. Does not move at startup. |
| HC-SR04 | GPIO15 TRIG; GPIO16 ECHO | `pulseIn` with 30 ms timeout; filters outside 2–400 cm in sensor task | Distance telemetry, hardware status, sensor-query command | Overview and hardware status | Actual distance routine and invalid-reading path exist | Physical module and readings untested. ECHO must be level-shifted; proposed 1.2 kΩ series / 2 kΩ to ground is not electrically measured. |
| Left IR sensor | GPIO17 digital input | Raw `digitalRead` telemetry | Hardware status and IR sensor query | Hardware status only | Reports raw level | Reflective/obstacle/other type, voltage, mounting, active polarity, and calibration unknown. No line following. |
| Right IR sensor | GPIO18 digital input | Raw `digitalRead` telemetry | Hardware status and IR sensor query | Hardware status only | Reports raw level | Same unknowns as left sensor; no line-following or obstacle-control logic. |
| DHT11 | GPIO5 | Adafruit DHT library; sampled in separate task; values range-checked | Temperature/humidity telemetry, status and query | Overview and hardware status | Software reads and validates room temperature/humidity | Module variant, pull-up, wiring, and actual readings untested. |
| OLED | GPIO41 SDA, GPIO40 SCL | SSD1306/I2C branch exists in `robot_face.h` | Hardware status reflects selected display | Display setting UI, not synced to firmware | Conditional initialization/render implementation | Inactive because `DISPLAY_TYPE_TFT`; controller, address, bus scan, and physical response unverified. |
| TFT | GPIO10 CS, GPIO8 RST, GPIO9 DC, GPIO11 MOSI, GPIO12 SCK, GPIO13 MISO, GPIO4 backlight | User-reported 2.8-inch ILI9341 on SPI; configured 240 × 320 portrait | Driver readiness telemetry and hardware status | Face settings/preview are stored/displayed in backend/browser only | Firmware renders face, status, and music screens | User reports the panel displays, but color/full-screen fit needs visual confirmation after the ILI9341 firmware update. Module voltage and wiring are not independently verified. |
| Touchscreen | GPIO14 Touch CS; IRQ **unassigned** | No touch-controller driver; `TFT_HAS_TOUCH=0` | No touch telemetry/API | No touch page/control | Only a CS macro exists | Controller type, remaining bus behavior, IRQ requirement, and physical touch response unknown. No IRQ pin is invented. |
| ESP32-CAM | Wireless Wi-Fi plan; no direct S3 camera-data pins | `firmware/cam/esp32cam/esp32cam.ino` has conditional AI-Thinker pin map but `CAMERA_ENABLED_BUILD=false` | Camera status can be configured/unverified from settings; no frame API | Camera panel is static placeholder | No capture/stream in current build | Physical variant unknown; camera firmware disabled; no image transport or camera test. |
| Four DC motors | No assigned signal GPIO; all motor input/enable macros are `-1` | Direction/PWM functions exist but return to stopped state unless all pins and confirmation flags are set | Backend rejects movement unless motor telemetry says configured | Motor page explicitly says unassigned | No motor actuation is currently enabled | Driver identity, output wiring, motor voltage/stall current, and combined capacity unknown. Do not select a driver based on old notes. |
| Motor driver | `MOTOR_IN1..IN4` and `MOTOR_ENABLE_A/B` are all `-1` | Generic direction/PWM code only; no driver-specific implementation | `motor_configured` gate and hardware status | Static motor-configuration warning | No actual driver control available | Driver model, logic levels, motor voltage/current limits, thermal handling, and supply unknown. |
| Battery / power subsystem | No battery ADC or voltage-sensor GPIO | No battery-monitoring implementation | `/api/diagnostics/configuration` explicitly reports monitoring disabled | No battery card/status | No voltage, capacity, state-of-charge, or low-battery data | Chemistry, cell count, voltage, capacity, regulator outputs, current ratings, fuses, and wiring are unknown. No battery type is assumed. |

The hardware status registry reports 15 component rows (including the S3 board
and optional button) and treats the battery/power system as a separate
unmonitored subsystem. The canonical firmware map contains **23 configured
signal rows across 21 distinct GPIOs**; GPIO1 and GPIO2 each serve the intended
shared I2S clock pair. Six motor macros remain unassigned. The GPIO validator
reports no map collision for the current source configuration.

## Bus and signal integration

| Bus/interface | Current source configuration | Observed integration boundary |
|---|---|---|
| I2S | I2S0 master; shared BCLK GPIO1 and WS GPIO2; microphone DIN GPIO38; speaker DOUT GPIO7 | The firmware creates RX/TX channels and rejects mismatched shared clocks. Capture pauses while music/speaker streaming is active; simultaneous full-duplex audio is not verified. |
| SPI | TFT SCK12, MISO13, MOSI11, CS10; TFT DC9, reset8; touch CS14 | TFT driver uses this bus. Touch controller is absent from firmware. No physical SPI probe/initialization test was performed. |
| I2C | OLED SDA41, SCL40 | Only used in the inactive OLED build branch. No I2C scan or physical initialization test. |
| Sensor task | DHT, ultrasonic, and raw IR inputs sampled off the main controller loop | Sampling task is separate from network polling; no real hardware values were observed in this audit. |
| Motor safety | Motor output code shares a critical section and requires six nonnegative pins plus two confirmation flags | All motor pin macros and confirmation flags are currently disabled. Firmware build does not prove motor safety on a real driver. |

## Power and electrical facts still unknown

- Battery chemistry, cell count, voltage range, capacity, discharge capability,
  and protection are not specified.
- Motor-driver model/current/thermal limits and motor stall current are not
  specified. Motor power and logic supply must be validated independently.
- Servo requires an external regulated supply appropriate to its actual model;
  it must not be powered from ESP32 3.3 V.
- Camera and amplifier supply requirements depend on the actual board/module.
- ESP32 GPIO inputs must remain within their permitted logic range. HC-SR04
  ECHO and IR outputs must not be assumed safe at 5 V.
- All interconnected supplies need an intentional common-ground reference;
  high-current motor returns must not be routed through logic/sensor paths.

For detailed proposed wiring and a hands-on test sequence, see
`GORKHE_MASTER_HARDWARE_CONNECTIONS.md`,
`GORKHE_POWER_ARCHITECTURE.md`, and
`GORKHE_HARDWARE_VALIDATION_CHECKLIST.md`.

## What can be demonstrated in software today

- GPIO configuration/collision validation and telemetry-derived component
  state mapping have automated tests.
- Firmware contains DHT, ultrasonic, IR, I2S, servo, TFT, and setup-portal
  code. The current PlatformIO `esp32s3` build passed with 49,664 bytes RAM and
  1,213,119 bytes of 6,553,600-byte application space.
- Backend and dashboard can expose the live telemetry fields when a controller
  actually reports them.
- No sensor values, display acknowledgments, camera frames, audio output,
  servo positions, motor movement, battery state, or electrical readings were
  demonstrated on physical hardware.

## Physical validation sequence

1. Photograph/record controller and camera board markings; confirm actual
   module and target configuration before changing a board profile.
2. With power isolated, trace each proposed wire to the printed module label
   and confirm grounds and supply rails. Identify all module part numbers.
3. Measure logic outputs, especially HC-SR04 ECHO at GPIO16 and both IR outputs;
   verify safe ESP32 input levels before connecting.
4. Confirm DHT11 module pull-up arrangement, servo external supply, amplifier
   supply and speaker wiring, and common ground.
5. Identify motor driver and motor ratings. Do not assign motor GPIOs or enable
   motion until driver, current capacity, power, and emergency-stop behavior
   are confirmed.
6. With actuators disconnected or safely restrained, run sensor-specific
   readings and compare against known references. Record timestamps and
   initialization/errors rather than treating pin presence as success.
7. Test TFT and OLED separately; only enable the actual installed display
   branch. Test touch only after identifying its controller and interface.
8. Test microphone capture and speaker output separately at conservative
   volume. Do not claim simultaneous full-duplex until measured.
9. Verify camera variant, firmware, network transport, and image flow before
   enabling camera AI.
