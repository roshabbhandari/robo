# GORKHE Complete Feature Catalog

## Core
- ESP32-S3 PlatformIO profile and centralized GPIO map; all physical wiring remains unverified.
- OLED/TFT displays, DHT11, HC-SR04, two IR inputs, servo, INMP441, MAX98357A, optional setup button.
- Motors disabled (pins `-1`, driver model unknown); ESP32-CAM firmware disabled and board variant unconfirmed.

## Backend
- FastAPI app, RobotState, animation state manager, memory (SQLite+FTS), music player (SoundCloud/Jamendo), weather (Open-Meteo), automation engine, diagnostics, backup export.

## Frontend
- Dashboard with 20+ sections including Automation Studio, music, face, diagnostics, backup, logs, security, network.

## AI
- AgentRouter default model `deepseek-v4-flash`; prior authenticated model/chat requests returned HTTP 401, account access unverified.

## Automation
- CRUD, enable/disable, execute, cancel, history, cooldowns, conditions (AND/OR).

## Status
- 58 backend tests pass; ESP32-S3 firmware builds; physical hardware is not tested.
