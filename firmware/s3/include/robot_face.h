#pragma once

#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Adafruit_ILI9341.h>
#include <Wire.h>
#include <SPI.h>
#include "config.h"

// Expressions
enum RobotExpression {
  EXPR_IDLE = 0,
  EXPR_LISTENING,
  EXPR_THINKING,
  EXPR_SPEAKING,
  EXPR_HAPPY,
  EXPR_CONFUSED,
  EXPR_SURPRISED,
  EXPR_SLEEPING,
  EXPR_ERROR,
  EXPR_MUSIC,
  EXPR_SEARCHING,
  EXPR_SUCCESS,
  EXPR_ESTOP
};

// Display Screens
enum DisplayScreen {
  SCREEN_FACE = 0,
  SCREEN_MUSIC_PLAYER,
  SCREEN_STATUS,
  SCREEN_SENSORS,
  SCREEN_WEATHER,
  SCREEN_TIME,
  SCREEN_AI_ASSISTANT,
  SCREEN_WIFI_STATUS,
  SCREEN_NOTIFICATIONS
};

// Eye styles
enum EyeShapeStyle {
  EYE_ROUND = 0,
  EYE_CYBER_HEX,
  EYE_SLIT_VIPER,
  EYE_TECH_RECT
};

struct FaceConfig {
  int eyeWidth = 24;
  int eyeHeight = 28;
  int eyeSpacing = 16;
  int pupilRadius = 6;
  EyeShapeStyle shape = EYE_ROUND;
  uint16_t primaryColor = 0x07FF; // Cyan (TFT) or White (OLED)
  uint16_t secondaryColor = 0x001F; // Blue (TFT)
  int animSpeedMs = 40;
  bool glowEnabled = true;
};

struct MusicDisplayInfo {
  String title = "No song playing";
  String artist = "Idle";
  bool isPlaying = false;
  bool isPaused = false;
  float progressSec = 0;
  int totalSec = 0;
  int volume = 70;
  uint8_t visualizerLevels[8] = {0};
};

class RobotFaceDisplayManager {
 public:
  RobotFaceDisplayManager() {}

  bool begin() {
    initializationAttempted_ = true;
    activeDisplayType_ = DISPLAY_TYPE;
    if (activeDisplayType_ == DISPLAY_TYPE_NONE) {
      Serial.println("Display disabled by config.");
      return false;
    }

    if (activeDisplayType_ == DISPLAY_TYPE_OLED) {
      Wire.begin(OLED_SDA_PIN, OLED_SCL_PIN);
      oled_ = new Adafruit_SSD1306(OLED_WIDTH, OLED_HEIGHT, &Wire, -1);
      if (!oled_->begin(SSD1306_SWITCHCAPVCC, OLED_I2C_ADDR)) {
        Serial.println("SSD1306 OLED init failed. Running in headless mode.");
        delete oled_;
        oled_ = nullptr;
        isReady_ = false;
        return false;
      }
      gfx_ = oled_;
      displayWidth_ = OLED_WIDTH;
      displayHeight_ = OLED_HEIGHT;
      faceCfg_.eyeWidth = 18;
      faceCfg_.eyeHeight = 22;
      faceCfg_.eyeSpacing = 16;
      faceCfg_.pupilRadius = 4;
      faceCfg_.primaryColor = SSD1306_WHITE;
      oled_->clearDisplay();
      oled_->display();
      isReady_ = true;
      Serial.println("OLED display initialized successfully.");
      return true;
    }

    if (activeDisplayType_ == DISPLAY_TYPE_TFT) {
      if (TFT_CS_PIN < 0 || TFT_DC_PIN < 0 || TFT_SCLK_PIN < 0 ||
          TFT_MOSI_PIN < 0 || TFT_MISO_PIN < 0) {
        Serial.println("TFT SPI pins not configured.");
        isReady_ = false;
        return false;
      }
      SPI.begin(TFT_SCLK_PIN, TFT_MISO_PIN, TFT_MOSI_PIN, TFT_CS_PIN);
      tft_ = new Adafruit_ILI9341(TFT_CS_PIN, TFT_DC_PIN, TFT_RST_PIN);
      tft_->begin();
      tft_->setRotation(TFT_ROTATION);
      if (TFT_BACKLIGHT_PIN >= 0) {
        pinMode(TFT_BACKLIGHT_PIN, OUTPUT);
        digitalWrite(TFT_BACKLIGHT_PIN, HIGH);
      }
      gfx_ = tft_;
      displayWidth_ = tft_->width();
      displayHeight_ = tft_->height();
      tft_->setTextWrap(false);
      faceCfg_.eyeWidth = 72;
      faceCfg_.eyeHeight = 56;
      faceCfg_.eyeSpacing = 40;
      faceCfg_.pupilRadius = 9;
      faceCfg_.shape = EYE_SLIT_VIPER;
      faceCfg_.animSpeedMs = 75;
      tft_->fillScreen(0x0000); // Black
      isReady_ = true;
      Serial.println("TFT display initialized successfully.");
      return true;
    }

    return false;
  }

