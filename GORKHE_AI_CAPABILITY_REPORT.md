# GORKHE Rover — AI Capability Report

## Executive result

The project has an AgentRouter client and backend text/vision/voice routes, but
the configured provider is **not verified as accessible**. Prior authenticated
`/v1/models` and real chat requests returned HTTP 401. The configured text
model ID is `deepseek-v4-flash`; account access is not established by that
configuration. The candidate vision model `gpt-5.6-sol` is gated and must
remain disabled until a real image-input request succeeds.

The current implementation is not an autonomous AI controller. Robot
commands are interpreted by a deterministic phrase parser and safety-checked
separately. A bounded read-only tool dispatcher is wired to text and voice
conversation; it cannot move the rover or operate the servo. Voice transcripts
that match supported local intents bypass the cloud model and use the existing
validated command route.

No credential value is reproduced here. Provider access/pricing/limits are
account and provider dependent; no model is assumed free or unlimited.

## Capability matrix

| Capability | What source code currently does | Access path / data provided | Verified result and limitations |
|---|---|---|---|
| Answer normal questions | Sends user conversation plus hardware evidence and bounded read-only tools to configured AgentRouter model | `POST /api/ai/chat`; `backend/app/ai_tools.py` | Implementation and mocked tool execution exist. No dedicated dashboard chat input. Latest real catalog request returned HTTP 401; no successful live answer verified. |
| Maintain conversation context | When memory is explicitly enabled, `/api/ai/chat` may retrieve up to five SQLite/FTS or optional vector memories. Automatic chat persistence and retrieval are disabled by default. Voice holds up to 20 recent turns per in-memory conversation with TTL. | `/api/ai/chat`; `/api/voice/audio`; `/api/memory/*` | Consent/default-disabled behavior has local tests. Voice turns are transient. Memory is not scoped to a verified person profile. |
| Read current hardware status | Builds status from latest telemetry and canonical GPIO map, with physical-proof caveats | `assistant_hardware_context()` and `/api/assistant/command` sensor/status queries | Mock/API tests verify stale/disconnected readings are not represented as live. Requires actual controller telemetry for real readings. |
| Read DHT11 temperature/humidity | Hardware evidence includes values only when firmware reports valid telemetry and component status verifies the sample | `/api/ai/chat` prompt context; `/api/assistant/command` direct sensor query | Can be made available to AI when real data arrives. No physical DHT sample was verified. |
| Read ultrasonic distance / IR states | Hardware context can contain valid distance and raw IR status; deterministic command endpoint handles sensor queries | `/api/assistant/command`; hardware context for `/api/ai/chat` | IR type/polarity unknown; sonar physical reading untested. |
| Retrieve weather | The backend provides `get_weather` as a registered read-only tool, plus a location setting and timestamped TTL/stale handling. | `/api/weather`, `/api/weather/settings`; text/voice AI tool loop | Mocked tests pass. A live call through `fetch_weather("Kathmandu")` returned Open-Meteo data with `stale=false` and a seven-day forecast. This is one successful request, not an uptime guarantee. |
| Know date/time | The `get_local_time` tool and direct assistant intents use `ZoneInfo` and the backend system clock. | `/api/time`; text/voice AI tool loop; `/api/assistant/command` | Timezone conversion is tested. NTP synchronization is deliberately reported as `not_checked`; time accuracy depends on host clock. |
| Control music | Bounded voice transcripts and text intents use the deterministic command handler; AI can read music status but has no music-control tool. | `/api/assistant/command`; `/api/music/*`; read-only `get_music_status` tool | Local parser/API behavior is tested; external music service and physical playback are unverified. Model-generated action execution is unavailable. |
| Change expressions | Deterministic display intent changes/logs backend-side display state and broadcasts a message; face API updates backend config | `/api/assistant/command`, `/api/face/*` | No verified command channel to the S3 renderer. The dashboard labels expression buttons as visual preview only. |
| Request servo scan | Deterministic parser can queue left/center/right servo action; firmware only attaches/moves after confirmation flags | `/api/assistant/command` → `/api/controller/pending` | Model and external power flags are false; no physical movement or position feedback. Not an LLM action. |
| Execute navigation | Parser recognizes bounded directional commands; backend applies speed, heartbeat, motor-config, and emergency-stop checks | `/api/assistant/command` → `/api/command` | Motor pins are all `-1`, driver/power unconfirmed, so movement is rejected. Rotation/missions are explicitly unsupported. |
| Create automation drafts | Automation UI supports manual rule creation and templates | `/api/automations/*` | No AI authoring/draft endpoint or tool integration. Several actions are stubs/log-only and event triggers are not scheduled. |
| Read diagnostics | Hardware status and diagnostics are exposed; deterministic assistant can return a status summary | `/api/status`, `/api/diagnostics/configuration`, `/api/assistant/command` | Text AI receives hardware component status/readings, not the complete diagnostics/log stream. Dashboard log panel does not call `/api/logs`. |
| Interpret camera images | Manual base64 image endpoint invokes configured vision model only after catalog and real image-input verification | `/api/ai/vision/verify`, `/api/ai/vision` | Gate is tested, but successful live verification was not obtained. ESP32-CAM build is disabled and no camera-to-backend image path exists. |
| Respond through speech | Local STT → deterministic local command for supported phrases or AgentRouter with read-only tools for conversation → configured TTS → transient PCM endpoint → firmware playback request | `/api/voice/audio`, `/api/voice/speech/{id}.pcm` | Mocked workflow and lifecycle-state tests pass. Live AI access, local STT model, TTS provider, microphone, amplifier, playback, and physical speaker output are unverified. |
| Speak Nepali | Parser has selected Nepali phrases; voice prompt requests response in the user's language; TTS provider choice determines output | `/api/assistant/command`; voice providers | Edge TTS explicitly returns no Nepali audio. gTTS is available as a code option but is untested. Do not promise Nepali spoken output. |
| Use XiaoZhi | No client/protocol integration found | None | Missing. |
| Use AI to call tools | Text and voice paths supply a bounded registry of read-only tools for local time, weather, hardware status, diagnostics, and music state. Calls are schema-validated, capped, and dispatched only to registered handlers. | `/api/ai/chat`; `/api/voice/audio`; `backend/app/ai_tools.py` | Mocked tool-call tests pass. No successful live AgentRouter tool call is verified. Physical action tools are intentionally absent. |

