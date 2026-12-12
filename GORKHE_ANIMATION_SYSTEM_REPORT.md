# GORKHE Rover — Animation System Report

## What is implemented

- `backend/app/animation.py` maintains one prioritized state snapshot with a
  source and message. Base state is derived from emergency stop, controller
  movement, obstacle telemetry, camera status, music state, or idle.
- Explicit transient events can expire after a configured duration. Voice
  processing publishes `TRANSCRIBING`, `SPEECH_DETECTED`, `THINKING`,
  `AI_RESPONDING`, and provider/STT failure states through the existing
  dashboard status broadcast.
- Higher-priority obstacle, movement, and emergency-stop states override
  temporary conversational events. Expired events fall back to current
  controller/system status.
- The dashboard renders the state and explanatory message. A text response
  being ready is not represented as confirmed speaker playback.

## Integration boundary

- Backend state is broadcast to the browser. The S3 TFT renderer independently
  derives its own state; there is no backend-to-firmware animation event
  synchronization channel.
- No physical display, audio-reactive visualizer, camera-driven animation, or
  hardware response has been tested.
- `SPEAKING` is not set solely because a TTS file was created; firmware
  playback acknowledgement is not connected to the state manager.

## Tests and verification

- `backend/tests/test_face_display.py` covers state priority, transient-event
  expiry, motion precedence, and emergency-stop precedence.
- `backend/tests/test_voice_pipeline.py` covers voice lifecycle state events
  and explicit provider error state.
- Latest complete test totals are recorded in `GORKHE_SYSTEM_STATUS.md`.
- Browser JS syntax/HTML ID validation passed. No browser animation walkthrough
  or physical TFT test has been performed.

## Sources

- `backend/app/animation.py`
- `backend/app/voice_pipeline.py`
- `backend/app/main.py`
- `dashboard/app.js`
- `firmware/s3/include/robot_face.h`
- `backend/tests/test_face_display.py`
- `backend/tests/test_voice_pipeline.py`
