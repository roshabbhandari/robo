# GORKHE ROVER — All Connections

Reference for firmware `1.1.0-s3`. This file describes firmware GPIO settings
and the user-proposed connection plan; it does not verify physical wiring.
See `GORKHE_MASTER_HARDWARE_CONNECTIONS.md` for the maintained complete map.

## 1. Firmware GPIO map (physical connections unverified)

| Component | Component pin | Configured GPIO | Direction / state |
|---|---|---:|---|
| OLED | SDA | 41 | I2C data; OLED inactive in current TFT build |
| OLED | SCL | 40 | I2C clock; controller unknown |
| TFT | CS / RST / DC | 10 / 8 / 9 | SPI control |
| TFT | MOSI / SCK / MISO | 11 / 12 / 13 | SPI bus |
| TFT | Backlight | 4 | Firmware drives HIGH; module rating unverified |
| TFT touch | CS | 14 | Assigned; touch input/driver unavailable |
| DHT11 | DATA | 5 | Firmware sensor sampling; physical module unverified |
| Servo | Signal | 6 | Command-only; model/power gates remain off |
| HC-SR04 | TRIG / ECHO | 15 / 16 | ECHO requires verified level divider |
| IR sensor left | OUT | 17 | Raw input only; sensor type/polarity unknown |
| IR sensor right | OUT | 18 | Raw input only; sensor type/polarity unknown |
| Setup button | Onboard BOOT button | 0 | Input, active LOW, pull-up; GPIO0 is a strapping pin |
| INMP441 | SCK / BCLK | 1 | Shared I2S bit clock |
| INMP441 | WS | 2 | Shared I2S word select |
| INMP441 | SD | 38 | I2S capture implemented; physical audio unverified |
| MAX98357A | BCLK / LRC | 1 / 2 | Shared I2S clocks |
| MAX98357A | DIN | 7 | Speaker data output; physical audio unverified |

Use a common ground for the ESP32, display, sensors, audio boards, servo, and motor driver. ESP32-S3 GPIOs are not 5 V tolerant.

## 2. GPIO summary

| GPIO | Assigned use |
|---:|---|
| 1 | Shared I2S BCLK: INMP441 + MAX98357A |
| 2 | Shared I2S WS/LRC: INMP441 + MAX98357A |
| 4 | TFT backlight |
| 5 | DHT11 data |
| 6 | Servo signal |
| 7 | MAX98357A data input |
| 8 | TFT reset |
| 9 | TFT DC |
| 10 | TFT chip select |
| 11 | TFT MOSI |
| 12 | TFT SCK |
| 13 | TFT MISO |
| 14 | Touch CS, reserved only |
| 15 | HC-SR04 trigger |
| 16 | HC-SR04 echo through divider |
| 17 | Left IR output |
| 18 | Right IR output |
| 21 | Setup button |
| 38 | INMP441 SD |
| 40 | OLED SCL, inactive |
| 41 | OLED SDA, inactive |

The installed PlatformIO profile selects 16 MB Quad/QIO flash and 8 MB
Octal/OPI PSRAM. GPIO26–37 are conservatively reserved for module memory;
GPIO19/20 are reserved for USB functions and GPIO48 for the board RGB LED.
GPIO22–25 do not exist. GPIO0/3/45/46 are strapping pins. Physical board
markings have not been checked.

## 3. Active and gated features

| Feature | Current state |
|---|---|
| TFT display | User-reported 2.8-inch ILI9341; SPI driver configured for 240 × 320 portrait; visual result awaits confirmation |
| OLED display | Pins 40/41 configured but inactive; controller unknown |
| Touch input | Unavailable; GPIO14 assigned as CS only; no IRQ or driver |
| DHT11 | GPIO5 sampling configured; physical reading not verified |
| HC-SR04 | GPIO15/16 sampling configured with timeout/range checks; physical reading not verified |
| Left/right IR | GPIO17/18 raw readings; type, polarity, voltage, and mounting unknown |
| MAX98357A speaker | I2S TX configured at 16 kHz; physical output unverified |
| INMP441 microphone | I2S RX capture implemented; physical input unverified |
| Servo | GPIO6; confirmation flags off and no startup movement |
| Setup button | Onboard BOOT button on GPIO0 configured; single press/release after startup |
| Motor driver / four motors | GPIOs all `-1`; disabled; driver model not assumed |

### Servo interlock

