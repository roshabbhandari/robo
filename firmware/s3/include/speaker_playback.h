#pragma once

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <vector>
#include <algorithm>
#include <cmath>
#include <cstring>
#include "driver/i2s_std.h"
#include "config.h"

class SpeakerPlaybackManager {
 public:
  bool isConfigured() const {
    return I2S_SPK_BCLK_PIN >= 0 && I2S_SPK_LRC_PIN >= 0 &&
           I2S_SPK_DOUT_PIN >= 0;
  }

  bool isMicrophoneConfigured() const {
    return microphoneReady_;
  }

  bool microphoneSignalDetected() const {
    return microphoneSignalDetected_;
  }

  int microphoneCaptureErrorCode() const {
    return microphoneCaptureErrorCode_;
  }

  int initializationErrorCode() const {
    return initializationErrorCode_;
  }

  bool isInitialized() const {
    return initialized_;
  }

  bool begin() {
    const bool speakerPins = isConfigured();
    const bool microphonePins = I2S_MIC_BCLK_PIN >= 0 &&
                                I2S_MIC_LRC_PIN >= 0 &&
                                I2S_MIC_DIN_PIN >= 0;
    if (speakerPins && microphonePins &&
        (I2S_SPK_BCLK_PIN != I2S_MIC_BCLK_PIN ||
         I2S_SPK_LRC_PIN != I2S_MIC_LRC_PIN)) {
      Serial.println("I2S full-duplex channels must share BCLK and WS/LRC pins.");
      initializationErrorCode_ = ESP_ERR_INVALID_ARG;
      return false;
    }
    if (!speakerPins && !microphonePins) {
      Serial.println("I2S microphone and speaker pins are unassigned.");
      return false;
    }

    i2s_chan_config_t channelConfig =
        I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    esp_err_t error = i2s_new_channel(
        &channelConfig,
        speakerPins ? &txHandle_ : nullptr,
        microphonePins ? &rxHandle_ : nullptr);
    if (error != ESP_OK) {
      Serial.printf("Failed to create I2S channels: %s\n", esp_err_to_name(error));
      initializationErrorCode_ = static_cast<int>(error);
      return false;
    }

    i2s_std_config_t baseConfig = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(I2S_SPK_SAMPLE_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(
            I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_STEREO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = static_cast<gpio_num_t>(speakerPins ? I2S_SPK_BCLK_PIN : I2S_MIC_BCLK_PIN),
            .ws = static_cast<gpio_num_t>(speakerPins ? I2S_SPK_LRC_PIN : I2S_MIC_LRC_PIN),
            .dout = I2S_GPIO_UNUSED,
            .din = I2S_GPIO_UNUSED,
            .invert_flags = {
                .mclk_inv = false,
                .bclk_inv = false,
                .ws_inv = false,
            },
        },
    };

    if (txHandle_) {
      i2s_std_config_t txConfig = baseConfig;
      txConfig.gpio_cfg.dout = static_cast<gpio_num_t>(I2S_SPK_DOUT_PIN);
      error = i2s_channel_init_std_mode(txHandle_, &txConfig);
      if (error != ESP_OK) {
        Serial.printf("Failed to initialize I2S speaker: %s\n", esp_err_to_name(error));
        initializationErrorCode_ = static_cast<int>(error);
        return false;
      }
    }
    if (rxHandle_) {
      i2s_std_config_t rxConfig = baseConfig;
      rxConfig.gpio_cfg.bclk = static_cast<gpio_num_t>(I2S_MIC_BCLK_PIN);
      rxConfig.gpio_cfg.ws = static_cast<gpio_num_t>(I2S_MIC_LRC_PIN);
      rxConfig.gpio_cfg.din = static_cast<gpio_num_t>(I2S_MIC_DIN_PIN);
      error = i2s_channel_init_std_mode(rxHandle_, &rxConfig);
      if (error != ESP_OK) {
        Serial.printf("Failed to initialize I2S microphone: %s\n", esp_err_to_name(error));
        initializationErrorCode_ = static_cast<int>(error);
        return false;
      }
    }
    if (rxHandle_) {
      error = i2s_channel_enable(rxHandle_);
      if (error != ESP_OK) {
        Serial.printf("Failed to enable I2S microphone: %s\n", esp_err_to_name(error));
        initializationErrorCode_ = static_cast<int>(error);
        return false;
      }
      microphoneReady_ = true;
    }
    if (txHandle_) {
      error = i2s_channel_enable(txHandle_);
      if (error != ESP_OK) {
        Serial.printf("Failed to enable I2S speaker: %s\n", esp_err_to_name(error));
        initializationErrorCode_ = static_cast<int>(error);
        return false;
      }
    }

    initialized_ = true;
    Serial.printf("I2S audio initialized (microphone=%s, speaker=%s).\n",
                  microphoneReady_ ? "ready" : "disabled",
                  txHandle_ ? "ready" : "disabled");
    return true;
  }