  void setExpression(RobotExpression expr) {
    if (currentExpr_ != expr) {
      currentExpr_ = expr;
      lastExprChangeMs_ = millis();
    }
  }

  RobotExpression getExpression() const { return currentExpr_; }

  void setScreen(DisplayScreen screen) {
    currentScreen_ = screen;
  }

  DisplayScreen getScreen() const { return currentScreen_; }

  bool isReady() const { return isReady_; }
  bool initializationAttempted() const { return initializationAttempted_; }
  int displayType() const { return activeDisplayType_; }

  void updateHardwareStatus(bool wifiConnected, bool microphoneReady,
                            bool speakerReady) {
    wifiConnected_ = wifiConnected;
    microphoneReady_ = microphoneReady;
    speakerReady_ = speakerReady;
  }

  void updateSensorReadings(float temperatureC, float humidityPercent,
                            float distanceCm, bool dhtValid,
                            bool ultrasonicValid, int leftIr, int rightIr) {
    temperatureC_ = temperatureC;
    humidityPercent_ = humidityPercent;
    distanceCm_ = distanceCm;
    dhtReadingValid_ = dhtValid;
    ultrasonicReadingValid_ = ultrasonicValid;
    leftIrReading_ = leftIr;
    rightIrReading_ = rightIr;
  }

  void showSetupScreen(const String& ssid, const String& password,
                       const String& approvalCode, const String& portalUrl) {
    if (!isReady_ || activeDisplayType_ != DISPLAY_TYPE_TFT || tft_ == nullptr) return;
    setupScreenVisible_ = true;
    tft_->fillScreen(0x0000);
    gfx_->setTextColor(0x07FF);
    gfx_->setTextSize(2);
    gfx_->setCursor(8, 8);
    gfx_->print("GORKHE SETUP");
    gfx_->drawFastHLine(8, 32, 224, 0x07FF);

    gfx_->setTextColor(0xFFFF);
    gfx_->setTextSize(1);
    gfx_->setCursor(8, 42);
    gfx_->print("Connect to Wi-Fi:");
    gfx_->setTextSize(2);
    gfx_->setCursor(8, 54);
    gfx_->print(ssid);

    gfx_->setTextSize(1);
    gfx_->setCursor(8, 80);
    gfx_->print("Wi-Fi password:");
    gfx_->setTextSize(2);
    gfx_->setCursor(8, 92);
    gfx_->print(password);

    gfx_->setTextSize(1);
    gfx_->setCursor(8, 120);
    gfx_->print("Portal:");
    gfx_->setTextSize(2);
    gfx_->setCursor(8, 132);
    gfx_->print(portalUrl);

    gfx_->setTextSize(1);
    gfx_->setCursor(8, 158);
    gfx_->print("Approval code:");
    gfx_->setTextSize(2);
    gfx_->setCursor(8, 170);
    gfx_->print(approvalCode);

    gfx_->setTextSize(1);
    gfx_->setCursor(8, 210);
    gfx_->print("Setup exits after 10 min");
  }

