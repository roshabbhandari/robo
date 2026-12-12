# GORKHE Rover — Missing and Incomplete Features

This list reflects source inspection, not old plans or placeholder labels.
When a related backend endpoint or configuration field exists, the distinction
between that partial capability and the missing end-to-end feature is stated.

## Planned only

| Feature | Evidence in source | What is not implemented |
|---|---|---|
| NTP synchronization monitoring and correction | `backend/app/time_service.py` reports synchronization as `not_checked` | The backend uses the system clock and configured timezone but does not measure, report, or correct host NTP synchronization. |
| Event-triggered automation and notification scheduling | Rules store trigger metadata in `backend/app/automation.py`; dashboard contains example templates | No background scheduler/event subscriber evaluates sensor, music, or network triggers. The `notify` action is only reached when a rule is manually executed. |
| Camera capture/stream | `firmware/cam/esp32cam/esp32cam.ino` has conditional pin definitions | Build is disabled. No frame capture, stream, transport, or camera telemetry path exists. |
| Wake-word activation | `wake_phrase`, `wake_word_engine`, and related settings in `backend/app/config.py` / `models.py` | No wake-word detector is used. S3 voice capture is energy/VAD-driven, not gated by “Hey Gorkhe.” |
| Mission planning and accurate rotation | Parser explicitly marks multi-step and rotation requests unsupported in `backend/app/intents.py` | No bounded mission execution, motor feedback/completion acknowledgement, IMU/encoder integration, or calibrated rotation. |

## Missing

| Feature | Source-level evidence | Needed before claiming it works |
|---|---|---|
| Full hardware/weather/time contextual assistant | Read-only AI tools can query backend weather/time and dashboard exposes both; NTP status remains unchecked and no forecast is displayed on firmware | Verify clock synchronization and weather freshness; only provide sourced, timestamped values and retain unavailable/stale states. |
| QR/NFC identity registration | No first-party QR/NFC implementation; `qrcode` is declared but unused | Build an explicit registration/verification flow. Do not infer identity from faces. |
| Configurable personality modes and opt-in roast/stop-roast controls | Generic `assistant_personality` string only; no mode/consent state or roast commands | Add controlled modes, opt-in, safe boundaries, and immediate disable flow. |
| Battery voltage/low-battery telemetry | `/api/diagnostics/configuration` reports battery monitoring disabled; no ADC path or sensor configuration | Requires confirmed voltage monitor/ADC wiring and battery electrical specs before software can report values. |
| XiaoZhi integration | No client, protocol, route, or firmware module found | Choose a supported integration protocol and implement/verify it. |
| Notification preferences and quiet hours | No settings model, scheduler, quiet-hour filter, or notification UI found | Add persistent settings and event scheduling; avoid interrupting active conversations. |

## Existing features that are incomplete, not wholly absent

| Capability | What exists | Why it is not end-to-end |
|---|---|---|
| Weather | Open-Meteo geocoding/current/daily fetch, TTL cache, retrieval timestamp/stale handling, persistent location, dashboard panel, and read-only AI tool | One live Kathmandu request succeeded; ongoing provider availability and live user dashboard workflows are not verified. Free access is subject to non-commercial terms, limits, and attribution. |
| Date/time | ZoneInfo clock endpoint, time/date intents, dashboard clock, and read-only AI tool | Host NTP synchronization is explicitly `not_checked`; time correctness depends on the system clock. |
| AI text answers | AgentRouter client and `/api/ai/chat` | No dashboard chat input; latest real requests returned HTTP 401; no successful live provider result. |
| AI vision | Gated manual-image endpoint | No successful image-capability verification; no camera capture-to-backend route or UI. |
| Voice conversation | Firmware capture, STT code, local supported-intent dispatch, read-only AI tools, TTS, PCM playback code, and lifecycle status broadcasts | Mock tests only; AgentRouter, actual STT/TTS, and physical audio unverified. Local actions remain subject to existing safety gates. |
| People and voice matching | Profile/consent, sample API, delete, approximate descriptor | UI does not wire the enrollment button; descriptor is not a validated speaker-ID model; no QR/NFC; saved preferences do not reach AI context. |
| Automation | CRUD, conditions, manual execute/history; single Automation Studio form/list | No automatic trigger evaluation; several actions are no-op/log-only. |
| Firmware updates | Backend validates/stages; S3 has a local OTA handler | They are separate paths; staging does not transfer/install the image and the browser has no device OTA flow. |
| Backup/restore | Backend ZIP and category restore endpoints | Dashboard only creates a backup and does not download it or restore it. Main memory DB is archived but not restored by the corresponding method. |
| Diagnostics/log display | Diagnostics/status and `/api/logs` backend routes | Dashboard does not call `/api/logs`, and its snapshot renderer expects `logs` absent from the returned snapshot. |
| Face/display settings | Browser and backend settings plus firmware renderers | No backend-to-firmware settings/expression command bridge; backend and firmware animation states can diverge. |
| Motor movement | Parser, validation, queue, and generic firmware direction/PWM code | Motor pins are `-1`, driver unknown, and power confirmation false; no physical movement or autonomous navigation is available. |
| IR behavior | Raw left/right digital samples | Sensor type/voltage/polarity/mounting not confirmed; no line-following or calibrated obstacle behavior. |

## UI-only or misleadingly labeled areas

- **Software Updates:** `/api/cc/software-info` reports version/compatibility
  metadata; there is no software update mechanism.
- **Camera Configuration:** static panel; it does not configure or stream the
  ESP32-CAM.
- **Sensor Calibration and Motor Configuration:** explanatory placeholders,
  not calibration or configuration workflows.
- **Backup & Restore:** create button only; no archive download or restore
  action.
- **People voice enrollment:** visible button with no event handler.

## Most consequential integration blockers

1. AgentRouter runtime access is unverified after HTTP 401; dashboard AI
   configuration does not modify runtime settings.
2. No confirmed motor driver, motor GPIO, or battery/power specifications means
   the rover cannot safely move.
3. There is no physical test evidence for any listed sensor, display, camera,
   microphone, amplifier, speaker, or servo.
4. Voice uses the deterministic parser for supported commands, but physical
   audio and cloud conversation are unverified and ordinary conversation
   still depends on AgentRouter.
5. Automation triggers and key actions are not connected to real services.
6. Camera capture is disabled; weather has only one successful live-provider
   check, and host-clock synchronization is unknown.
7. Several dashboard panels remain disconnected or placeholders despite
   weather/time and memory integration.
8. `/api/backup/export` serializes the settings model; sanitize secret fields
   before exposing this endpoint.

## Not treated as implemented

No old prompt, project catalog, section title, config constant, enum value,
placeholder card, disabled code branch, or successful compile was counted as a
working feature without corresponding runtime wiring or tests.