## What AI receives today

### Text chat (`POST /api/ai/chat`)

1. Retrieves up to five relevant memories.
2. Builds component-level evidence from firmware configuration and latest
   telemetry, including status/detail and validated readings.
3. Adds an instruction not to claim that GPIO configuration proves physical
   connection.
4. Supplies a bounded read-only tool registry for the latest clock, weather,
   hardware, diagnostics, and music state; tool execution is capped.
5. Retrieves memories and stores chat turns only when the memory preference is
   enabled; it is disabled by default.

It does **not** inject weather or current time into the initial context; the
model can request them through read-only tools. Camera frames, person-specific
profiles, automation state/history, and a full system log are not available.
Conversation-memory retrieval is contextual text, not guaranteed long-term
semantic recall; Chroma embeddings are optional and currently not verified
against the provider.

### Voice (`POST /api/voice/audio`)

The voice system supplies a system prompt, short-lived conversation turns, and
optional hardware evidence. Supported local intents use the deterministic
command endpoint. General conversation can use read-only tools, including
weather and time. It does not retrieve person-scoped preferences or execute
model-generated actions. AI response readiness is not proof of speaker
playback.

### Vision (`POST /api/ai/vision`)

The API accepts an image in a request body. It does not obtain that image from
the ESP32-CAM, and the dashboard does not provide an upload/analysis workflow.
The verification state is in-memory and resets on backend restart. A failed
provider or image test must leave vision disabled.

## Configuration and provider integration gaps

- Runtime `Settings` are loaded from environment configuration and are used by
  `agentrouter.py`. The dashboard's `/api/cc/ai-config` writes separate JSON
  files; it does not update the active `Settings` or runtime model/key.
- `/api/ai/models` can query the authenticated catalog, but there is no
  dashboard control for running it or showing per-model access.
- The stored AI configuration endpoint masks its returned key, but it does not
  prove key validity. Do not treat “credentials configured” as successful
  authentication.
- Actual historical tests against the configured AgentRouter endpoint returned
  HTTP 401 for catalog and chat. Account access needs a new, real authenticated
  check with a valid key before claiming the AI path is live.
- No provider pricing or quota guarantees are inferred. Verify current
  account/model terms before enabling paid or metered calls.

## Source evidence

- `backend/app/agentrouter.py`: provider requests, error mapping, text chat,
  optional image verification, image analysis, tool-call parsing.
- `backend/app/main.py`: `/api/ai/chat`, `/api/ai/models`, vision gates,
  assistant hardware context, deterministic command route, voice route.
- `backend/app/voice_pipeline.py`: voice prompt, short-lived context, validated
  local command routing, STT/AI/TTS orchestration, and state callbacks.
- `backend/app/ai_tools.py`: bounded read-only tool definitions, registered
  handler enforcement, and tool-call limits.
- `backend/app/intents.py`: supported local phrase grammar and explicit
  unsupported mission/rotation/camera responses.
- `backend/app/memory_service.py`, `backend/app/memory.py`: FTS/vector retrieval,
  persistence, deduplication and secret redaction.
- `backend/app/config.py`, `backend/app/control_center.py`: runtime settings vs
  separately persisted dashboard AI configuration.
- `firmware/s3/include/speaker_playback.h`,
  `firmware/cam/esp32cam/esp32cam.ino`: physical audio interface and disabled
  camera build.
- Tests: `backend/tests/test_api.py`, `test_voice_pipeline.py`,
  `test_intents.py`, and `test_memory.py`.