  bool captureSpeech(std::vector<int16_t>& captured, const volatile bool* pause) {
    if (!microphoneReady_ || !rxHandle_) return false;
    captured.clear();
    std::vector<int16_t> preRoll;
    int voicedBlocks = 0;
    int silenceBlocks = 0;
    bool speechStarted = false;
    constexpr size_t framesPerBlock = 160;
    constexpr size_t maxSamples = I2S_SPK_SAMPLE_RATE * 8;
    constexpr size_t preRollSamples = I2S_SPK_SAMPLE_RATE / 20;
    constexpr int startThreshold = 280;
    constexpr int silenceThreshold = 180;
    int32_t interleaved[framesPerBlock * 2];

    while (captured.size() < maxSamples) {
      if (pause && *pause) return false;
      size_t bytesRead = 0;
      const esp_err_t error = i2s_channel_read(
          rxHandle_, interleaved, sizeof(interleaved), &bytesRead,
          pdMS_TO_TICKS(100));
      if (error == ESP_ERR_TIMEOUT) continue;
      if (error != ESP_OK) {
        microphoneCaptureErrorCode_ = static_cast<int>(error);
        return false;
      }
      microphoneCaptureErrorCode_ = 0;
      if (bytesRead < sizeof(int32_t) * 2) continue;

      const size_t frames = bytesRead / (sizeof(int32_t) * 2);
      std::vector<int16_t> block;
      block.reserve(frames);
      uint64_t energy = 0;
      for (size_t i = 0; i < frames; ++i) {
        const int16_t sample = static_cast<int16_t>(interleaved[i * 2] >> 16);
        block.push_back(sample);
        energy += static_cast<uint64_t>(static_cast<int32_t>(sample) * sample);
      }
      const int level = frames
          ? static_cast<int>(sqrt(static_cast<double>(energy) / frames))
          : 0;
      if (level >= startThreshold) microphoneSignalDetected_ = true;

      if (!speechStarted) {
        preRoll.insert(preRoll.end(), block.begin(), block.end());
        if (preRoll.size() > preRollSamples) {
          preRoll.erase(preRoll.begin(),
                        preRoll.begin() + (preRoll.size() - preRollSamples));
        }
        voicedBlocks = level >= startThreshold ? voicedBlocks + 1 : 0;
        if (voicedBlocks >= 2) {
          speechStarted = true;
          captured = preRoll;
          silenceBlocks = 0;
        }
        continue;
      }

      captured.insert(captured.end(), block.begin(), block.end());
      silenceBlocks = level < silenceThreshold ? silenceBlocks + 1 : 0;
      if (silenceBlocks >= 150) break;
    }

    return captured.size() >= I2S_SPK_SAMPLE_RATE / 2;
  }

  String sendSpeech(
      const String& backendUrl,
      const String& apiToken,
      std::vector<int16_t>& pcm,
      String& conversationId) {
    if (pcm.empty() || WiFi.status() != WL_CONNECTED) return "";
    HTTPClient http;
    http.setConnectTimeout(5000);
    http.setTimeout(60000);
    http.begin(backendUrl + "/api/voice/audio");
    http.addHeader("Content-Type", "application/octet-stream");
    http.addHeader("X-Audio-Sample-Rate", String(I2S_SPK_SAMPLE_RATE));
    http.addHeader("X-Audio-Language", "auto");
    if (conversationId.length() > 0) {
      http.addHeader("X-Conversation-Id", conversationId);
    }
    if (apiToken.length() > 0) {
      http.addHeader("Authorization", String("Bearer ") + apiToken);
    }
    const int status = http.POST(
        reinterpret_cast<uint8_t*>(pcm.data()),
        pcm.size() * sizeof(int16_t));
    String audioUrl;
    if (status == HTTP_CODE_OK) {
      JsonDocument response;
      if (deserializeJson(response, http.getStream()) == DeserializationError::Ok) {
        conversationId = response["conversation_id"] | conversationId;
        audioUrl = response["audio_url"] | "";
        if (!audioUrl.length() && response["audio_error"].is<const char*>()) {
          Serial.printf("Voice response has no playable audio: %s\n",
                        response["audio_error"].as<const char*>());
        }
      } else {
        Serial.println("Voice response JSON was invalid.");
      }
    } else {
      Serial.printf("Voice request failed (HTTP %d).\n", status);
    }
    http.end();
    return audioUrl;
  }

