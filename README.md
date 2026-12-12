# GORKHE ROVER

## Animation and interaction update

This workspace copy adds a shared event-driven dashboard animation state based
on reported controller movement and the emergency-stop state, with safety
priority above ordinary activity. The dashboard has five saved visual themes,
reduced-motion controls, transition feedback, face setting persistence, and
explicitly labeled visual-only expression previews. Face settings are stored in
`backend/data/face_settings.json` when the runtime can write its data directory.
The firmware no longer generates random idle glances or fabricated music
equalizer bars; music animation needs measured speaker amplitude.

Current CI on `audit/rover-hardening`: dashboard JavaScript syntax check passed,
Python modules compile, and 124 backend tests pass (1 skipped). The ESP32-S3
PlatformIO build is tracked separately in the latest GitHub Actions run. Physical
display and audio behavior are not verified. Face-style preferences are saved
on the backend; display page and expression commands are sent to the ESP32-S3
only when its controller heartbeat and display-driver-ready telemetry are present.
Actual camera, sensors, motors, microphone, and speaker operation retain their
documented hardware and provider prerequisites.

## Deployment limits

All `/api/*` HTTP routes and the WebSocket require `ADMIN_API_TOKEN` when set.
The backend refuses a non-loopback `BACKEND_HOST` unless the token is at least
32 characters. Make one with PowerShell:

```powershell
$tokenBytes = [byte[]]::new(48)
[Security.Cryptography.RandomNumberGenerator]::Fill($tokenBytes)
$env:ADMIN_API_TOKEN = [Convert]::ToHexString($tokenBytes)
$env:BACKEND_HOST = "0.0.0.0"
```

Put the token in the server's private environment, enter the same value in the
dashboard's LAN access token field, and enter it in the authenticated ESP32
local config. Set `BACKEND_URL` there to the backend computer's LAN IP and
`BACKEND_API_TOKEN` to the same token used by the backend. The setup hotspot
uses the fixed password from the ignored
`firmware/s3/include/local_setup_config.h` when present; otherwise it generates
a random WPA2 password. The separate approval code remains random. Copy
`local_setup_config.example.h` to `local_setup_config.h` and set a WPA2 password
of 8-63 characters there. Optional Wi-Fi station credentials in that local
file make the ESP32 auto-connect on boot (2.4 GHz networks only). The AP
password and approval code are printed to Serial and shown on the TFT during
setup.
Use HTTPS through a trusted reverse proxy for browser access. ESP32 requests
still use the configured backend URL directly, so use them only on a trusted,
isolated LAN until certificate-verified TLS is added for the firmware.

GORKHE ROVER is a modular ESP32-S3, ESP32-CAM, FastAPI, and web-dashboard project.
It contains real device interfaces and honest unavailable states; it does not simulate
sensor readings or camera frames.

## Current status

| Area | Status |
|---|---|
| Workspace/source structure | Implemented |
| FastAPI command validation | Implemented |
| Dashboard UI | Implemented |
| WebSocket status updates | Implemented |
| ESP32-S3 firmware | GPIO map configured in one header; physical wiring and board marking unverified |
| ESP32-S3 TFT | User-reported 2.8-inch ILI9341; SPI driver configured for 240 × 320 portrait; visual result awaits confirmation |
| ESP32-S3 OLED | GPIO40/41 configured but inactive; controller and physical wiring unverified |
| Motor driver / four motors | GPIOs unassigned; actual driver and motor ratings unknown |
| Ultrasonic/IR/DHT/servo | User-proposed GPIOs; physical wiring/specifications or readings unverified |
| INMP441/MAX98357A voice path | I2S capture/playback code builds; physical audio and simultaneous full-duplex unverified |
| ESP32-CAM firmware | Disabled; source contains an AI-Thinker target map, physical variant unconfirmed |
| AgentRouter credentials | Authenticated catalog and real chat requests returned HTTP 401 |
| AgentRouter text model | Configured default `deepseek-v4-flash`; account access not verified |
| AgentRouter vision model | Candidate `gpt-5.6-sol`; gated off until a real image-input test succeeds |
| SQLite memory, deduplication, FTS retrieval, correction history | Implemented and tested |
| Chroma vector storage | Optional dependency implemented; requires a configured embedding model |
| Voice conversation | I2S VAD capture, configurable STT/AgentRouter/TTS pipeline implemented; physical audio and AgentRouter access unverified |
| Voice wake word | Not implemented; capture uses energy-based voice activity detection |
| Natural-language text commands | Implemented for simple supported phrases; unsupported actions are rejected |
| Rotation / multi-step missions | Unavailable: no IMU/encoders, calibration, bounded movement steps, or completion acknowledgement |
| Camera streaming | Waiting for camera activation |
| Physical hardware testing | Not tested |