  void hideSetupScreen() {
    if (!setupScreenVisible_) return;
    setupScreenVisible_ = false;
    if (isReady_ && gfx_ != nullptr) gfx_->fillScreen(0x0000);
  }

  void updateVoiceAmplitude(float micLevel) {
    micAmplitude_ = micLevel;
    if (micLevel > 0.15f && currentExpr_ == EXPR_IDLE) {
      setExpression(EXPR_LISTENING);
    }
  }

  void updateSpeakerAmplitude(float spkLevel) {
    speakerAmplitude_ = spkLevel;
    if (spkLevel > 0.05f && currentExpr_ == EXPR_IDLE) {
      setExpression(EXPR_SPEAKING);
    }
  }

  void updateMusicInfo(const String& title, const String& artist, bool isPlaying, bool isPaused, float progress, int volume) {
    musicInfo_.title = title;
    musicInfo_.artist = artist;
    musicInfo_.isPlaying = isPlaying;
    musicInfo_.isPaused = isPaused;
    musicInfo_.progressSec = progress;
    musicInfo_.volume = volume;

    if (isPlaying && !isPaused && speakerAmplitude_ > 0.01f && currentExpr_ != EXPR_ESTOP) {
      setExpression(EXPR_MUSIC);
    }
    if (!isPlaying || isPaused) {
      if (currentExpr_ == EXPR_MUSIC) setExpression(EXPR_IDLE);
    }
  }

  void updateAnimation() {
    if (!isReady_ || gfx_ == nullptr || setupScreenVisible_) return;

    unsigned long now = millis();
    if (now - lastRenderMs_ < (unsigned long)faceCfg_.animSpeedMs) {
      return; // Non-blocking frame throttle
    }
    lastRenderMs_ = now;

    // Auto-blink timing
    if (now - lastBlinkMs_ > nextBlinkIntervalMs_) {
      isBlinking_ = true;
      blinkStartMs_ = now;
      lastBlinkMs_ = now;
      nextBlinkIntervalMs_ = 3800;
    }
    if (isBlinking_ && (now - blinkStartMs_ > 150)) {
      isBlinking_ = false;
    }

    // Subtle deterministic idle gaze; task expressions only move for their state.
    if (currentExpr_ == EXPR_IDLE) {
      lookOffsetX_ = (int)(sin(now / 1900.0f) * 2.0f);
      lookOffsetY_ = 0;
    } else if (currentExpr_ != EXPR_THINKING) {
      lookOffsetX_ = 0;
      lookOffsetY_ = 0;
    }

    // Playback state alone is not audio data. Keep bars still until measured
    // amplitudes are supplied by an actual audio pipeline.
    if (!musicInfo_.isPlaying || musicInfo_.isPaused || speakerAmplitude_ <= 0.01f) {
      for (int i = 0; i < 8; ++i) musicInfo_.visualizerLevels[i] = 0;
    }

    // Render the selected page using only values supplied by the device sensors.
    if (activeDisplayType_ == DISPLAY_TYPE_OLED && oled_) {
      oled_->clearDisplay();
      renderCurrentScreen(false, now);
      oled_->display();
    } else if (activeDisplayType_ == DISPLAY_TYPE_TFT && tft_) {
      tft_->fillScreen(0x0000);
      renderCurrentScreen(true, now);
    }
  }

  FaceConfig& config() { return faceCfg_; }

