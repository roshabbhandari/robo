# GORKHE Rover — New Feature Recommendations

## Prioritization

The 20 proposals below are ranked by safety, immediate usefulness, feasibility,
and integration cost. **Priority 1** is the strongest next investment; **5** is
valuable but depends on unresolved hardware or is a longer-term enhancement.
“Software-only” means no additional component is required, not that it works
without internet, existing hardware, or configuration.

The recommendations intentionally target gaps from
`GORKHE_MASTER_FEATURE_INVENTORY.md`, not features already working end-to-end.
In particular, the source already has weather retrieval, memory storage,
automation CRUD, voice capture code, and a gated image API; the proposals below
complete their missing paths rather than creating duplicate services.

## A. Top 10 software-only features not yet implemented

| Rank | Feature | Benefit | Required hardware | Software requirements | Complexity | Priority | Dependencies |
|---:|---|---|---|---|---|---:|---|
| 1 | Bind dashboard AI settings to the live provider and add a safe connection test | Makes selected model/key actually affect runtime and reports authentication/model errors honestly | None | Unify persisted settings with the active provider client, protect secrets, and show sanitized `/v1/models`/chat test results | Medium | 1 | `Settings`, Control Center config, AgentRouter client |
| 2 | Verify and monitor host NTP synchronization | Prevents a timezone-correct but clock-wrong assistant from reporting false time | None | Read platform synchronization status, expose last successful sync/age, and report unsynchronized state without guessing | Medium | 1 | Existing time service, operating-system time service |
| 3 | Triggered automation scheduler | Runs validated saved rules on actual event/time triggers instead of manual-only execution | None | Bounded scheduler/event bus, trigger validation, idempotency, cooldowns, execution history, cancellation, and lifecycle handling | High | 1 | Automation CRUD/conditions; verified data sources |
| 4 | Notification center with quiet hours | Reports important failures/completions without interrupting conversations repeatedly | None | Persistent preferences, timezone-aware quiet hours, deduplication/rate limits, dashboard controls, and auditable event history | Medium | 2 | Scheduler/event bus; controller/service health events |
| 5 | Actionable diagnostics and event timeline | Makes connection, provider, sensor, and automation failures traceable in one place | None | Connect dashboard to `/api/logs`; add typed timestamped events, correlation IDs, bounded retention, and truthful state transitions | Medium | 2 | Existing status/diagnostic/log APIs |
| 6 | Complete backup download and database restore workflow | Makes backups usable and restores the data users expect, including the SQLite memory/command store | None | Add explicit archive download, restore preview/validation, safe atomic restoration, and end-to-end tests; never return unredacted secrets | Medium | 2 | Existing backup creation and restore endpoints |
| 7 | Consent-based person-scoped preferences | Lets explicitly introduced users manage preferences without guessing identity or sharing memories across people | None | Link manually registered profiles to consented preference records; enforce profile deletion and avoid face-based identity | Medium | 2 | People CRUD, memory controls, explicit identity verification |
| 8 | Provider/model capability and usage guard | Prevents use of inaccessible models and unexpected metered usage | None | Refresh authenticated model catalog on demand; show verification timestamp/errors; add request budgets/rate controls where supported; never claim free/unlimited | Medium | 2 | Live AgentRouter access and provider terms |
| 9 | AI-generated automation drafts with dry-run | Speeds rule creation while keeping model output away from direct execution | None | Generate only schema-valid drafts, preview conditions/actions, reject unsupported handlers, require operator save/run, and audit changes | High | 3 | Automation schema/UI; provider access; action capability registry |
| 10 | Personality modes and explicitly opted-in roast mode | Makes interaction less repetitive while preserving an immediate off switch and clear safety boundaries | None | Persist Friendly/Funny/Professional/Sarcastic/Playful/Silent settings; roast opt-in/disable intent; avoid sensitive traits; test English/Nepali behavior | Medium | 3 | Assistant prompt/config, dashboard settings, consent controls |

### Top 10 no-purchase shortlist

Ranks **1–10** above need no additional hardware. Several require internet
access, a working operating-system time service, or existing backend/API
capabilities. Do not equate software implementation with verified provider
access or physical hardware availability.

