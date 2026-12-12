# GORKHE Voice System Report

## Current software path

- ESP32-S3 firmware captures bounded mono 16 kHz PCM16 through the configured
  I2S microphone path. The current source uses energy-based voice activity
  detection, pre-roll, silence termination, and an eight-second maximum; it
  does not implement a wake-word gate.
- Captured PCM is posted to FastAPI `/api/voice/audio`. The backend runs the
  configured STT provider and parses the transcript with the existing
  deterministic intent parser.
- A supported local intent calls the existing validated assistant-command
  path. It bypasses AgentRouter; existing controller heartbeat, motor
  configuration, servo, and emergency-stop checks still apply. Unsupported
  line-following is answered explicitly and is not sent as an action.
- Ordinary conversation uses the bounded, registered read-only AI tools for
  time, weather, hardware status, diagnostics, and music state. It does not
  offer model-generated motor/servo actions.
- Voice lifecycle updates (`TRANSCRIBING`, `SPEECH_DETECTED`, `THINKING`,
  `AI_RESPONDING`, and failure) are sent to the dashboard status channel.
  Higher-priority motion, obstacle, and emergency-stop states override
  conversational events. `AI_RESPONDING` means text is ready; it does not
  confirm speaker playback.
- TTS audio is decoded to mono 16 kHz PCM16 and retained in memory briefly for
  the firmware playback request. Uploaded microphone audio is not written to
  disk. Conversation turns are transient and expire according to configured
  TTL.

## Configuration and limitations

- Voice remains disabled unless `VOICE_ENABLED=true` and working STT/TTS
  providers are configured.
- The default AI model ID is configurable (`deepseek-v4-flash` by default),
  but AgentRouter account access is not verified: the latest recorded real
  `/v1/models` request returned HTTP 401.
- Local intent execution works only for supported transcripts and still
  depends on a working microphone/STT path. Ordinary conversational answers
  require the external AI provider.
- A valid parsed command can still be rejected by robot safety validation.
  Motor GPIOs are unassigned, motor configuration is disabled, and servo
  movement requires explicit hardware confirmation.
- The voice path does not prove that the configured microphone, amplifier,
  speaker, or shared I2S wiring works. Firmware capture/playback is
  time-multiplexed; simultaneous full-duplex operation is not claimed.
- Nepali command phrases exist, but spoken Nepali support depends on actual
  STT, model, and TTS provider capability. No live language/provider test was
  performed.

## Verification

- Latest complete backend test run: **85 passed**, with 12 dependency
  deprecation warnings.
- Focused mocked tests cover transcript-to-local-command routing, STT/AI/TTS
  behavior, provider error propagation, and animation priority/expiry.
- Dashboard JavaScript syntax and duplicate HTML IDs passed validation.
- A real AgentRouter `/v1/models` request returned HTTP 401; no successful live
  reasoning or vision request is verified.
- No real Faster-Whisper model load, live TTS provider request, microphone
  capture, speaker output, firmware flashing, or physical audio test has been
  performed.

## Hardware

The proposed I2S mapping is microphone BCLK/WS/data GPIO1/2/38 and amplifier
BCLK/LRC/data GPIO1/2/7. GPIO1/2 are shared clock lines. Physical module
variants, power supply, common-ground wiring, signal integrity, capture
quality, speaker output, and full-duplex behavior remain to be checked using
the hardware validation checklist. Do not ground `SPK+` or `SPK-`.