 private:
  int activeDisplayType_ = DISPLAY_TYPE_NONE;
  Adafruit_GFX* gfx_ = nullptr;
  Adafruit_SSD1306* oled_ = nullptr;
  Adafruit_ILI9341* tft_ = nullptr;
  int displayWidth_ = 128;
  int displayHeight_ = 64;
  bool isReady_ = false;
  bool initializationAttempted_ = false;
  bool setupScreenVisible_ = false;
  bool wifiConnected_ = false;
  bool microphoneReady_ = false;
  bool speakerReady_ = false;
  float temperatureC_ = 0.0f;
  float humidityPercent_ = 0.0f;
  float distanceCm_ = 0.0f;
  bool dhtReadingValid_ = false;
  bool ultrasonicReadingValid_ = false;
  int leftIrReading_ = -1;
  int rightIrReading_ = -1;

  RobotExpression currentExpr_ = EXPR_IDLE;
  DisplayScreen currentScreen_ = SCREEN_FACE;
  FaceConfig faceCfg_;
  MusicDisplayInfo musicInfo_;

  unsigned long lastRenderMs_ = 0;
  unsigned long lastExprChangeMs_ = 0;
  unsigned long lastBlinkMs_ = 0;
  unsigned long blinkStartMs_ = 0;
  unsigned long nextBlinkIntervalMs_ = 3500;
  bool isBlinking_ = false;

  unsigned long lastLookChangeMs_ = 0;
  unsigned long nextLookIntervalMs_ = 2500;
  int lookOffsetX_ = 0;
  int lookOffsetY_ = 0;

  float micAmplitude_ = 0.0f;
  float speakerAmplitude_ = 0.0f;

  uint16_t faceColor(unsigned long now) const {
    if (currentExpr_ == EXPR_ERROR || currentExpr_ == EXPR_ESTOP) return 0xF800;
    if (activeDisplayType_ != DISPLAY_TYPE_TFT) return faceCfg_.primaryColor;

    static const uint16_t colors[] = {0x07FF, 0x001F, 0xF81F, 0xFFE0};
    return colors[(now / 900UL) % (sizeof(colors) / sizeof(colors[0]))];
  }

  void renderTftFaceStatus(unsigned long now) {
    const uint16_t accent = faceColor(now);
    gfx_->drawFastHLine(8, 24, displayWidth_ - 16, accent);
    gfx_->setTextSize(1);
    gfx_->setTextColor(0xFFFF);
    gfx_->setCursor(8, 8);
    gfx_->print("GORKHE  //  ROVER");

    const int statusLineY = displayHeight_ - 38;
    gfx_->drawFastHLine(8, statusLineY, displayWidth_ - 16, 0x4208);
    if (currentExpr_ == EXPR_ESTOP || currentExpr_ == EXPR_ERROR) {
      gfx_->fillRoundRect(8, statusLineY + 5, displayWidth_ - 16, 22, 4, 0x6000);
      gfx_->setTextColor(0xF800);
      gfx_->setCursor(16, statusLineY + 12);
      gfx_->print(currentExpr_ == EXPR_ESTOP ? "STOPPED - CHECK WIFI / CONTROL" : "ERROR - CHECK SYSTEM STATUS");
      return;
    }

    const int boxY = displayHeight_ - 27;
    const uint16_t okColor = 0x07E0;
    const uint16_t badColor = 0xF800;
    gfx_->setTextColor(wifiConnected_ ? okColor : badColor);
    gfx_->setCursor(8, boxY);
    gfx_->printf("WIFI %s", wifiConnected_ ? "OK" : "OFF");
    gfx_->setTextColor(microphoneReady_ ? okColor : badColor);
    gfx_->setCursor(88, boxY);
    gfx_->printf("MIC %s", microphoneReady_ ? "OK" : "OFF");
    gfx_->setTextColor(speakerReady_ ? okColor : badColor);
    gfx_->setCursor(168, boxY);
    gfx_->printf("SPK %s", speakerReady_ ? "OK" : "OFF");
  }