## B. Features using existing hardware

| Rank | Feature | Benefit | Required hardware | Software requirements | Complexity | Priority | Dependencies |
|---:|---|---|---|---|---|---:|---|
| 11 | Room-sensor trend and comfort view | Shows meaningful temperature/humidity trends rather than isolated samples | Existing DHT11, if confirmed | Firmware sample validation; backend time-series retention; dashboard chart and sensor freshness/quality indicators | Medium | 2 | Verified DHT telemetry; storage/retention policy |
| 12 | HC-SR04 threshold alerts after physical calibration | Warns about nearby objects without enabling unsafe autonomous motion | Existing HC-SR04, if wired and level-shifted | Filter invalid readings; add threshold hysteresis and freshness; publish alerts only after electrical and physical calibration | Medium | 2 | HC-SR04 physical test; verified ECHO level divider |
| 13 | Audio-reactive display and voice feedback | Makes the robot visibly respond to playback and completed requests | Existing TFT and MAX98357A/speaker, if tested | Share playback state/level data with face renderer; user volume/animation controls; keep motor-safety work independent | Medium | 3 | Tested display/audio path; synchronized state |
| 14 | Camera-based QR badge reader and OCR assistant | Supports opt-in nickname badges and reads nearby printed text without face identification | Existing ESP32-CAM only if actual module is compatible and operational | Enable verified camera build; secure frame transport; QR allowlist/registration UI; explicit OCR request, privacy controls, and no image retention by default | High | 3 | Confirm camera variant; working capture/transport; image model or local OCR |

## C. Advanced AI features

| Rank | Feature | Benefit | Required hardware | Software requirements | Complexity | Priority | Dependencies |
|---:|---|---|---|---|---|---:|---|
| 15 | Evidence-grounded assistant context broker | Gives AI one carefully bounded, fresh view of time, weather, telemetry, mission, and user-approved preferences | None beyond sources already available | Typed context objects with source timestamps/freshness; per-field permission; prompt size limits; exclude unavailable/stale data | High | 2 | Working clock, weather integration, telemetry, memory controls |
| 16 | Allowlisted AI tool proposals with confirmation | Lets AI propose useful robot/music/automation actions while preventing unchecked model output from directly operating hardware | Existing controller; motor capabilities remain disabled until verified | Strict schemas, server-side authorization and safety validation, preview/confirmation, idempotency, audit logs, emergency-stop precedence; no free-form code execution | High | 3 | Provider tool support confirmed; deterministic command API; safety gates |
| 17 | Multilingual conversation quality and explicit mode controls | Improves natural Nepali/English interaction without claiming unsupported speech capability | Existing audio path if verified | Provider-language tests; TTS capability tests; distinct friendly/professional/silent modes; safe opt-in roast state and immediate disable | Medium | 3 | Live provider access; tested TTS; preferences/consent model |

## D. Advanced automation features

| Rank | Feature | Benefit | Required hardware | Software requirements | Complexity | Priority | Dependencies |
|---:|---|---|---|---|---|---:|---|
| 18 | Visual automation designer with dry-run | Makes conditions/actions understandable and exposes no-op actions before saving | None | Single validated rule schema shared by UI/backend; action capability registry; dry-run preview; execution status and history | High | 3 | Scheduler; real action handlers; dashboard repair |
| 19 | Safe mission planner with staged authorization | Enables bounded multi-step tasks only when navigation hardware is ready | Existing sensors and motors, after driver/power/pins are verified | Mission state machine, per-step sensor guards/timeouts, stop-on-fault, operator approval, completion evidence, and no startup motion | High | 4 | Confirmed motor driver, wiring, feedback/sensors, emergency-stop physical test |

## E. Future hardware upgrades

| Rank | Feature | Benefit | Required hardware | Software requirements | Complexity | Priority | Dependencies |
|---:|---|---|---|---|---|---:|---|
| 20 | Closed-loop drive and battery health | Enables measured movement, repeatable turns, and low-voltage shutdown instead of open-loop assumptions | Compatible wheel encoders and/or IMU; correctly rated battery voltage/current monitor; confirmed motor driver | Calibrated feedback controller; battery ADC scaling/alarms; motor-current/thermal limits; failsafe stop; dashboard diagnostics | High | 5 | Confirm motor/driver/battery specifications and ESP32-safe sensor interfaces before selecting parts |

