#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <ESP32Servo.h>

#include "config.h"
#include "setup_portal.h"
#include "speaker_playback.h"
#include "robot_face.h"

static DHT dht(DHT_PIN, DHT_TYPE);
static Servo scannerServo;
static SetupPortalManager setupPortal;
static SpeakerPlaybackManager speakerManager;
static RobotFaceDisplayManager robotFace;
static unsigned long lastTelemetryMs = 0;
static unsigned long lastHeartbeatMs = 0;
static volatile unsigned long lastControllerContactMs = 0;
static unsigned long lastMusicPollMs = 0;
static volatile bool speakerStreamActive = false;
static volatile bool microphoneTaskActive = false;
static volatile bool voiceProcessingActive = false;
static TaskHandle_t speakerStreamTaskHandle = nullptr;
static volatile bool emergencyStopped = false;
static bool dhtReady = false;
static bool sensorTaskActive = false;
static bool servoDriverReady = false;
static const char* volatile currentMovement = "STOP";
static portMUX_TYPE motorMux = portMUX_INITIALIZER_UNLOCKED;

struct SensorSnapshot {
  float temperatureC = NAN;
  float humidityPercent = NAN;
  float distanceCm = NAN;
  int leftIr = -1;
  int rightIr = -1;
  unsigned long sampledAtMs = 0;
  bool sampled = false;
  bool dhtValid = false;
  bool ultrasonicValid = false;
};

static SensorSnapshot sensorSnapshot;
static portMUX_TYPE sensorMux = portMUX_INITIALIZER_UNLOCKED;

static void populateSetupPortalStatus(JsonDocument& doc) {
  SensorSnapshot snapshot;
  portENTER_CRITICAL(&sensorMux);
  snapshot = sensorSnapshot;
  portEXIT_CRITICAL(&sensorMux);

  doc["wifi_connected"] = WiFi.status() == WL_CONNECTED;
  doc["station_ip"] = WiFi.status() == WL_CONNECTED ? WiFi.localIP().toString() : "";
  doc["setup_ap_clients"] = WiFi.softAPgetStationNum();
  doc["sensor_task_active"] = sensorTaskActive;
  doc["dht_initialized"] = dhtReady;
  doc["dht_valid"] = snapshot.dhtValid;
  doc["ultrasonic_valid"] = snapshot.ultrasonicValid;
  doc["sensor_sampled"] = snapshot.sampled;
  doc["sensor_age_ms"] = snapshot.sampled ? millis() - snapshot.sampledAtMs : 0;
  if (snapshot.dhtValid) {
    doc["temperature_c"] = snapshot.temperatureC;
    doc["humidity_percent"] = snapshot.humidityPercent;
  }
  if (snapshot.ultrasonicValid) {
    doc["distance_cm"] = snapshot.distanceCm;
  }
  doc["left_ir_raw"] = snapshot.leftIr;
  doc["right_ir_raw"] = snapshot.rightIr;
}

static bool validPin(int pin) {
  return pin >= 0;
}

static bool motorPinsConfigured() {
  return validPin(MOTOR_IN1_PIN) && validPin(MOTOR_IN2_PIN) &&
         validPin(MOTOR_IN3_PIN) && validPin(MOTOR_IN4_PIN) &&
         validPin(MOTOR_ENABLE_A_PIN) && validPin(MOTOR_ENABLE_B_PIN) &&
         MOTOR_SPECS_CONFIRMED && MOTOR_POWER_CONFIRMED;
}

static bool servoConfigured() {
  return validPin(SERVO_PIN) && SERVO_MODEL_CONFIRMED && SERVO_POWER_CONFIRMED;
}

static bool moveServoOnCommand(int degrees) {
  if (!servoConfigured()) return false;
  if (!servoDriverReady) {
    scannerServo.setPeriodHertz(50);
    if (scannerServo.attach(SERVO_PIN) <= 0) {
      Serial.println("Servo driver could not attach after an explicit servo command.");
      return false;
    }
    servoDriverReady = true;
  }
  scannerServo.write(degrees);
  return true;
}

static void addApiAuthorization(HTTPClient& http) {
  const String token = setupPortal.apiToken();
  if (token.length() > 0) http.addHeader("Authorization", String("Bearer ") + token);
}

