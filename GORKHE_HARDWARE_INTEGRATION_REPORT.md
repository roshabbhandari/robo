# GORKHE Rover — Hardware Integration Report

## Result

The firmware pin map, backend status API, dashboard, and documentation now use
the same firmware header as the GPIO source of truth. This is a software
configuration audit, not a physical wiring verification. No physical component
was tested or marked connected.

## Hardware inventory and connection confidence

- **15 inventory entries** are represented: ESP32-S3 controller; optional
  setup button; INMP441; MAX98357A; servo; HC-SR04; left/right IR sensors;
  DHT11; OLED; TFT; touchscreen; ESP32-CAM; motor driver; and an aggregate
  entry for the four DC motors.
- **Physically confirmed components/connections: 0.**
- **Previously assigned/proposed GPIO values:** 23 configured signal macros
  across 21 distinct GPIOs. GPIO1 and GPIO2 each intentionally serve both
  I2S devices as shared clocks.
- Motor-driver pins remain `-1`. Setup mode now uses the onboard BOOT button
  on GPIO0 with a single press/release; GPIO0 is a strapping pin, so it must
  not be held during reset/power-on.
- IR sensor type, active polarity, voltage compatibility, and mounting remain
  unknown. No line-following behavior is enabled.
- TFT is selected in firmware. OLED pins are assigned but OLED controller is
  unknown and the OLED driver is inactive. Touch CS is assigned; no touch
  driver or IRQ is configured.
- The ESP32-CAM source targets an AI-Thinker pin map but is disabled; the
  physical variant is not identified.

## Controller profile and pin validation

PlatformIO uses board ID `esp32-s3-devkitc1-n16r8`. The installed board
definition identifies itself as ESP32-S3-DevKitC-1-N16R8V with 16 MB Quad/QIO
flash, 8 MB Octal/OPI PSRAM, `qio_opi`, and `default_16MB.csv`. Firmware reports
`ESP32-S3-N16R8`; the physical board marking was not inspected. Confirm the
actual module before changing memory/board settings.

GPIO validation passes for the current firmware map. It rejects nonexistent
GPIO22–25, reserves GPIO19/20, GPIO26–37, and GPIO48 for this target, and warns
on strapping pins. There are no accidental conflicts; GPIO1/2 sharing is
explicitly allowed only for the paired I2S clocks.

## Software integration changes

- Added `GET /api/hardware/status`; it reads `firmware/s3/include/config.h`
  and reports live controller telemetry, device initialization/readings, GPIO
  validation, buses, and power caveats.
- Hardware component and pin views in the dashboard now use that API. Status
  does not infer a physical connection from assigned GPIOs. The legacy saved
  `hardware_config.json` registry was preserved; new defaults are generated
  from the firmware header.
- Text assistant hardware queries and text/voice model context use the same
  current status evidence.
- The backend persists a requested default PWM percentage and exposes it
  through the dashboard and bounded voice/text intent parser. It is not
  measured speed and does not enable movement while motor configuration is
  disabled.
- Supported voice transcripts now use the validated local command route;
  ordinary conversation still depends on the configured AI provider. Temporary
  voice lifecycle states are broadcast to the dashboard and do not claim
  physical speaker playback.
- Sensor sampling moved to a separate two-second task so the HC-SR04 timeout
  and DHT read do not block the controller network/safety task. HC-SR04 readings
  are accepted only in the 2–400 cm range.
- Servo attach/positioning is now command-only after existing model and power
  confirmation gates; startup no longer attaches or centers it.
- I2S initialization checks shared BCLK/WS pins and reports driver init errors.
  The software still time-multiplexes microphone capture and speaker playback;
  physical or simultaneous full-duplex operation is not verified.
- Removed hardcoded display claims that Wi-Fi/audio were always connected.
- Expanded the setup portal with live DHT/ultrasonic/IR status, saved
  network settings, and a short-lived authenticated OTA upload form. OTA
  validates the ESP image header and minimum size, aborts failed writes, and
  relies on the ESP Update library for final image/partition validation.
  The portal was compiled but not exercised on physical hardware.

## Verification actually performed

| Test | Result |
|---|---|
| Complete backend suite (project import path set) | 98 passed; 12 dependency deprecation warnings |
| Dashboard JavaScript syntax and duplicate HTML ID check | Passed |
| PlatformIO ESP32-S3 build (`pio run -e esp32s3`) | Passed; 49,688 bytes RAM and 1,222,679 bytes of 6,553,600-byte application space |
| GPIO collision validation | Passed; only declared I2S shared clocks duplicate |
| Saved hardware-registry preservation test | Passed |
| Live Open-Meteo request via backend weather service | Passed for Kathmandu; current human-readable conditions and 7-day forecast returned, `stale=false`; attribution metadata included |
| I2C/SPI/I2S physical initialization, backend-to-board telemetry, and sensor values | Not tested; no hardware attached |
| Setup AP, onboard BOOT single-click, browser OTA upload, and post-update boot | Not tested on a physical board |
| Camera, motor driver, motors, servo, screens, touch, mic, amplifier/speaker | Not physically tested |

Firmware build emitted existing ESP32Servo MCPWM and ArduinoJson deprecation
warnings, but completed successfully. A compile does not prove a display,
sensor, audio module, or motor is connected.

## Conflicts and unresolved electrical questions

- **GPIO conflicts:** none in the current software map; I2S GPIO1/2 are
  intentional shared clocks.
- **Board identification:** PlatformIO profile is N16R8V while firmware reports
  N16R8 and the physical label was not checked. Do not alter the flash/PSRAM
  profile until visually verified.
- **Motor driver:** model, outputs, logic thresholds, current limits, and
  cooling unknown. Earlier project notes mention L298N, but this was not
  independently verified and is not assumed here.
- **Motors:** rated voltage and stall current unknown; combined load not
  validated.
- **Power:** battery type/count/voltage/capacity, regulator ratings, servo
  supply, amplifier supply, camera supply, wire/fuse ratings, and current budget
  are unknown.
- **HC-SR04:** user-proposed 1.2 kΩ / 2 kΩ divider is about 3.125 V from a
  nominal 5 V ECHO; tolerances and maximum supply require measurement before
  connecting GPIO16.
- **IR:** module type, output voltage, active level, and physical orientation
  unknown.
- **Displays/audio:** module variants and electrical ratings unknown; I2C,
  SPI, I2S, and visible/audible functionality need physical testing.

## Physical tests still required

Follow the ordered checks in
[`GORKHE_HARDWARE_VALIDATION_CHECKLIST.md`](./GORKHE_HARDWARE_VALIDATION_CHECKLIST.md):

1. Verify the ESP32-S3 board/module marking and target memory profile.
2. Identify all modules and verify power rails, common ground, and GPIO logic
   levels with power off/on as appropriate.
3. Measure the HC-SR04 ECHO divider before connecting GPIO16.
4. Observe valid DHT11/HC-SR04 samples and raw IR levels via the dashboard.
5. Test TFT and, separately, identified OLED/touch hardware.
6. Test microphone capture and speaker output separately; do not claim
   simultaneous full duplex.
7. Verify the onboard BOOT-button setup behavior after normal startup. Avoid
   holding BOOT during reset/power-on because GPIO0 selects boot mode.
8. Identify camera variant and motor driver/motor electrical data before
   enabling either.
9. Only after servo power/model confirmation, issue an explicit servo command.
   Only after motor-driver/current/power checks, test motors with wheels lifted
   and an accessible emergency stop.