  void renderFace() {
    int centerX = displayWidth_ / 2;
    int centerY = (displayHeight_ / 2) - 4;
    const uint16_t expressionColor = faceColor(millis());

    int leftEyeX = centerX - (faceCfg_.eyeSpacing / 2) - (faceCfg_.eyeWidth / 2);
    int rightEyeX = centerX + (faceCfg_.eyeSpacing / 2) + (faceCfg_.eyeWidth / 2);
    int eyeY = centerY;

    int h = faceCfg_.eyeHeight;
    int w = faceCfg_.eyeWidth;

    if (isBlinking_ || currentExpr_ == EXPR_SLEEPING) {
      h = 3; // Slit eye for blink/sleep
    }

    // Expression adaptations
    int pupilX = lookOffsetX_;
    int pupilY = lookOffsetY_;

    if (currentExpr_ == EXPR_LISTENING) {
      // Dilated, attentive eyes pulsing with microphone level
      h += (int)(micAmplitude_ * 8.0f);
      w += (int)(micAmplitude_ * 4.0f);
    } else if (currentExpr_ == EXPR_THINKING) {
      // Pupils rotating/looking up
      pupilY = -6;
      pupilX = (int)(sin(millis() / 200.0f) * 6.0f);
    } else if (currentExpr_ == EXPR_HAPPY || currentExpr_ == EXPR_SUCCESS) {
      // Inverted crescent shape or smiling high eyes
      pupilY = -4;
    } else if (currentExpr_ == EXPR_CONFUSED) {
      // One eye higher / larger
      leftEyeX -= 2;
    } else if (currentExpr_ == EXPR_SURPRISED) {
      w += 6;
      h += 8;
    } else if (currentExpr_ == EXPR_ERROR || currentExpr_ == EXPR_ESTOP) {
      // Alert cross or sharp angular warning
      gfx_->drawLine(leftEyeX - 8, eyeY - 10, leftEyeX + 8, eyeY + 10, expressionColor);
      gfx_->drawLine(leftEyeX + 8, eyeY - 10, leftEyeX - 8, eyeY + 10, expressionColor);
      gfx_->drawLine(rightEyeX - 8, eyeY - 10, rightEyeX + 8, eyeY + 10, expressionColor);
      gfx_->drawLine(rightEyeX + 8, eyeY - 10, rightEyeX - 8, eyeY + 10, expressionColor);
      gfx_->setCursor(centerX - 18, centerY + 18);
      gfx_->setTextSize(1);
      gfx_->setTextColor(expressionColor);
      gfx_->print(currentExpr_ == EXPR_ESTOP ? "E-STOP" : "ERROR");
      return;
    }

    // Draw Left & Right Eyes
    drawEye(leftEyeX, eyeY, w, h, pupilX, pupilY, expressionColor);
    drawEye(rightEyeX, eyeY, w, h, pupilX, pupilY, expressionColor);

    // Mouth / Voice Amplitude Indicator
    int mouthY = centerY + (faceCfg_.eyeHeight / 2) + 10;
    if (currentExpr_ == EXPR_SPEAKING) {
      // Voice wave audio reactive
      int mouthW = 24 + (int)(speakerAmplitude_ * 20.0f);
      int mouthH = 4 + (int)(speakerAmplitude_ * 12.0f);
      gfx_->fillRoundRect(centerX - (mouthW / 2), mouthY - (mouthH / 2), mouthW, mouthH, 2, expressionColor);
    } else if (currentExpr_ == EXPR_HAPPY || currentExpr_ == EXPR_SUCCESS) {
      gfx_->drawLine(centerX - 10, mouthY, centerX, mouthY + 4, expressionColor);
      gfx_->drawLine(centerX, mouthY + 4, centerX + 10, mouthY, expressionColor);
    } else if (currentExpr_ == EXPR_LISTENING) {
      // Glowing audio line
      int lw = 16 + (int)(micAmplitude_ * 26.0f);
      gfx_->drawFastHLine(centerX - (lw / 2), mouthY, lw, expressionColor);
    } else if (currentExpr_ == EXPR_MUSIC) {
      // Mini audio visualizer mouth
      for (int i = 0; i < 6; ++i) {
        int barH = musicInfo_.visualizerLevels[i] / 4;
        gfx_->drawFastVLine(centerX - 15 + (i * 6), mouthY - (barH / 2), max(2, barH), expressionColor);
      }
    }
  }

