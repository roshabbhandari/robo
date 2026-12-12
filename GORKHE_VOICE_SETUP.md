# Voice Setup

## Install optional voice dependencies

From the project root, install the voice-only packages into the same environment used by the backend:

```powershell
python -m pip install -r backend\requirements-voice.txt
```

Faster-Whisper may download its selected model on the first transcription. The configured AI reasoning still uses AgentRouter; Faster-Whisper is only speech recognition.

## Configure the backend

Keep the existing `.env` file and edit it without copying any API keys into source control. Configure:

```dotenv
VOICE_ENABLED=true
STT_PROVIDER=faster-whisper
STT_MODEL=tiny
STT_LANGUAGE=auto
TTS_PROVIDER=edge-tts
TTS_VOICE=en-US-AriaNeural
AGENTROUTER_BASE_URL=https://co.agentrouter.org/v1
AGENTROUTER_MODEL=deepseek-v4-flash
```

Use an AgentRouter key in the local environment. A configured key is not proof of account access; the previous HTTP 401 was returned by the old legacy endpoint, not this current base URL. Check `GET https://co.agentrouter.org/v1/models` with the key and keep voice disabled until the model catalog and a real text request are confirmed. TTS requires outbound internet. Edge TTS does not provide Nepali voice output in this integration.

## Start the backend

```powershell
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/` and use the Voice Assistant panel for a local setup. The robot cannot reach a loopback-only backend. For robot access, set `BACKEND_HOST=0.0.0.0`, configure a strong `ADMIN_API_TOKEN`, start Uvicorn with `--host 0.0.0.0`, and point the firmware setup portal at the computer's LAN IP. Firmware requests must use the matching token.

## Firmware and hardware checks

Build the ESP32-S3 profile:

```powershell
pio run -e esp32s3
```

Flash only after inspecting the selected board and serial port. After boot, check `/api/voice/status` for an active capture task and energy-detection status. Then test microphone capture, transcript, AgentRouter response, TTS PCM download, and speaker output one stage at a time. A successful build or telemetry pin assignment does not establish that the microphone or amplifier is physically working.

The firmware uses voice activity detection, not a wake-word engine. It starts after sustained input energy, stops after trailing silence, and caps a recording at eight seconds.
