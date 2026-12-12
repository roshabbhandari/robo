# GORKHE Complete Feature Catalog

## Core
- ESP32-S3 PlatformIO profile and centralized GPIO map; all physical wiring remains unverified.
- OLED/TFT displays, DHT11, HC-SR04, two IR inputs, servo, INMP441, MAX98357A, optional setup button.
- Motors disabled (pins `-1`); the owner identifies the driver as L298N, but module revision, motor ratings, power design, and wiring remain unverified. ESP32-CAM firmware is disabled and its board variant is unconfirmed.

## Backend
- FastAPI app, RobotState, animation state manager, SQLite+FTS memory, DDGS web/news/image/video search, SoundCloud/Jamendo multi-provider music search and playback queue, weather (Open-Meteo), automation engine, diagnostics, and backup export.

## Frontend
- Dashboard with AI chat/tools, browser search, music search/queue/shuffle, live ESP32 display controls, Automation Studio, diagnostics, backup, logs, security, and network sections.

## AI
- AgentRouter text/vision model defaults remain configurable; account access requires a new authenticated test against the current `https://co.agentrouter.org/v1` endpoint. The previous HTTP 401 was recorded against the legacy endpoint.

## Hardware permissions
- AI reads controller/sensor status and can request allowlisted display page/expression changes when controller and display readiness are confirmed.
- AI has no raw GPIO, motor, servo, arbitrary firmware, or emergency-stop-reset tool. Motor pins remain disabled.

## Music
- All-configured-provider search, provider filtering, server-owned track resolution, bounded queue, queue management, shuffle, repeat, next/previous, pause/resume, and volume.

## Browser search
- DDGS text/news/images/videos search, strict SafeSearch, HTTPS-only result links, short-lived cache, and query/result bounds.

## Automation
- CRUD, enable/disable, execute, cancel, history, cooldowns, conditions (AND/OR).

## Status
- Latest completed backend CI: 120 tests passed, 1 skipped; dashboard JavaScript syntax and Python compilation passed. The latest ESP32-S3 PlatformIO build is reported separately by GitHub Actions. Physical hardware and live external music/search/AgentRouter providers have not been verified.