  void drawEye(int cx, int cy, int w, int h, int px, int py, uint16_t color) {
    if (h <= 4) {
      gfx_->fillRoundRect(cx - (w / 2), cy - 2, w, 4, 1, color);
      return;
    }

    if (activeDisplayType_ == DISPLAY_TYPE_TFT && faceCfg_.shape == EYE_SLIT_VIPER) {
      const int x = cx - (w / 2);
      const int y = cy - (h / 2);
      gfx_->fillRoundRect(x, y, w, h, 14, color);
      gfx_->fillRoundRect(x + 6, y + 6, w - 12, h - 12, 10, 0x0841);
      const int sweepX = x + 12 + ((millis() / 35UL) % (unsigned long)(w - 24));
      gfx_->drawFastVLine(sweepX, y + 10, h - 20, color);
      gfx_->drawFastVLine(sweepX + 1, y + 14, h - 28, 0xFFFF);
      gfx_->fillRoundRect(cx + px - 3, cy + py - 11, 6, 22, 3, 0xFFFF);
      gfx_->drawLine(x + 4, y + 8, x + 18, y + 3, 0xFFFF);
    } else if (faceCfg_.shape == EYE_ROUND) {
      gfx_->fillRoundRect(cx - (w / 2), cy - (h / 2), w, h, w / 4, color);
      // Dark pupil
      int pX = cx + px;
      int pY = cy + py;
      uint16_t pupilColor = (activeDisplayType_ == DISPLAY_TYPE_OLED) ? SSD1306_BLACK : 0x0000;
      gfx_->fillCircle(pX, pY, faceCfg_.pupilRadius, pupilColor);
      // Cyber glint
      gfx_->fillCircle(pX - 1, pY - 1, 1, color);
    } else if (faceCfg_.shape == EYE_CYBER_HEX || faceCfg_.shape == EYE_TECH_RECT) {
      gfx_->drawRect(cx - (w / 2), cy - (h / 2), w, h, color);
      gfx_->fillRect(cx - (w / 4), cy - (h / 4), w / 2, h / 2, color);
    } else {
      gfx_->fillRoundRect(cx - (w / 2), cy - (h / 2), w, h, 2, color);
    }
  }

  void renderOledMusic() {
    gfx_->setTextSize(1);
    gfx_->setTextColor(SSD1306_WHITE);
    gfx_->setCursor(0, 0);
    gfx_->print(musicInfo_.isPlaying ? (musicInfo_.isPaused ? "[PAUSED]" : "[PLAYING]") : "[STOPPED]");

    // Title & Artist
    gfx_->setCursor(0, 12);
    String truncTitle = musicInfo_.title.substring(0, 20);
    gfx_->print(truncTitle);

    gfx_->setCursor(0, 22);
    String truncArtist = musicInfo_.artist.substring(0, 20);
    gfx_->print(truncArtist);

    // Audio Visualizer bars
    int barBaseY = 56;
    for (int i = 0; i < 8; ++i) {
      int barH = musicInfo_.visualizerLevels[i];
      if (barH > 22) barH = 22;
      gfx_->fillRect(6 + (i * 8), barBaseY - barH, 5, barH, SSD1306_WHITE);
    }

    // Vol & Progress
    gfx_->setCursor(80, 44);
    gfx_->printf("%ds", (int)musicInfo_.progressSec);
    gfx_->setCursor(80, 54);
    gfx_->printf("Vol:%d%%", musicInfo_.volume);
  }

