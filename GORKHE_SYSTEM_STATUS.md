# GORKHE Rover — System Status

## Current software status

- Backend: **85 tests passed** in the latest complete run; 12 dependency
  deprecation warnings remain.
- Dashboard: `node --check dashboard\app.js` passed; HTML parser found no
  duplicate IDs.
- ESP32-S3: current PlatformIO build succeeded; no firmware source was
  changed in this update. Build success does not confirm the physical board or
  components.
- Live Open-Meteo request through the application service: **HTTP success** for
  Kathmandu; current conditions and a seven-day forecast were returned with a
  retrieval timestamp and `stale=false`.
- AgentRouter: account/model access remains **unverified**. The latest
  authenticated catalog request recorded for this project returned HTTP 401.
  `deepseek-v4-flash` is configured as the default model, not verified as
  accessible. Vision model `gpt-5.6-sol` remains gated.

## Implemented software paths

- Time/date API and local intents use the configured timezone
  (`Asia/Kathmandu` by default). Synchronization state is explicitly
  `not_checked`; the system does not claim NTP synchronization.
- Weather retrieval uses Open-Meteo, a persistent configurable location, a
  timestamped TTL cache, and explicitly labeled stale responses after refresh
  failures. The dashboard and read-only AI tool registry can request weather.
- AI tools are explicitly registered, read-only, and bounded. They expose
  local time, weather, hardware status, diagnostics, and music state; no
  model-generated motor/servo action tool is available.
- Voice transcripts matching supported deterministic intents are routed to
  the existing validated command endpoint without requiring cloud AI. Other
  conversation still requires AgentRouter. Temporary voice animation states
  are broadcast to the dashboard and yield to motor motion/emergency stop.
- Persistent conversation memory is disabled by default. Manual memory
  management requires enabling the preference; the dashboard offers consent,
  add/edit/delete, and import/export controls.
- Requested default PWM percentage can be configured and persisted. This is
  not measured motor speed and does not enable physical actuation.
- Automation Studio duplicate markup/handlers were removed; automatic event
  scheduling and several action handlers remain incomplete.

## Hardware and provider limits

- No physical sensor, audio, servo, camera, display, motor, power, or battery
  tests were performed. Firmware telemetry and configured pins are not proof
  of physical connection.
- Motor-driver identity, motor GPIO assignments, battery chemistry/voltage/
  capacity, and current budget remain unknown. Motion stays gated.
- The ESP32-CAM build remains disabled; actual camera variant is not confirmed.
- Live Open-Meteo access is verified for one Kathmandu request only. At the
  terms reviewed on 2026-12-01, the free API is non-commercial, capped below
  10,000 calls/day, 5,000/hour, and 600/minute, and weather data use requires
  Open-Meteo attribution under CC BY 4.0. These terms may change; this is not
  assumed to be permanently free or unlimited.
- No live AgentRouter response was verified; no voice/STT/TTS hardware path is
  claimed working end-to-end.

## Main remaining work

1. Verify the AgentRouter credential and selected model with a fresh
   authenticated catalog/chat request before enabling cloud-dependent claims.
2. Verify physical board markings, power rails, GPIO logic levels, and every
   connected module using the hardware checklist.
3. Identify the motor driver, motor ratings, battery, and wiring before
   assigning motor pins or enabling navigation.
4. Verify microphone, speaker, displays, sensors, servo, and camera on the
   actual hardware.
5. Add NTP synchronization monitoring, complete dashboard workflows, and
   implement event-triggered automation/notifications.

See the feature inventory, hardware integration report, voice system report,
AI capability report, animation report, memory report, and navigation report
for source-level details and test boundaries.

Provider documentation reviewed:

- [Open-Meteo Forecast API](https://open-meteo.com/en/docs)
- [Open-Meteo terms](https://open-meteo.com/en/terms)
- [Open-Meteo attribution/licence](https://open-meteo.com/en/licence)