`SERVO_PIN` is `6`, but these remain `0`:

- `SERVO_MODEL_CONFIRMED`
- `SERVO_POWER_CONFIRMED`

The firmware does not attach or move the servo at startup. It attaches only
after an explicit servo command, and only if the exact model and power supply
have been verified and both flags are enabled.

### Audio wiring caution

The INMP441 and MAX98357A share BCLK on GPIO 1 and WS/LRC on GPIO 2. The
microphone data uses GPIO 38; speaker data uses GPIO 7. Firmware checks that
the paired channels use the same clocks. Capture and playback are currently
time-multiplexed; simultaneous full-duplex audio is not verified.

### Ultrasonic divider

The proposed divider is 1.2 kΩ in series from ECHO to GPIO16 and 2 kΩ from
GPIO16 to ground. It gives about 3.125 V from a nominal 5 V signal; measure
worst-case voltage and tolerance before connection. Never connect 5 V ECHO
directly to GPIO16.

## 4. Motors and driver — unassigned

| Generic driver signal | Firmware setting |
|---|---:|
| IN1 | `-1` |
| IN2 | `-1` |
| IN3 | `-1` |
| IN4 | `-1` |
| ENA | `-1` |
| ENB | `-1` |

Current motor limits and interlocks:

- Maximum firmware speed: `70%`.
- `MOTOR_SPECS_CONFIRMED = 0`.
- `MOTOR_POWER_CONFIRMED = 0`.
- Motor control stays inactive until all six GPIOs are assigned and both confirmations are enabled.
- The project owner has identified the installed driver as an L298N. The exact
  module revision, output-terminal mapping, logic supply, motor voltage and
  combined stall current, thermal/current limits, and power wiring remain
  unverified. Confirm those details before assigning pins or enabling motors.
- Use an external motor supply sized from verified stall current, common ground,
  and logic-level protection. Do not power motors from the ESP32 regulator.

## 5. ESP32-CAM pin map — disabled

The source declares an AI-Thinker mapping in
`firmware/cam/esp32cam/esp32cam.ino`; `CAMERA_ENABLED_BUILD` is `false`. The
installed ESP32-CAM variant is not identified. Do not enable this map until
the physical board marking is confirmed.

| Camera signal | GPIO |
|---|---:|
| PWDN | 32 |
| RESET | `-1` |
| XCLK | 0 |
| SIOD | 26 |
| SIOC | 27 |
| Y9 | 35 |
| Y8 | 34 |
| Y7 | 39 |
| Y6 | 36 |
| Y5 | 21 |
| Y4 | 19 |
| Y3 | 18 |
| Y2 | 5 |
| VSYNC | 25 |
| HREF | 23 |
| PCLK | 22 |

Do not flash this map onto the ESP32-S3. It belongs to the separate AI-Thinker ESP32-CAM board. Camera credentials and streaming behavior are not configured.

## 6. Network connections

### Main data path

```text
Browser dashboard
    │ HTTP + WebSocket
    ▼
FastAPI backend :8000
    ▲                 ▲
    │ HTTP            │ HTTP
    ▼                 ▼
ESP32-S3 ◄──── Wi-Fi LAN ────► Router / access point
```

| Link | Address / endpoint | Timing / state |
|---|---|---|
| Dashboard → backend | `http://127.0.0.1:8000/` | Same-origin HTTP when run locally |
| Dashboard → backend | `ws://127.0.0.1:8000/ws` | Live status WebSocket |
| ESP32 → backend | `GET /api/controller/pending` | Every 250 ms while connected |
| ESP32 → backend | `POST /api/telemetry` | Every 1000 ms while connected |
| ESP32 → backend | `GET /api/music/state` | Every 1000 ms while speaker is configured |
| ESP32 → backend | `GET /api/music/stream.pcm` | On demand when playback starts |
| Browser → backend | `/api/*` and `/ws` | Bearer token required when `ADMIN_API_TOKEN` is set |

The ESP32 backend URL defaults to `http://192.168.x.x:8000`, which is a placeholder. Set the real LAN address through the setup portal. The optional API token must match the backend's `ADMIN_API_TOKEN`.

Controller safety timeout: `2500 ms`. Loss of Wi-Fi or stale controller contact triggers the local emergency-stop state.

### ESP32 setup hotspot

