# GORKHE Rover — Hardware Validation Checklist

## Software-level checks completed

| Check | Result | Scope |
|---|---|---|
| ESP32-S3 GPIO number validation | Passed | Rejects nonexistent GPIO22–25; reserves configured USB/memory/board LED pins |
| Firmware pin collision validation | Passed | No accidental duplicates; shared I2S GPIO1/2 accepted intentionally |
| Saved hardware registry preservation | Passed | Existing `hardware_config.json` is not overwritten during initialization |
| Complete backend suite | Passed | 60 tests, including live status, sensor validity, GPIO checks, assistant/automation context, and registry preservation |
| Dashboard JavaScript syntax | Passed | `node --check dashboard\app.js` |
| ESP32-S3 firmware compilation | Passed | PlatformIO `esp32s3`; 49,664 bytes RAM and 1,213,119 bytes of 6,553,600-byte application space |
| I2C / SPI / I2S physical initialization | Not tested | No attached board/modules available to inspect |
| Physical sensors, displays, camera, motors, servo, audio | Not tested | No physical tests were performed |

An application compile confirms source/build compatibility only. It does not
prove that any device is wired or functioning.

## Before applying power

- [ ] Read and photograph the exact ESP32-S3 module and DevKit board markings.
- [ ] Confirm the physical board matches the PlatformIO N16R8V target profile,
      16 MB Quad/QIO flash, and 8 MB Octal/OPI PSRAM settings.
- [ ] Identify every installed module by part number/revision; do not assume
      camera, display, IR, amplifier, or motor-driver variants.
- [ ] Keep all motor GPIOs unassigned and motor power disconnected until the
      driver and motor ratings are known.
- [ ] Keep servo confirmation flags disabled until the servo model and supply
      are verified.
- [ ] Check the actual board pinout and ensure proposed wiring does not conflict
      with onboard functions or other connected devices.
- [ ] With supplies off, check polarity and shorts. Verify common-ground plan.
- [ ] Verify all ESP32-S3 input signals are <=3.3 V. Do not apply 5 V GPIO
      signals directly.
- [ ] Build and inspect the HC-SR04 divider; measure its output before
      connecting GPIO16.

## Bring-up, one module at a time

- [ ] Power the ESP32-S3 from a manufacturer-supported input. Confirm serial
      console and telemetry before attaching other loads.
- [ ] Verify DHT11 DATA pull-up/module voltage. Confirm repeated plausible
      readings via `/api/hardware/status`.
- [ ] Verify HC-SR04 TRIG/ECHO and divider with a known target in its usable
      range. Confirm timeout/out-of-range readings are not reported as valid.
- [ ] Identify IR type (reflective, obstacle, or other), mounting, output
      voltage, and polarity. Record both raw levels with and without a target
      or line, then set the type and active-level macros only after evidence.
      Do not enable line following unless reflective type and mounting support it.
- [ ] Verify TFT supply/logic compatibility and panel part number. Observe
      display initialization and perform a visible test; firmware init alone
      does not prove a panel is connected.
- [ ] Identify the OLED controller and address. The current build selects TFT;
      the OLED driver is not active. Perform an I2C scan/initialization only
      after identifying the device.
- [ ] Touch input remains unavailable until its controller, CS/IRQ wiring, and
      driver are identified. Do not invent an IRQ GPIO.
- [ ] Verify INMP441 and MAX98357A pinouts, shared I2S clock wiring, module
      supplies, and speaker impedance. Check mic capture and speaker output
      separately at a safe level. Current firmware time-multiplexes capture
      and playback; do not interpret this as full-duplex verification.
- [ ] After normal firmware startup, press and release the onboard BOOT button
      once; confirm the setup AP and portal start. Press/release again to exit.
      Do not hold BOOT while powering on or resetting: GPIO0 is a strapping pin
      and can select ROM download mode.
- [ ] With the correct board variant confirmed, unlock the local setup portal
      using the displayed/Serial approval code. Check DHT11 and sensor values
      against independent measurements; initialization alone is not proof.
- [ ] If using OTA, upload only a firmware `.bin` built for the confirmed board.
      Keep stable power throughout transfer/reboot and verify the reported
      firmware version afterward. Do not treat compilation as an OTA test.
      No firmware has been flashed to physical hardware in this session.
- [ ] Identify the ESP32-CAM variant before enabling its separate firmware.
      Check regulated supply and Wi-Fi stream only on that confirmed board.
- [ ] For servo testing, first confirm external power and model. Only then enable
      the confirmation macros and issue an explicit low-risk command; startup
      and diagnostics do not move it.
- [ ] For motor testing, identify the driver and output mapping; obtain motor
      stall currents and driver thermal/current limits; verify supply/fusing and
      common ground. With wheels lifted and an accessible stop, test one motor
      at a time at low duty, then verify direction and emergency stop.

## Runtime interpretation

- “Connected and verified” requires a valid device reading or controller
  telemetry, not a GPIO assignment.
- Microphone/speaker driver initialization is not acoustic verification.
- Display driver initialization is not a visible-panel test.
- Raw IR input is not a sensor classification or calibrated result.
- Motor-driver and motor status remains “Configuration required” until model,
  pins, and power/safety specifications are established.
- No sensor values should be fabricated when the controller, sensor, or provider
  is unavailable.