## Hardware configuration evidence

- Requested controller: ESP32-S3 N16R8. PlatformIO target is
  `esp32-s3-devkitc1-n16r8`; installed metadata names an N16R8V DevKit profile
  with 16 MB Quad/QIO flash and 8 MB Octal/OPI PSRAM. Physical marking was not
  inspected.
- INMP441/MAX98357A, servo, HC-SR04, DHT11, two IR sensors, OLED/TFT/touch,
  ESP32-CAM, motor driver, and four motors are inventory/user-plan entries;
  none were physically verified in this workspace.
- The project owner has identified the motor driver as an L298N. The exact
  module revision, motor voltage, combined stall current, wiring, and power
  design are still unverified. Do not assign motor GPIOs or enable the driver
  until those electrical details are checked.
- Earlier notes mention generic 3–5 V motors and an AI-Thinker camera; the
  physical motor and camera module markings remain unverified.
- Firmware pin assignments are in `firmware/s3/include/config.h`; backend
  `/api/hardware/status` and the dashboard read that source. Shared I2S clocks
  on GPIO1/2 are intentional; motor control pins remain `-1`.

## Safety blockers

Do not enable motors until:

1. The installed driver model, input logic, output terminals, and current/thermal
   limits are identified.
2. The voltage and stall current of all four motors are measured or documented.
3. External supply, regulator, wiring, fuse/protection, common ground, and
   logic levels are validated for the combined load.
4. Only then assign GPIOs and enable `MOTOR_SPECS_CONFIRMED` and
   `MOTOR_POWER_CONFIRMED`.

Do not activate the OLED until its controller is identified. Do not enable
servo movement until the exact model and external supply are verified and
`SERVO_MODEL_CONFIRMED` / `SERVO_POWER_CONFIRMED` are set. Servo attach is
command-only; firmware no longer centers it at startup.

## Communication

The backend receives telemetry and serves validated commands to the ESP32-S3.
The firmware polls `/api/controller/pending`, and both sides use a heartbeat/
command timeout design. A stale controller is marked disconnected and movement
is stopped.

Important: all commands still require the ESP32-S3 to enforce the stop locally.

## AI tools, browser search, display, and music

The AI chat tool registry now supports:
- Reading fresh sensor/controller diagnostics when the ESP32-S3 is connected.
- Searching web pages, news, images, and videos through DDGS with strict
  SafeSearch, bounded result counts, short-lived caching, and HTTPS-only result
  links. Search providers can rate-limit or become unavailable; results are
  untrusted source material, not instructions.
- Selecting a predefined robot-face expression or display page. Display
  commands are rejected unless the controller is online and telemetry reports
  that the display driver is ready.
- Searching all configured SoundCloud/Jamendo providers, playing a selected
  server-owned result, queueing tracks, shuffle/repeat, next/previous, and volume.
  The browser and AI never submit raw playback URLs; the backend resolves tracks
  from its own provider search results.

**Hardware permission boundary:** AI tools can read hardware telemetry and
change approved display states. They cannot write arbitrary GPIO, move motors
or the servo, execute firmware code, or bypass the ESP32's local safety gates.
Motor pins remain unassigned and physical movement remains disabled pending
verified driver, motor, and power specifications. The emergency-stop display
expression is controlled by the local safety state, not by an ordinary AI
display request.

Music search/playback requires valid provider credentials and FFmpeg on the
backend host. DDGS search and third-party music availability depend on external
services; CI tests mocked/local behavior and does not prove live provider access.

## AgentRouter setup

The current AgentRouter integration guide documents this OpenAI-compatible API
base URL:

`https://co.agentrouter.org/v1`

The project previously used a legacy aggregate URL. An earlier HTTP 401 from
that old endpoint does not establish whether the API key is invalid. Keep the
current key only in the local `.env` file (never in Git), then check the
authenticated model catalog using the documented endpoint:

```powershell
Invoke-RestMethod -Uri "https://co.agentrouter.org/v1/models" `
  -Headers @{ Authorization = "Bearer $env:AGENTROUTER_API_KEY" }
