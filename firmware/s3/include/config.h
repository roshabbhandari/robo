#pragma once

#if defined(__has_include)
#if __has_include("local_setup_config.h")
#include "local_setup_config.h"
#endif
#endif

#ifndef SETUP_AP_PASSWORD
#define SETUP_AP_PASSWORD ""
#endif

// Display configuration: select DISPLAY_TYPE_NONE, DISPLAY_TYPE_OLED, or DISPLAY_TYPE_TFT
#define DISPLAY_TYPE_NONE 0
#define DISPLAY_TYPE_OLED 1
#define DISPLAY_TYPE_TFT  2
#define DISPLAY_TYPE DISPLAY_TYPE_TFT

// User-proposed OLED bus pins; physical wiring/controller remain unverified.
#define OLED_CONTROLLER_UNKNOWN 1
#define OLED_WIDTH 128
#define OLED_HEIGHT 64
#define OLED_I2C_ADDR 0x3C
#define OLED_SDA_PIN 41
#define OLED_SCL_PIN 40

// TFT SPI wiring; controller and 2.8-inch panel model reported by the user.
#define TFT_MOSI_PIN 11
#define TFT_SCLK_PIN 12
#define TFT_MISO_PIN 13
#define TFT_CS_PIN   10
#define TFT_DC_PIN    9
#define TFT_RST_PIN   8
#define TFT_BACKLIGHT_PIN 4
#define TFT_TOUCH_CS_PIN 14
#define TFT_ROTATION 0
#define TFT_WIDTH    240
#define TFT_HEIGHT   320
#define TFT_HAS_TOUCH 0

// Motor GPIO assignments are deliberately unassigned until the installed
// driver model and electrical ratings are verified.
#define MOTOR_IN1_PIN -1
#define MOTOR_IN2_PIN -1
#define MOTOR_IN3_PIN -1
#define MOTOR_IN4_PIN -1
#define MOTOR_ENABLE_A_PIN -1
#define MOTOR_ENABLE_B_PIN -1
#define MOTOR_MAX_SPEED 70
#define MOTOR_SPECS_CONFIRMED 0
#define MOTOR_POWER_CONFIRMED 0

// User-proposed sensor and servo GPIOs; physical wiring remains unverified.
#define DHT_PIN 5
#define DHT_TYPE DHT11
#define HCSR04_TRIG_PIN 15
#define HCSR04_ECHO_PIN 16
#define IR_LEFT_PIN 17
#define IR_RIGHT_PIN 18
#define IR_SENSOR_TYPE 0 // 0=unknown, 1=reflective, 2=obstacle, 3=other
#define IR_LEFT_ACTIVE_LEVEL -1 // -1=unknown, 0=LOW, 1=HIGH
#define IR_RIGHT_ACTIVE_LEVEL -1 // -1=unknown, 0=LOW, 1=HIGH
#define SERVO_PIN 6
#define SERVO_MODEL_CONFIRMED 0
#define SERVO_POWER_CONFIRMED 0

// INMP441 Microphone I2S wiring. BCLK and WS are shared with the speaker.
#define I2S_MIC_BCLK_PIN 1
#define I2S_MIC_LRC_PIN 2
#define I2S_MIC_DIN_PIN 38

// MAX98357A I2S Amplifier wiring for speaker audio output.
#define I2S_SPK_BCLK_PIN 1
#define I2S_SPK_LRC_PIN 2
#define I2S_SPK_DOUT_PIN 7
#define I2S_SPK_SAMPLE_RATE 16000

#ifndef WIFI_SSID
#define WIFI_SSID "CONFIGURE_ME"
#endif
#ifndef WIFI_PASSWORD
#define WIFI_PASSWORD "CONFIGURE_ME"
#endif
#ifndef BACKEND_URL
#define BACKEND_URL "http://192.168.x.x:8000"
#endif
// Optional bearer token matching ADMIN_API_TOKEN on the backend. Prefer setting
// this through the authenticated setup portal so it is stored in ESP32 NVS.
#ifndef BACKEND_API_TOKEN
#define BACKEND_API_TOKEN ""
#endif
#define CONTROLLER_TIMEOUT_MS 2500

// ESP32-S3 DevKitC-1 BOOT button is active-low on strapping GPIO0.
// Press/release only after firmware has booted; holding it during reset enters
// the ROM download mode instead of starting the application.
#define SETUP_BUTTON_PIN 0
#define SETUP_BUTTON_ACTIVE_LEVEL LOW
#define SETUP_BUTTON_PULL_MODE INPUT_PULLUP
#define SETUP_BUTTON_DEBOUNCE_MS 50

// ESP32-S3-DevKitC-1 onboard RGB LED connection; reserved, not used by rover firmware.
#define BOARD_RGB_LED_PIN 48

// Temporary Setup AP & Captive Portal
#define SETUP_AP_SSID_PREFIX "GORKHE-SETUP"
#define SETUP_AP_IP "192.168.4.1"
#define SETUP_AP_TIMEOUT_MS 600000
#define FIRMWARE_VERSION "1.1.3-s3"
#define BOARD_VARIANT "ESP32-S3-N16R8"