## Recommended implementation sequence

1. Establish authenticated provider/model access and make dashboard configuration
   affect the actual runtime client.
2. Verify host NTP status and make provider/model availability and usage limits
   visible without exposing credentials.
3. Add diagnostics/events, then implement the automation scheduler and
   quiet-hours notification layer.
4. Perform physical electrical verification and component tests before enabling
   camera, audio, servo, or sensor-triggered actions.
5. Identify the motor driver, battery, and motor ratings before assigning
   motor GPIOs, adding autonomous missions, or purchasing drive feedback.

## Recommendation boundaries

- Do not enable `gpt-5.6-sol` for vision until an authenticated real image-input
  request succeeds. Model catalog presence alone is insufficient.
- Do not assume AgentRouter or any external service is free, unlimited, or
  permanently available.
- Open-Meteo's free API terms currently limit use to non-commercial purposes
  and publish per-IP/application rate limits. Weather data require Open-Meteo
  attribution and CC BY 4.0 linkage. Re-check the current terms before a
  commercial deployment; provider terms can change.
- Do not use face matching to identify people. QR registration should be
  explicit and user-managed.
- Do not enable autonomous motion based only on source code or simulated
  telemetry. The motor driver, current capacity, battery, wiring, and physical
  emergency stop must be validated first.

## Implementation Status

The following software foundations have now been added and tested:

- **1 — Runtime AI configuration:** saved AgentRouter model, endpoint, and
  secret are applied to the active runtime and reloaded at startup. The
  dashboard can query the authenticated model catalog and make a bounded text
  connection test. This does not make an inaccessible provider account work;
  the last recorded live account test returned HTTP 401. Vision stays disabled
  until an actual image-input request succeeds.
- **2 — Host clock synchronization:** the time API probes Windows `w32tm` or
  Linux `timedatectl`, caches the result briefly, and reports unknown or
  unsynchronized states without claiming NTP success.
- **3 — Automation scheduling:** validated daily `HH:MM` triggers run in their
  configured timezone, use a per-minute idempotency key and the existing
  cooldown, and are cancelled with the backend lifespan. Physical actions are
  not enabled by this scheduler.
- **4 — Notification preferences:** settings persist with a timezone and
  overnight-capable quiet hours. Automation notifications are disabled by
  default, respect the saved topic/quiet-hours settings, and identical alerts
  are rate-limited.
- **5 — Diagnostics timeline:** the dashboard now reads timestamped backend
  logs from `/api/logs` and refreshes the event view.
- **6 — Backup workflow:** backups can be listed and downloaded, restore is
  explicit and category-limited, and the SQLite memory database is integrity
  checked before replacement. AgentRouter secrets are excluded from settings
  export.
- **9 — AI automation drafts:** a bounded provider request produces a
  notification-only draft. The server validates the schema and allowlists the
  trigger/action; drafts are returned for review and are never saved or run by
  the model request.
- **10 — Personality and self-roast controls:** Friendly, Funny, Professional,
  Sarcastic, Playful, and Silent response styles are configurable. Roast mode is
  off by default, requires both its setting and an explicit “roast me” request,
  and only permits self-directed light humor. “Stop roasting” disables it in
  text chat. Silent mode remains a concise response style, not an audio mute.
- **18 — Automation designer foundation:** the editor supports manual and
  daily-time triggers and the functional notification action. Unsupported
  actions now produce a partial result rather than a false success. Sensor,
  music, speech, and physical output actions are still not connected end to end.

Recommendations **7, 8 (usage budgets), 11–17, 19, and 20** remain
unimplemented or hardware/provider-gated.
No camera, sensor, display, audio, servo, or motor capability was physically
verified during this software work. The provider usage-budget guard, person-
scoped preferences, AI-generated drafts, personality modes, evidence context
broker, and confirmed AI action proposals still need separate implementation.