```

`AGENTROUTER_MODEL` defaults to `deepseek-v4-flash` and
`AGENTROUTER_VISION_MODEL` defaults to the optional `gpt-5.6-sol`. Model
availability depends on the resource pool attached to the API key; select only
models returned by the authenticated catalog. `GET /api/ai/models` retrieves
that catalog. Vision remains disabled until `POST /api/ai/vision/verify`
confirms catalog availability and successfully sends a real image-input request.
That verification state is in-memory and resets when the backend restarts.

No claim is made that any model or API usage is permanently free or unlimited.
Check the account's current pricing and limits before enabling cloud requests.
## Memory, command interpretation, and privacy

SQLite stores text memories, command records, sensor snapshots, and user feedback
in `MEMORY_DB_PATH` (default `data/gorkhe.sqlite3`). Similar text memories of the
same type are deduplicated. Secret-like API keys and `password=...` assignments
are redacted before storage. Do not enter sensitive personal data.

SQLite FTS keyword search works without embeddings. To enable actual semantic
vectors, install the optional package set and configure a real embedding model:

```powershell
pip install -r backend\requirements-memory.txt
# In .env, set MEMORY_EMBEDDING_MODEL to an embedding model supported by your
# AgentRouter account; that model/account has not been verified yet.
```

Chroma persists vectors under `MEMORY_CHROMA_PATH`. Until an embedding model and
working API credential are configured, memories are saved only in SQLite and
semantic search is reported unavailable; no synthetic vectors are generated.
The dashboard offers per-memory deletion and a confirmed clear-all action.

Text command interpretation is deterministic and local; it does not let the
cloud model directly issue motion commands. It supports a limited movement,
servo-scan, and sensor-query vocabulary. Ambiguous phrases return a clarification,
while camera questions, rotations, and multi-step missions report unavailable
hardware/protocol prerequisites. Queued movement is not claimed complete; the
ESP32-S3 watchdog now stops on loss of backend contact and reports actual
movement state in telemetry.

`WAKE_PHRASE` is configuration only and is not detected by firmware. When
`VOICE_ENABLED=true` and providers are configured, firmware captures speech
using energy-based detection, posts it to the backend for STT and AgentRouter
reasoning, then retrieves transient TTS PCM for the speaker. Conversation text
and synthesized audio are held in memory with configured/short TTLs; microphone
recordings are not written to disk. Voice setup and known limitations are
documented in `GORKHE_VOICE_SETUP.md` and `GORKHE_VOICE_SYSTEM_REPORT.md`.

## Run backend

```powershell
cd C:\Users\rosha\Desktop\robo
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
$env:PYTHONPATH="backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000/`.

## Firmware

Use PlatformIO for `firmware/s3`. The target is
`esp32-s3-devkitc1-n16r8` (profile: 16 MB Quad/QIO flash, 8 MB Octal/OPI
PSRAM). Confirm the physical board marking before changing the profile.
`firmware/s3/include/config.h` is the canonical GPIO map. Leave unassigned
motor pins at `-1` until driver and electrical checks are complete.

The ESP32-CAM firmware remains disabled through `CAMERA_ENABLED_BUILD=false`.
Do not activate it until camera credentials and stream behavior are configured.

## Tests

```powershell
cd C:\Users\rosha\Desktop\robo
$env:PYTHONPATH="backend"
pip install -r backend\requirements-voice.txt pytest
pytest -q backend\tests
```

## Test report

- Passed in latest completed backend CI: 124 backend tests, 1 skipped,
  Python compilation, and dashboard JavaScript syntax.
- ESP32-S3 PlatformIO compilation: see the latest GitHub Actions run below.
- Passed: local memory persistence/redaction/deduplication, Chroma vector
  persistence/lookup using test vectors (no embedding API configured),
  correction linkage, command safety, natural-language parser, mocked voice pipeline
- AgentRouter account/model access: not verified against the current endpoint;
  an earlier HTTP 401 was against the legacy endpoint.
- Not tested: successful vision image-input request, WebSocket browser integration,
  camera firmware compilation
- Not tested: physical sensor readings, motor/servo operation, OLED/TFT/touch,
  camera, microphone/speaker audio, or I2C/SPI/I2S operation on hardware
- Waiting for credentials: valid AgentRouter key, model catalog access, and
  real vision image-input verification
