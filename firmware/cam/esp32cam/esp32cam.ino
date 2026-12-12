// Camera firmware is intentionally disabled until the final activation setting is chosen.
// Board: AI-Thinker ESP32-CAM.

#define CAMERA_ENABLED_BUILD false

#if CAMERA_ENABLED_BUILD
#include "esp_camera.h"
#include <WiFi.h>
#include <WebServer.h>

#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27
#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

void setup() {
  Serial.begin(115200);
  // Wi-Fi and live stream credentials must be configured here before enabling build.
}

void loop() {}
#else
void setup() {
  Serial.begin(115200);
  Serial.println("ESP32-CAM firmware disabled: set CAMERA_ENABLED_BUILD to true only after credentials and pins are verified.");
}
void loop() {
  delay(1000);
}
#endif