  void streamFromBackend(const String& backendUrl, const String& apiToken) {
    if (!initialized_ || !txHandle_ || WiFi.status() != WL_CONNECTED) return;
    streamPcmUrl(backendUrl, apiToken, "/api/music/stream.pcm");
  }

  void streamPcmUrl(
      const String& backendUrl, const String& apiToken, const String& path) {
    if (!initialized_ || !txHandle_ || WiFi.status() != WL_CONNECTED) return;
    HTTPClient http;
    http.setConnectTimeout(5000);
    http.setTimeout(2000);
    http.begin(backendUrl + path);
    if (apiToken.length() > 0) {
      http.addHeader("Authorization", String("Bearer ") + apiToken);
    }
    const int status = http.GET();
    if (status != HTTP_CODE_OK) {
      Serial.printf("Audio stream request failed (HTTP %d).\n", status);
      http.end();
      return;
    }

    WiFiClient* stream = http.getStreamPtr();
    uint8_t input[512];
    std::vector<uint8_t> pending;
    const int contentLength = http.getSize();
    size_t received = 0;
    while ((http.connected() || stream->available()) &&
           (contentLength < 0 || received < static_cast<size_t>(contentLength))) {
      const int available = stream->available();
      if (available <= 0) {
        delay(5);
        continue;
      }
      const int count = stream->readBytes(
          input, std::min(available, static_cast<int>(sizeof(input))));
      if (count <= 0) break;
      received += static_cast<size_t>(count);
      pending.insert(pending.end(), input, input + count);
      const size_t completeBytes = pending.size() & ~static_cast<size_t>(1);
      if (completeBytes > 0) {
        writePcm16(pending.data(), completeBytes);
        pending.erase(pending.begin(), pending.begin() + completeBytes);
      }
    }
    http.end();
  }

 private:
  void writePcm16(const uint8_t* bytes, size_t byteCount) {
    if (!txHandle_ || byteCount < sizeof(int16_t)) return;
    const size_t samples = byteCount / sizeof(int16_t);
    int32_t interleaved[512];
    size_t offset = 0;
    while (offset < samples) {
      const size_t batch = std::min(samples - offset, static_cast<size_t>(256));
      for (size_t i = 0; i < batch; ++i) {
        int16_t sample;
        memcpy(&sample, bytes + (offset + i) * sizeof(int16_t), sizeof(sample));
        interleaved[i * 2] = static_cast<int32_t>(sample) * 65536;
        interleaved[i * 2 + 1] = 0;
      }
      size_t bytesWritten = 0;
      const size_t bytesToWrite = batch * 2 * sizeof(int32_t);
      size_t totalWritten = 0;
      while (totalWritten < bytesToWrite) {
        const esp_err_t error = i2s_channel_write(
            txHandle_,
            reinterpret_cast<uint8_t*>(interleaved) + totalWritten,
            bytesToWrite - totalWritten,
            &bytesWritten,
            pdMS_TO_TICKS(100));
        if (error != ESP_OK || bytesWritten == 0) {
          Serial.println("I2S playback write failed.");
          return;
        }
        totalWritten += bytesWritten;
      }
      offset += batch;
    }
  }

  i2s_chan_handle_t txHandle_ = nullptr;
  i2s_chan_handle_t rxHandle_ = nullptr;
  bool initialized_ = false;
  bool microphoneReady_ = false;
  volatile bool microphoneSignalDetected_ = false;
  volatile int microphoneCaptureErrorCode_ = 0;
  int initializationErrorCode_ = 0;
};