static void stopMotorsUnsafe() {
  currentMovement = emergencyStopped ? "EMERGENCY_STOP" : "STOP";
  if (!motorPinsConfigured()) return;
  digitalWrite(MOTOR_IN1_PIN, LOW);
  digitalWrite(MOTOR_IN2_PIN, LOW);
  digitalWrite(MOTOR_IN3_PIN, LOW);
  digitalWrite(MOTOR_IN4_PIN, LOW);
  if (validPin(MOTOR_ENABLE_A_PIN)) analogWrite(MOTOR_ENABLE_A_PIN, 0);
  if (validPin(MOTOR_ENABLE_B_PIN)) analogWrite(MOTOR_ENABLE_B_PIN, 0);
}

static void stopMotors() {
  portENTER_CRITICAL(&motorMux);
  stopMotorsUnsafe();
  portEXIT_CRITICAL(&motorMux);
}

static void emergencyStopNow() {
  portENTER_CRITICAL(&motorMux);
  emergencyStopped = true;
  stopMotorsUnsafe();
  portEXIT_CRITICAL(&motorMux);
}

static float readDistanceCm() {
  if (!validPin(HCSR04_TRIG_PIN) || !validPin(HCSR04_ECHO_PIN)) return NAN;
  digitalWrite(HCSR04_TRIG_PIN, LOW);
  delayMicroseconds(3);
  digitalWrite(HCSR04_TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(HCSR04_TRIG_PIN, LOW);
  unsigned long duration = pulseIn(HCSR04_ECHO_PIN, HIGH, 30000UL);
  if (duration == 0) return NAN;
  const float distanceCm = duration / 58.0f;
  if (!isfinite(distanceCm) || distanceCm < 2.0f || distanceCm > 400.0f) {
    return NAN;
  }
  return distanceCm;
}

static void configureOutputs() {
  if (motorPinsConfigured()) {
    pinMode(MOTOR_IN1_PIN, OUTPUT);
    pinMode(MOTOR_IN2_PIN, OUTPUT);
    pinMode(MOTOR_IN3_PIN, OUTPUT);
    pinMode(MOTOR_IN4_PIN, OUTPUT);
  }
  if (validPin(MOTOR_ENABLE_A_PIN)) pinMode(MOTOR_ENABLE_A_PIN, OUTPUT);
  if (validPin(MOTOR_ENABLE_B_PIN)) pinMode(MOTOR_ENABLE_B_PIN, OUTPUT);
  if (validPin(HCSR04_TRIG_PIN)) pinMode(HCSR04_TRIG_PIN, OUTPUT);
  if (validPin(HCSR04_ECHO_PIN)) pinMode(HCSR04_ECHO_PIN, INPUT);
  if (validPin(IR_LEFT_PIN)) pinMode(IR_LEFT_PIN, INPUT);
  if (validPin(IR_RIGHT_PIN)) pinMode(IR_RIGHT_PIN, INPUT);
  stopMotors();
}

static void sampleSensors() {
  SensorSnapshot sample;
  sample.sampled = true;
  sample.sampledAtMs = millis();

  if (dhtReady) {
    const float temperature = dht.readTemperature();
    const float humidity = dht.readHumidity();
    if (isfinite(temperature) && temperature >= 0.0f && temperature <= 50.0f &&
        isfinite(humidity) && humidity >= 0.0f && humidity <= 100.0f) {
      sample.temperatureC = temperature;
      sample.humidityPercent = humidity;
      sample.dhtValid = true;
    }
  }

  sample.distanceCm = readDistanceCm();
  sample.ultrasonicValid = isfinite(sample.distanceCm);
  if (validPin(IR_LEFT_PIN)) sample.leftIr = digitalRead(IR_LEFT_PIN);
  if (validPin(IR_RIGHT_PIN)) sample.rightIr = digitalRead(IR_RIGHT_PIN);

  portENTER_CRITICAL(&sensorMux);
  sensorSnapshot = sample;
  portEXIT_CRITICAL(&sensorMux);
}

static void sensorSamplingTask(void*) {
  sensorTaskActive = true;
  for (;;) {
    sampleSensors();
    vTaskDelay(pdMS_TO_TICKS(2000));
  }
}

static void sendTelemetry() {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  http.setConnectTimeout(500);
  http.setTimeout(700);
  http.begin(setupPortal.backendUrl() + "/api/telemetry");
  http.addHeader("Content-Type", "application/json");
  addApiAuthorization(http);

  JsonDocument doc;
  SensorSnapshot sensors;
  portENTER_CRITICAL(&sensorMux);
  sensors = sensorSnapshot;
  portEXIT_CRITICAL(&sensorMux);
  robotFace.updateSensorReadings(
      sensors.temperatureC,
      sensors.humidityPercent,
      sensors.distanceCm,
      sensors.dhtValid,
      sensors.ultrasonicValid,
      sensors.leftIr,
      sensors.rightIr);
  if (sensors.dhtValid) {
    doc["temperature_c"] = sensors.temperatureC;
    doc["humidity_percent"] = sensors.humidityPercent;
  } else {
    doc["temperature_c"] = nullptr;
    doc["humidity_percent"] = nullptr;
  }
  if (sensors.ultrasonicValid) doc["distance_cm"] = sensors.distanceCm;
  else doc["distance_cm"] = nullptr;
  if (sensors.leftIr >= 0) doc["left_ir"] = sensors.leftIr;
  else doc["left_ir"] = nullptr;
  if (sensors.rightIr >= 0) doc["right_ir"] = sensors.rightIr;
  else doc["right_ir"] = nullptr;
  doc["sensor_sampled"] = sensors.sampled;
  doc["sensor_sampled_at_ms"] = sensors.sampledAtMs;
  doc["dht_reading_valid"] = sensors.dhtValid;
  doc["ultrasonic_reading_valid"] = sensors.ultrasonicValid;
  doc["left_ir_active_level"] = IR_LEFT_ACTIVE_LEVEL;
  doc["right_ir_active_level"] = IR_RIGHT_ACTIVE_LEVEL;
  doc["ir_sensor_type"] = IR_SENSOR_TYPE;
  doc["emergency_stopped"] = emergencyStopped;
  doc["movement"] = currentMovement;
  doc["servo_configured"] = servoConfigured();
  doc["servo_driver_ready"] = servoDriverReady;
  doc["motor_configured"] = motorPinsConfigured();
  doc["display_driver_ready"] = robotFace.isReady();
  doc["display_initialization_attempted"] = robotFace.initializationAttempted();
  doc["display_type"] = robotFace.displayType();
  doc["oled_configured"] = robotFace.displayType() == DISPLAY_TYPE_OLED && robotFace.isReady();
  doc["tft_configured"] = robotFace.displayType() == DISPLAY_TYPE_TFT && robotFace.isReady();
  doc["dht_configured"] = dhtReady;
  doc["ultrasonic_configured"] = validPin(HCSR04_TRIG_PIN) && validPin(HCSR04_ECHO_PIN);
  doc["left_ir_configured"] = validPin(IR_LEFT_PIN);
  doc["right_ir_configured"] = validPin(IR_RIGHT_PIN);
  doc["microphone_configured"] = speakerManager.isMicrophoneConfigured();
  doc["microphone_pins_configured"] = validPin(I2S_MIC_BCLK_PIN) && validPin(I2S_MIC_LRC_PIN) && validPin(I2S_MIC_DIN_PIN);
  doc["microphone_capture_active"] = microphoneTaskActive;
  doc["microphone_signal_detected"] = speakerManager.microphoneSignalDetected();
  doc["microphone_capture_error_code"] = speakerManager.microphoneCaptureErrorCode();
  doc["i2s_initialization_error_code"] = speakerManager.initializationErrorCode();
  doc["i2s_audio_initialized"] = speakerManager.isInitialized();
  doc["speaker_configured"] = speakerManager.isInitialized() && speakerManager.isConfigured();
  doc["speaker_pins_configured"] = validPin(I2S_SPK_BCLK_PIN) && validPin(I2S_SPK_LRC_PIN) && validPin(I2S_SPK_DOUT_PIN);
  doc["sensor_task_active"] = sensorTaskActive;
  doc["setup_button_configured"] = validPin(SETUP_BUTTON_PIN);
  doc["setup_mode"] = setupPortal.isSetupMode();
  doc["firmware_version"] = FIRMWARE_VERSION;
  doc["board_variant"] = BOARD_VARIANT;

  String body;
  serializeJson(doc, body);
  int status = http.POST(body);
  http.end();
  if (status <= 0) Serial.printf("Telemetry HTTP error: %s\n", http.errorToString(status).c_str());
}

static void setMotorPinsUnsafe(bool in1, bool in2, bool in3, bool in4, int speed) {
  if (!motorPinsConfigured() || emergencyStopped || setupPortal.isSetupMode()) {
    stopMotorsUnsafe();
    return;
  }
  digitalWrite(MOTOR_IN1_PIN, in1);
  digitalWrite(MOTOR_IN2_PIN, in2);
  digitalWrite(MOTOR_IN3_PIN, in3);
  digitalWrite(MOTOR_IN4_PIN, in4);
  int pwm = constrain(speed, 0, MOTOR_MAX_SPEED) * 255 / 100;
  if (validPin(MOTOR_ENABLE_A_PIN)) analogWrite(MOTOR_ENABLE_A_PIN, pwm);
  if (validPin(MOTOR_ENABLE_B_PIN)) analogWrite(MOTOR_ENABLE_B_PIN, pwm);
}

static void executeAction(const char* action, int speed, const char* value) {
  if (strcmp(action, "DISPLAY_EXPRESSION") == 0) {
    if (!robotFace.isReady() || setupPortal.isSetupMode() || emergencyStopped) return;
    if (strcmp(value, "IDLE") == 0) robotFace.setExpression(EXPR_IDLE);
    else if (strcmp(value, "LISTENING") == 0) robotFace.setExpression(EXPR_LISTENING);
    else if (strcmp(value, "THINKING") == 0) robotFace.setExpression(EXPR_THINKING);
    else if (strcmp(value, "SPEAKING") == 0) robotFace.setExpression(EXPR_SPEAKING);
    else if (strcmp(value, "HAPPY") == 0) robotFace.setExpression(EXPR_HAPPY);
    else if (strcmp(value, "CONFUSED") == 0) robotFace.setExpression(EXPR_CONFUSED);
    else if (strcmp(value, "SURPRISED") == 0) robotFace.setExpression(EXPR_SURPRISED);
    else if (strcmp(value, "SLEEPING") == 0) robotFace.setExpression(EXPR_SLEEPING);
    else if (strcmp(value, "ERROR") == 0) robotFace.setExpression(EXPR_ERROR);
    else if (strcmp(value, "MUSIC") == 0) robotFace.setExpression(EXPR_MUSIC);
    else if (strcmp(value, "SEARCHING") == 0) robotFace.setExpression(EXPR_SEARCHING);
    else if (strcmp(value, "SUCCESS") == 0) robotFace.setExpression(EXPR_SUCCESS);
    else if (strcmp(value, "ESTOP") == 0 && emergencyStopped) robotFace.setExpression(EXPR_ESTOP);
  } else if (strcmp(action, "DISPLAY_SCREEN") == 0) {
    if (!robotFace.isReady() || setupPortal.isSetupMode()) return;
    if (strcmp(value, "FACE") == 0) robotFace.setScreen(SCREEN_FACE);
    else if (strcmp(value, "MUSIC_PLAYER") == 0) robotFace.setScreen(SCREEN_MUSIC_PLAYER);
    else if (strcmp(value, "STATUS") == 0) robotFace.setScreen(SCREEN_STATUS);
    else if (strcmp(value, "SENSORS") == 0) robotFace.setScreen(SCREEN_SENSORS);
    else if (strcmp(value, "WEATHER") == 0) robotFace.setScreen(SCREEN_WEATHER);
    else if (strcmp(value, "TIME") == 0) robotFace.setScreen(SCREEN_TIME);
    else if (strcmp(value, "AI_ASSISTANT") == 0) robotFace.setScreen(SCREEN_AI_ASSISTANT);
    else if (strcmp(value, "WIFI_STATUS") == 0) robotFace.setScreen(SCREEN_WIFI_STATUS);
    else if (strcmp(value, "NOTIFICATIONS") == 0) robotFace.setScreen(SCREEN_NOTIFICATIONS);
  } else if (strcmp(action, "EMERGENCY_STOP") == 0) {
    emergencyStopNow();
  } else if (strcmp(action, "STOP") == 0) {
    portENTER_CRITICAL(&motorMux);
    emergencyStopped = false;
    stopMotorsUnsafe();
    portEXIT_CRITICAL(&motorMux);
  } else if (setupPortal.isSetupMode() || emergencyStopped) {
    stopMotors();
  } else if (strcmp(action, "FORWARD") == 0) {
    portENTER_CRITICAL(&motorMux);
    currentMovement = "FORWARD";
    setMotorPinsUnsafe(HIGH, LOW, HIGH, LOW, speed);
    portEXIT_CRITICAL(&motorMux);
  } else if (strcmp(action, "BACKWARD") == 0) {
    portENTER_CRITICAL(&motorMux);
    currentMovement = "BACKWARD";
    setMotorPinsUnsafe(LOW, HIGH, LOW, HIGH, speed);
    portEXIT_CRITICAL(&motorMux);
  } else if (strcmp(action, "LEFT") == 0) {
    portENTER_CRITICAL(&motorMux);
    currentMovement = "LEFT";
    setMotorPinsUnsafe(LOW, HIGH, HIGH, LOW, speed);
    portEXIT_CRITICAL(&motorMux);
  } else if (strcmp(action, "RIGHT") == 0) {
    portENTER_CRITICAL(&motorMux);
    currentMovement = "RIGHT";
    setMotorPinsUnsafe(HIGH, LOW, LOW, HIGH, speed);
    portEXIT_CRITICAL(&motorMux);
  } else if (servoConfigured() && strcmp(action, "SERVO_LEFT") == 0) {
    moveServoOnCommand(30);
  } else if (servoConfigured() && strcmp(action, "SERVO_CENTER") == 0) {
    moveServoOnCommand(90);
  } else if (servoConfigured() && strcmp(action, "SERVO_RIGHT") == 0) {
    moveServoOnCommand(150);
  }
}

static void pollControllerCommands() {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  http.setConnectTimeout(500);
  http.setTimeout(500);
  http.begin(setupPortal.backendUrl() + "/api/controller/pending");
  addApiAuthorization(http);
  int status = http.GET();
  if (status == 200) {
    lastControllerContactMs = millis();
    JsonDocument doc;
    DeserializationError error = deserializeJson(doc, http.getStream());
    if (!error) {
      for (JsonObject command : doc["commands"].as<JsonArray>()) {
        const char* action = command["action"] | "";
        int speed = command["speed"] | 0;
        const char* value = command["value"] | "";
        executeAction(action, speed, value);
      }
    }
  }
  http.end();
}

static void speakerStreamTask(void*) {
  speakerManager.streamFromBackend(setupPortal.backendUrl(), setupPortal.apiToken());
  speakerStreamActive = false;
  speakerStreamTaskHandle = nullptr;
  vTaskDelete(nullptr);
}

static void pollMusicPlayback() {
  if (!speakerManager.isConfigured() || WiFi.status() != WL_CONNECTED ||
      voiceProcessingActive) return;
  HTTPClient http;
  http.setConnectTimeout(400);
  http.setTimeout(500);
  http.begin(setupPortal.backendUrl() + "/api/music/state");
  addApiAuthorization(http);
  const int status = http.GET();
  bool playing = false;
  if (status == 200) {
    JsonDocument doc;
    if (deserializeJson(doc, http.getStream()) == DeserializationError::Ok) {
      playing = doc["is_playing"] | false;
    }
  }
  http.end();
  if (playing && !speakerStreamActive) {
    speakerStreamActive = true;
    BaseType_t created = xTaskCreatePinnedToCore(
        speakerStreamTask, "gorkhe_audio", 8192, nullptr, 1,
        &speakerStreamTaskHandle, 0);
    if (created != pdPASS) {
      speakerStreamActive = false;
      speakerStreamTaskHandle = nullptr;
      Serial.println("Audio stream task could not start; playback output unavailable.");
    }
  }
}

static void microphoneCaptureTask(void*) {
  microphoneTaskActive = true;
  String conversationId;
  for (;;) {
    if (!speakerManager.isInitialized() ||
        !speakerManager.isMicrophoneConfigured() ||
        setupPortal.isSetupMode() ||
        WiFi.status() != WL_CONNECTED ||
        speakerStreamActive ||
        voiceProcessingActive) {
      vTaskDelay(pdMS_TO_TICKS(50));
      continue;
    }

    std::vector<int16_t> pcm;
    if (!speakerManager.captureSpeech(pcm, &speakerStreamActive)) continue;
    voiceProcessingActive = true;
    const String audioUrl = speakerManager.sendSpeech(
        setupPortal.backendUrl(), setupPortal.apiToken(), pcm, conversationId);
    if (audioUrl.length() > 0) {
      speakerManager.streamPcmUrl(
          setupPortal.backendUrl(), setupPortal.apiToken(), audioUrl);
    }
    voiceProcessingActive = false;
    vTaskDelay(pdMS_TO_TICKS(50));
  }
}

static void controllerNetworkTask(void*) {
  for (;;) {
    if (setupPortal.isSetupMode() || WiFi.status() != WL_CONNECTED) {
      vTaskDelay(pdMS_TO_TICKS(100));
      continue;
    }
    const unsigned long now = millis();
    if (now - lastHeartbeatMs >= 250) {
      lastHeartbeatMs = now;
      pollControllerCommands();
    }
    if (now - lastTelemetryMs >= 1000) {
      lastTelemetryMs = now;
      sendTelemetry();
    }
    if (now - lastMusicPollMs >= 1000) {
      lastMusicPollMs = now;
      pollMusicPlayback();
    }
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}

void setup() {
  Serial.begin(115200);
  configureOutputs();

  if (validPin(DHT_PIN)) {
    dht.begin();
    dhtReady = true;
  }
  const bool audioReady = speakerManager.begin();
  robotFace.begin();

  setupPortal.setStatusProvider(populateSetupPortalStatus);
  setupPortal.begin();
  WiFi.mode(WIFI_STA);
  lastControllerContactMs = millis();
  if (setupPortal.wifiSsid() != "CONFIGURE_ME" && setupPortal.wifiSsid().length() > 0) {
    WiFi.begin(setupPortal.wifiSsid().c_str(), setupPortal.wifiPassword().c_str());
  } else {
    Serial.println("Wi-Fi not configured. Press and release the onboard BOOT button to enter setup mode.");
  }
  if (audioReady && speakerManager.isMicrophoneConfigured()) {
    const BaseType_t created = xTaskCreatePinnedToCore(
        microphoneCaptureTask, "gorkhe_mic", 8192, nullptr, 1, nullptr, 1);
    if (created != pdPASS) {
      microphoneTaskActive = false;
      Serial.println("Microphone capture task could not start.");
    }
  }
  const BaseType_t sensorTaskCreated = xTaskCreatePinnedToCore(
      sensorSamplingTask, "gorkhe_sensors", 4096, nullptr, 1, nullptr, 1);
  if (sensorTaskCreated != pdPASS) {
    sensorTaskActive = false;
    Serial.println("Sensor sampling task could not start.");
  }
  xTaskCreatePinnedToCore(controllerNetworkTask, "gorkhe_net", 8192, nullptr, 1, nullptr, 0);
}

static void onEnterSetupMode() {
  emergencyStopNow();
  Serial.println("Safety stop latched while entering setup mode; explicit reset required after exit.");
  robotFace.showSetupScreen(setupPortal.apSsid(), setupPortal.apPassword(),
                            setupPortal.approvalCode(),
                            String("http://") + setupPortal.apIp() + "/");
}

static void onExitSetupMode() {
  robotFace.hideSetupScreen();
  lastControllerContactMs = millis();
}

void loop() {
  static bool setupModeWasActive = false;
  setupPortal.pollButton(onEnterSetupMode, onExitSetupMode);
  const bool setupModeActive = setupPortal.isSetupMode();
  if (setupModeWasActive && !setupModeActive) {
    onExitSetupMode();
  }
  setupModeWasActive = setupModeActive;

  if (setupModeActive) {
    stopMotors();
    delay(10);
    return;
  }

  if (WiFi.status() != WL_CONNECTED) {
    emergencyStopNow();
  }

  if (WiFi.status() == WL_CONNECTED &&
      millis() - lastControllerContactMs > CONTROLLER_TIMEOUT_MS) {
    emergencyStopNow();
  }
  if (emergencyStopped) {
    stopMotors();
    robotFace.setExpression(EXPR_ESTOP);
  }

  robotFace.updateHardwareStatus(
      WiFi.status() == WL_CONNECTED,
      speakerManager.isMicrophoneConfigured(),
      speakerManager.isInitialized() && speakerManager.isConfigured());
  robotFace.updateAnimation();
  delay(10);
}