To enter setup mode, press and release the onboard BOOT button once after the
firmware has started. Press and release it again to exit. Do not hold BOOT
while powering on or resetting; GPIO0 is a strapping pin and may enter ROM
download mode instead of starting the application.

| Setting | Value |
|---|---|
| SSID | `GORKHE-SETUP-XXXX` |
| Security | Random WPA2 password |
| Portal IP | `192.168.4.1` |
| Portal URL | `http://192.168.4.1/` |
| DNS | Port 53, captive-portal redirects |
| HTTP | Port 80 |
| Approval | Six-digit code shown on TFT and printed to Serial |
| Session | `X-Setup-Token`, expires after 5 minutes |
| Hotspot timeout | 10 minutes |
| Stored settings | ESP32 NVS namespace `gorkhe_cfg` |

The TFT setup screen appears only while setup mode is active. It shows the setup SSID, Wi-Fi password, portal URL, and approval code. Entering setup mode latches the local emergency stop. Exiting setup mode or the 10-minute timeout clears the screen and restores the normal robot display, but movement remains blocked until the controller is reconnected and an explicit emergency-stop reset is confirmed from the dashboard.

Portal routes include `/api/status`, `/api/auth`, `/api/config`, `/api/exit-setup`, and `/api/ota`. Wi-Fi SSID, Wi-Fi password, backend URL, and API token are persisted in NVS.

Known blocker: setup mode previously produced repeated boot/setup markers and did not remain reachable. That issue is separate from the GPIO mapping and still needs investigation.

### Optional backend outbound links

| Service | Default endpoint | State |
|---|---|---|
| AgentRouter | `https://co.agentrouter.org/v1` | New documented endpoint; catalog and model access still need authenticated re-test (previous 401 was on legacy URL) |
| Weather forecast | `https://api.open-meteo.com/v1/forecast` | Configured |
| Weather geocoding | `https://geocoding-api.open-meteo.com/v1/search` | Configured |
| SoundCloud music search | `https://api-v2.soundcloud.com` | Optional provider |
| Jamendo music search | `https://api.jamendo.com/v3.0` | Optional provider |
| Camera stream | `CAMERA_STREAM_URL` | Empty; camera disabled |
| Voice / STT / wake word | Provider settings | Disabled or unavailable |

No real passwords, API keys, or tokens are stored in this document.

## 7. Local storage links

| Data | Default location |
|---|---|
| Robot memory | `data/gorkhe.sqlite3` |
| Optional vector store | `data/chroma` |
| Face preferences | `backend/data/face_settings.json` |

## 8. Safety checklist

- Verify every proposed GPIO in `firmware/s3/include/config.h` against the
  physical board and modules before connecting signals.
- Use common ground between all boards.
- Never feed 5 V into an ESP32-S3 GPIO.
- Keep HC-SR04 ECHO below 3.3 V with the installed divider.
- Identify the motor driver and confirm its outputs, motor voltage/stall
  current, and external power before assigning pins or enabling motors.
- Confirm the servo model and supply before setting servo confirmation flags.
- Keep the intentional shared I2S clock pair; verify mic and speaker separately.
- Avoid GPIO19/20, GPIO26–37, and GPIO48 for external rover signals on this
  selected board profile.
- Keep the ESP32-CAM mapping separate from the ESP32-S3 wiring.

## 9. Verification status

- GPIO configuration validation passes; only I2S GPIO1/2 are intentionally
  shared. GPIO22–25 are rejected as nonexistent.
- Backend suite: 60 passed. Dashboard JavaScript syntax check passed.
- PlatformIO ESP32-S3 build passed: 49,664 bytes RAM and 1,213,119 bytes of
  6,553,600-byte application space.
- No board was physically tested or uploaded during this audit. Sensor,
  display, I2C/SPI/I2S, servo, camera, motor, and power behavior remain unverified.

## 10. Source references

- `firmware/s3/include/config.h` — GPIOs, Wi-Fi defaults, feature gates, timeouts
- `firmware/s3/src/main.cpp` — sensors, polling intervals, emergency stop
- `firmware/s3/include/robot_face.h` — TFT custom SPI pins and backlight
- `firmware/s3/include/setup_portal.h` — hotspot, portal routes, NVS settings
- `firmware/s3/include/speaker_playback.h` — I2S format and audio streaming
- `firmware/cam/esp32cam/esp32cam.ino` — disabled camera pin map
- `.env.example` — backend hosts, ports, external services, and feature switches
