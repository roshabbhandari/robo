# Hardware Configuration Checklist

The canonical GPIO map is `firmware/s3/include/config.h`. All assignments are
configured/proposed; physical wiring has not been verified. See
`GORKHE_HARDWARE_VALIDATION_CHECKLIST.md` for the detailed bring-up sequence.

## Controller and GPIO

- [ ] Confirm the ESP32-S3 board/module marking and N16R8V target profile.
- [x] Firmware pin validator rejects nonexistent GPIO22–25 and reserved pins.
- [x] Current pin map has no accidental collisions; GPIO1/2 are intentionally
      shared I2S clocks.
- [ ] Verify all physical wiring and signal voltages before applying power.
- [ ] Test setup mode with a single press/release of the onboard BOOT button
      after startup. Do not hold it while powering on or resetting.

## Sensors, displays, and audio

- [ ] Verify DHT11 module/pull-up and confirm live readings.
- [ ] Verify HC-SR04 module and GPIO16 divider voltage; confirm live range.
- [ ] Identify both IR sensor types, output voltage, active polarity, and
      mounting; calibrate from observed raw values.
- [ ] Identify OLED controller before selecting its driver. TFT is currently
      selected; verify the panel and touchscreen separately.
- [ ] Verify INMP441/MAX98357A pinout and supply; test microphone and speaker
      separately. Simultaneous full duplex is not verified.

## Actuators, camera, and power

- [ ] Identify motor-driver model, output terminals, logic limits, current and
      thermal ratings. No motor GPIO is assigned.
- [ ] Verify all four motor voltages/stall currents and combined supply load.
- [ ] Identify servo model and external supply. Confirmation flags are off;
      startup does not move the servo.
- [ ] Identify the ESP32-CAM variant before enabling its disabled firmware.
- [ ] Confirm battery chemistry, voltage, capacity, regulator ratings, wiring,
      grounds, and protection from actual hardware documentation/measurements.

## Current validation

- Backend CI: 124 tests passed, 1 skipped.
- Dashboard JavaScript syntax check: passed.
- ESP32-S3 PlatformIO build: passed in CI; see the latest run link in README.
- Physical hardware tests: not performed.
