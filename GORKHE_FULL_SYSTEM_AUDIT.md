# GORKHE Full System Audit — Historical Snapshot

> This document records an earlier development-stage audit. Its test counts,
> firmware result, and AgentRouter request result are historical and must not
> be treated as current verification. See the repository README and the latest
> GitHub Actions run for current software checks.

## Historical results (not current)

- Backend tests: 41 passed at the time of the original audit.
- Firmware build: SUCCESS in that earlier local build (15.1% RAM, 18.4% Flash).
- AI provider: one earlier real request through the legacy
  `https://agent-router.net/aggregate/openai/v1` endpoint returned a response.
- A later request against that legacy endpoint returned HTTP 401. Neither result
  verifies access through the current `https://co.agentrouter.org/v1` endpoint.

## Historical hardware observations

- GPIO config matched the connection document at the time.
- Firmware compiled.
- Physical sensors, displays, audio, camera, motors, servo, battery, Wi-Fi, and
  complete end-to-end behavior were not physically verified.

## Known outstanding items

- Motor driver identified by the project owner as L298N; exact module revision,
  motor voltage, combined stall current, wiring, and power design are unverified.
- Motor GPIO pins remain unassigned and motor control stays disabled.
- Servo model and power are unconfirmed.
- OLED controller is unconfirmed and OLED is inactive in the TFT firmware build.
- TFT driver is ILI9341 in the current firmware; display operation still needs
  physical confirmation.
- Camera firmware remains disabled; physical ESP32-CAM variant is unconfirmed.
- Microphone and speaker physical capture/playback remain unverified.
- AgentRouter current endpoint, credential, model catalog, and model availability
  still require authenticated verification.
- Vision remains gated until a real image-input request succeeds.
- Wake-word detection is not implemented; current voice activation uses energy
  based voice activity detection.

For the current CI test count, dashboard syntax, Python compile, and firmware
build status, check the latest workflow run linked from the repository Actions
tab. Successful CI does not prove physical hardware operation.
