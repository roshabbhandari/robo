# GORKHE Rover — Flash Readiness Report

## Configured target (not physical board verification)

- PlatformIO environment: `esp32s3`; board profile:
  `esp32-s3-devkitc1-n16r8`.
- Project configuration targets 16 MB flash and 8 MB PSRAM. This is profile
  configuration, not proof of the physical board marking. The earlier board
  metadata reports an N16R8V variant; visually verify the installed module
  before flashing.
- Motor GPIOs remain unassigned (`-1`), ESP32-CAM build remains disabled, and
  no startup motor/servo motion is enabled.

## Current firmware build (2026-12-01)

- PlatformIO build completed successfully in this verification run.
- Reported application use: 1,222,679 bytes of 6,553,600 bytes; RAM use:
  49,688 bytes.
- The setup portal now has live status, authenticated Wi-Fi configuration,
  and a browser OTA upload UI. Uploads require the short-lived setup token,
  check the ESP image magic and minimum size, and rely on the ESP Update API
  for partition/image validation. This was compile-tested, not tested on a board.
- No firmware was flashed or physically tested in this session.
- A successful compile does not prove a flash operation, device boot, GPIO
  wiring, sensors, displays, audio, servo, or motor function.

## Software verification

- Latest complete backend suite: 98 passed, 12 dependency deprecation
  warnings.
- Dashboard `node --check` and HTML duplicate-ID validation passed.
- GPIO collision validation passed in the prior hardware audit; GPIO1/2
  intentional I2S clock sharing is the only allowed duplicate.

## Physical readiness conditions

Do not flash to a board until its markings and target profile are confirmed.
Do not enable motors until driver identity, motor ratings, GPIO mapping, power
budget, common ground, and physical emergency-stop behavior are checked. Do
not claim camera, microphone, amplifier, speaker, sensors, OLED/TFT, touch, or
servo operation without tests on the actual installed modules.

Use the project firmware command after verifying the board and serial port:

```powershell
pio run -e esp32s3
pio run -e esp32s3 -t upload --upload-port COMx
```

Replace `COMx` only with the verified serial port. A build command does not
upload firmware; the upload command is a separate, physical action.