  void renderTftMusic() {
    gfx_->setTextSize(2);
    gfx_->setTextColor(0xFFFF);
    gfx_->setCursor(20, 20);
    gfx_->print(musicInfo_.isPlaying ? (musicInfo_.isPaused ? "PAUSED" : "PLAYING") : "STOPPED");

    gfx_->setTextSize(2);
    gfx_->setTextColor(faceCfg_.primaryColor);
    gfx_->setCursor(20, 50);
    gfx_->print(musicInfo_.title.substring(0, 16));

    gfx_->setTextSize(1);
    gfx_->setTextColor(0xAD55);
    gfx_->setCursor(20, 75);
    gfx_->print(musicInfo_.artist.substring(0, 24));

    // Big colorful audio visualizer bars
    int baseY = displayHeight_ - 70;
    for (int i = 0; i < 8; ++i) {
      int barH = musicInfo_.visualizerLevels[i] * 3;
      uint16_t color = (i % 2 == 0) ? faceCfg_.primaryColor : faceCfg_.secondaryColor;
      gfx_->fillRoundRect(24 + (i * 24), baseY - barH, 16, barH, 4, color);
    }

    gfx_->setTextSize(1);
    gfx_->setTextColor(0xFFFF);
    gfx_->setCursor(24, displayHeight_ - 28);
    gfx_->printf("Progress: %ds | Volume: %d%%", (int)musicInfo_.progressSec, musicInfo_.volume);
  }

  void renderCurrentScreen(bool tftDisplay, unsigned long now) {
    if (currentExpr_ == EXPR_ESTOP) {
      renderEmergencyStopScreen(tftDisplay);
      return;
    }
    if (currentScreen_ == SCREEN_FACE) {
      renderFace();
      if (tftDisplay) renderTftFaceStatus(now);
    } else if (currentScreen_ == SCREEN_MUSIC_PLAYER) {
      if (tftDisplay) renderTftMusic();
      else renderOledMusic();
    } else if (currentScreen_ == SCREEN_STATUS) {
      renderStatusScreen();
    } else if (currentScreen_ == SCREEN_SENSORS) {
      renderSensorScreen(tftDisplay);
    } else if (currentScreen_ == SCREEN_WIFI_STATUS) {
      renderWifiScreen(tftDisplay);
    } else {
      renderInfoScreen(tftDisplay);
    }
  }

  void renderEmergencyStopScreen(bool tftDisplay) {
    gfx_->fillScreen(0x0000);
    gfx_->fillRoundRect(4, tftDisplay ? 36 : 10,
                        displayWidth_ - 8, tftDisplay ? 128 : 44,
                        6, 0x6000);
    gfx_->setTextColor(0xFFFF);
    gfx_->setTextSize(tftDisplay ? 2 : 1);
    gfx_->setCursor(tftDisplay ? 18 : 8, tftDisplay ? 58 : 18);
    gfx_->print("EMERGENCY STOP");
    gfx_->setTextSize(1);
    gfx_->setCursor(tftDisplay ? 18 : 8, tftDisplay ? 104 : 34);
    gfx_->print("Movement is blocked.");
    gfx_->setCursor(tftDisplay ? 18 : 8, tftDisplay ? 122 : 46);
    gfx_->print("Check rover before reset.");
  }

  void renderSensorScreen(bool tftDisplay) {
    const int textSize = tftDisplay ? 2 : 1;
    const int lineGap = tftDisplay ? 42 : 13;
    int y = tftDisplay ? 10 : 2;
    gfx_->setTextSize(textSize);
    gfx_->setTextColor(faceCfg_.primaryColor);
    gfx_->setCursor(4, y);
    gfx_->print("SENSOR STATUS");
    y += lineGap;
    gfx_->setTextColor(0xFFFF);
    gfx_->setCursor(4, y);
    gfx_->print("Temp: ");
    if (dhtReadingValid_) gfx_->printf("%.1f C", temperatureC_);
    else gfx_->print("N/A");
    y += lineGap;
    gfx_->setCursor(4, y);
    gfx_->print("Humidity: ");
    if (dhtReadingValid_) gfx_->printf("%.0f %%", humidityPercent_);
    else gfx_->print("N/A");
    y += lineGap;
    gfx_->setCursor(4, y);
    gfx_->print("Distance: ");
    if (ultrasonicReadingValid_) gfx_->printf("%.1f cm", distanceCm_);
    else gfx_->print("N/A");
    y += lineGap;
    gfx_->setCursor(4, y);
    gfx_->printf("IR L/R: %s / %s",
                 leftIrReading_ < 0 ? "N/A" : (leftIrReading_ ? "HIGH" : "LOW"),
                 rightIrReading_ < 0 ? "N/A" : (rightIrReading_ ? "HIGH" : "LOW"));
  }

  void renderWifiScreen(bool tftDisplay) {
    gfx_->setTextSize(tftDisplay ? 2 : 1);
    gfx_->setTextColor(faceCfg_.primaryColor);
    gfx_->setCursor(4, tftDisplay ? 12 : 2);
    gfx_->print("NETWORK STATUS");
    gfx_->setTextColor(0xFFFF);
    gfx_->setCursor(4, tftDisplay ? 56 : 18);
    gfx_->printf("Wi-Fi: %s", wifiConnected_ ? "Connected" : "Offline");
    gfx_->setCursor(4, tftDisplay ? 100 : 31);
    gfx_->printf("Microphone: %s", microphoneReady_ ? "Ready" : "Unavailable");
    gfx_->setCursor(4, tftDisplay ? 144 : 44);
    gfx_->printf("Speaker: %s", speakerReady_ ? "Ready" : "Unavailable");
  }

  void renderInfoScreen(bool tftDisplay) {
    const char* title = "GORKHE";
    const char* detail = "Open the dashboard";
    switch (currentScreen_) {
      case SCREEN_WEATHER:
        title = "WEATHER";
        detail = "Live forecast: dashboard";
        break;
      case SCREEN_TIME:
        title = "LOCAL TIME";
        detail = "Live clock: dashboard";
        break;
      case SCREEN_AI_ASSISTANT:
        title = "AI ASSISTANT";
        detail = "Chat from dashboard";
        break;
      case SCREEN_NOTIFICATIONS:
        title = "NOTIFICATIONS";
        detail = "View events in dashboard";
        break;
      default:
        title = "GORKHE";
        detail = "Open the dashboard";
        break;
    }
    gfx_->setTextSize(tftDisplay ? 2 : 1);
    gfx_->setTextColor(faceCfg_.primaryColor);
    gfx_->setCursor(4, tftDisplay ? 20 : 4);
    gfx_->print(title);
    gfx_->drawFastHLine(4, tftDisplay ? 52 : 16, displayWidth_ - 8, faceCfg_.primaryColor);
    gfx_->setTextColor(0xFFFF);
    gfx_->setCursor(4, tftDisplay ? 76 : 28);
    gfx_->print(detail);
    gfx_->setCursor(4, tftDisplay ? 120 : 42);
    gfx_->print("No offline data is cached.");
  }

  void renderStatusScreen() {
    gfx_->setTextSize(1);
    gfx_->setTextColor(faceCfg_.primaryColor);
    gfx_->setCursor(2, 4);
    gfx_->print("GORKHE STATUS");
    gfx_->setCursor(2, 18);
    gfx_->printf("Screen: %d | Expr: %d", (int)currentScreen_, (int)currentExpr_);
    gfx_->setCursor(2, 30);
    gfx_->printf("Wi-Fi: %s", wifiConnected_ ? "connected" : "disconnected");
    gfx_->setCursor(2, 42);
    gfx_->printf("MAX98357A I2S: %s", speakerReady_ ? "initialized" : "unavailable");
    gfx_->setCursor(2, 54);
    gfx_->printf("INMP441 I2S: %s", microphoneReady_ ? "initialized" : "unavailable");
  }
};
