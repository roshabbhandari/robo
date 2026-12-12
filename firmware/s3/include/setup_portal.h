#pragma once

#include <Arduino.h>
#include <WiFi.h>
#include <DNSServer.h>
#include <WebServer.h>
#include <Preferences.h>
#include <Update.h>
#include <ArduinoJson.h>
#include <esp_ota_ops.h>

#include "config.h"

struct SetupButtonState {
  bool lastRawReading = false;
  bool stablePressed = false;
  unsigned long lastDebounceMs = 0;
};

class SetupPortalManager {
 public:
  void setStatusProvider(void (*provider)(JsonDocument&)) {
    statusProvider_ = provider;
  }

  void begin() {
    pinMode(SETUP_BUTTON_PIN, SETUP_BUTTON_PULL_MODE);
    prefs_.begin("gorkhe_cfg", false);
    loadPersistedConfig();
  }

  bool isSetupMode() const { return setupMode_; }

  String approvalCode() const { return approvalCode_; }

  String apSsid() const { return apSsid_; }

  String apPassword() const { return apPassword_; }

  String apIp() const { return apIp_.toString(); }

  void pollButton(void (*onEnterSetup)(), void (*onExitSetup)()) {
    bool rawPressed = (digitalRead(SETUP_BUTTON_PIN) == SETUP_BUTTON_ACTIVE_LEVEL);
    unsigned long now = millis();

    if (rawPressed != btn_.lastRawReading) {
      btn_.lastDebounceMs = now;
      btn_.lastRawReading = rawPressed;
    }

    if ((now - btn_.lastDebounceMs) >= SETUP_BUTTON_DEBOUNCE_MS) {
      if (rawPressed != btn_.stablePressed) {
        const bool wasPressed = btn_.stablePressed;
        btn_.stablePressed = rawPressed;
        if (wasPressed && !btn_.stablePressed) {
          if (setupMode_) {
            exitSetupMode();
            if (onExitSetup) onExitSetup();
          } else {
            enterSetupMode();
            if (setupMode_ && onEnterSetup) onEnterSetup();
          }
        }
      }
    }

    if (setupMode_) {
      dnsServer_.processNextRequest();
      server_.handleClient();
      if ((now - lastActivityMs_) >= SETUP_AP_TIMEOUT_MS) {
        exitSetupMode();
        if (onExitSetup) onExitSetup();
      }
    }
  }

  void enterSetupMode() {
    setupMode_ = true;
    lastActivityMs_ = millis();
    sessionToken_ = "";
    generateApprovalCode();
    configureApPassword();

    uint64_t chipId = ESP.getEfuseMac();
    char suffix[8];
    snprintf(suffix, sizeof(suffix), "%04X", static_cast<uint16_t>(chipId & 0xFFFF));
    apSsid_ = String(SETUP_AP_SSID_PREFIX) + "-" + suffix;

    apIp_.fromString(SETUP_AP_IP);
    IPAddress netmask(255, 255, 255, 0);

    WiFi.disconnect(true);
    WiFi.mode(WIFI_AP);
    WiFi.softAPConfig(apIp_, apIp_, netmask);
    if (!WiFi.softAP(apSsid_.c_str(), apPassword_.c_str())) {
      setupMode_ = false;
      Serial.println("Failed to start password-protected setup hotspot.");
      return;
    }

    dnsServer_.start(53, "*", apIp_);
    registerRoutes();
    server_.begin();

    Serial.println("=== GORKHE SETUP MODE ACTIVE ===");
    Serial.printf("AP SSID: %s\n", apSsid_.c_str());
    Serial.printf("AP password: %s\n", apPassword_.c_str());
    Serial.printf("Portal URL: http://%s\n", apIp_.toString().c_str());
    Serial.printf("Approval Code: %s\n", approvalCode_.c_str());
  }

  void exitSetupMode() {
    if (!setupMode_) return;
    setupMode_ = false;
    approvalCode_ = "";
    sessionToken_ = "";
    dnsServer_.stop();
    server_.stop();
    WiFi.softAPdisconnect(false);
    WiFi.mode(WIFI_STA);
    if (String(wifiSsid_) != "CONFIGURE_ME" && wifiSsid_.length() > 0) {
      WiFi.begin(wifiSsid_.c_str(), wifiPassword_.c_str());
    }
    Serial.println("=== GORKHE SETUP MODE EXITED ===");
  }

  String wifiSsid() const { return wifiSsid_; }
  String wifiPassword() const { return wifiPassword_; }
  String backendUrl() const { return backendUrl_; }
  String apiToken() const { return apiToken_; }

 private:
  SetupButtonState btn_;
  bool setupMode_ = false;
  unsigned long lastActivityMs_ = 0;
  String apSsid_;
  IPAddress apIp_;
  String approvalCode_;
  String apPassword_;
  String sessionToken_;
  uint32_t sessionStartedMs_ = 0;
  uint32_t authLockoutUntilMs_ = 0;
  uint8_t authFailures_ = 0;
  String wifiSsid_ = WIFI_SSID;
  String wifiPassword_ = WIFI_PASSWORD;
  String backendUrl_ = BACKEND_URL;
  String apiToken_ = BACKEND_API_TOKEN;

  DNSServer dnsServer_;
  WebServer server_{80};
  Preferences prefs_;
  void (*statusProvider_)(JsonDocument&) = nullptr;
  bool otaUpdateStarted_ = false;
  bool otaUploadFailed_ = false;
  bool otaUploadSucceeded_ = false;
  bool otaImageMagicChecked_ = false;
  size_t otaBytesWritten_ = 0;
  String otaErrorMessage_;

  static constexpr size_t OTA_MIN_IMAGE_BYTES = 1024;

  void loadPersistedConfig() {
    if (prefs_.isKey("wifi_ssid")) wifiSsid_ = prefs_.getString("wifi_ssid");
    if (prefs_.isKey("wifi_pass")) wifiPassword_ = prefs_.getString("wifi_pass");
    if (prefs_.isKey("backend_url")) backendUrl_ = prefs_.getString("backend_url");
    if (prefs_.isKey("api_token")) apiToken_ = prefs_.getString("api_token");
  }

  void generateApprovalCode() {
    uint32_t r = esp_random() % 1000000UL;
    char buf[8];
    snprintf(buf, sizeof(buf), "%06lu", static_cast<unsigned long>(r));
    approvalCode_ = String(buf);
  }

  void configureApPassword() {
    static_assert(sizeof(SETUP_AP_PASSWORD) == 1 ||
                      (sizeof(SETUP_AP_PASSWORD) - 1 >= 8 &&
                       sizeof(SETUP_AP_PASSWORD) - 1 <= 63),
                  "SETUP_AP_PASSWORD must be empty or 8-63 characters");
    if (sizeof(SETUP_AP_PASSWORD) > 1) {
      apPassword_ = SETUP_AP_PASSWORD;
      return;
    }

    char buf[17];
    snprintf(buf, sizeof(buf), "%08lX%08lX",
             static_cast<unsigned long>(esp_random()),
             static_cast<unsigned long>(esp_random()));
    apPassword_ = String(buf);
  }

  bool isAuthenticated() {
    if (sessionToken_.length() == 0) return false;
    if (millis() - sessionStartedMs_ >= 300000UL) {
      sessionToken_ = "";
      return false;
    }
    if (!server_.hasHeader("X-Setup-Token")) return false;
    return server_.header("X-Setup-Token") == sessionToken_;
  }

  void touchActivity() { lastActivityMs_ = millis(); }

  void failOtaUpload(const char* message) {
    otaUploadFailed_ = true;
    otaUploadSucceeded_ = false;
    otaErrorMessage_ = message;
    if (otaUpdateStarted_) Update.abort();
    otaUpdateStarted_ = false;
    Serial.printf("OTA update rejected: %s\n", message);
  }

  void registerRoutes() {
    const char* headerKeys[] = {"X-Setup-Token"};
    server_.collectHeaders(headerKeys, 1);

    auto captiveRedirect = [this]() {
      touchActivity();
      server_.sendHeader("Location", String("http://") + apIp_.toString() + "/", true);
      server_.send(302, "text/plain", "Redirecting to GORKHE Setup Portal");
    };

    server_.on("/generate_204", HTTP_GET, captiveRedirect);
    server_.on("/hotspot-detect.html", HTTP_GET, captiveRedirect);
    server_.on("/fwlink", HTTP_GET, captiveRedirect);
    server_.on("/connecttest.txt", HTTP_GET, captiveRedirect);
    server_.on("/ncsi.txt", HTTP_GET, captiveRedirect);

    server_.on("/", HTTP_GET, [this]() {
      touchActivity();
      String html = R"HTML(
<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><title>GORKHE Setup</title>
<style>
:root{font-family:system-ui,sans-serif;color:#e2e8f0;background:#0b1220}
body{max-width:760px;margin:auto;padding:16px}
.card{background:#172337;border:1px solid #2c405b;border-radius:14px;padding:16px;margin:14px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px}
.value{font-size:1.05rem;font-weight:650;overflow-wrap:anywhere}
label{display:block;margin-top:12px}
input,button{width:100%;padding:11px;margin:6px 0;border-radius:8px;border:1px solid #40536b;background:#0c1728;color:#fff;box-sizing:border-box}
button{background:#2563eb;border:0;font-weight:700;cursor:pointer}
button:disabled{opacity:.55;cursor:not-allowed}
progress{width:100%;height:22px}
.muted{color:#a7b6c8}.ok{color:#6ee7b7}.error{color:#fca5a5}
[hidden]{display:none!important}
</style></head><body>
<h1>GORKHE Setup &amp; Recovery</h1>
<section class="card"><h2>Device status</h2><p id="device-status">Loading status…</p>
<div class="grid">
<div>Board<div class="value" id="board">—</div></div>
<div>Firmware<div class="value" id="firmware">—</div></div>
<div>Setup access point<div class="value" id="ap">—</div></div>
<div>Station Wi-Fi<div class="value" id="wifi">—</div></div>
<div>DHT11<div class="value" id="dht">Waiting for valid sample</div></div>
<div>Ultrasonic<div class="value" id="distance">Unavailable</div></div>
<div>IR raw levels<div class="value" id="ir">—</div></div>
<div>Sensor sample age<div class="value" id="sample-age">—</div></div>
</div><p class="muted">Sensor values come from the firmware sampler. GPIO configuration alone does not prove a sensor is physically connected.</p></section>
<section class="card"><h2>Unlock setup controls</h2>
<label for="code">6-digit code shown on the robot display or Serial Monitor</label>
<input id="code" inputmode="numeric" maxlength="6" autocomplete="one-time-code">
<button id="auth-button" type="button">Unlock admin session</button><p id="auth-message" role="status"></p></section>
<div id="admin" hidden>
<section class="card"><h2>Network configuration</h2>
<label for="ssid">Wi-Fi SSID</label><input id="ssid" maxlength="32" autocomplete="off">
<label for="pass">Wi-Fi password</label><input id="pass" type="password" maxlength="63" autocomplete="new-password" placeholder="Leave blank to keep current password">
<label for="url">Backend URL</label><input id="url" maxlength="200" placeholder="http://192.168.x.x:8000">
<label for="api">Backend access token</label><input id="api" type="password" maxlength="256" autocomplete="new-password" placeholder="Leave blank to keep current token">
<p id="api-configured" class="muted"></p><button id="save-config" type="button">Save network settings</button>
<p class="muted">Saved Wi-Fi settings take effect after leaving setup mode or restarting.</p></section>
<section class="card"><h2>Firmware update (OTA)</h2>
<p>Upload a firmware binary built for this exact board profile. Keep the rover powered and connected until it restarts. A wrong or interrupted image may require USB recovery.</p>
<label for="firmware-file">ESP32 firmware (.bin)</label><input id="firmware-file" type="file" accept=".bin,application/octet-stream">
<button id="upload-firmware" type="button">Upload and install firmware</button>
<progress id="upload-progress" max="100" value="0"></progress>
<p id="ota-message" role="status" aria-live="polite"></p></section>
<section class="card"><h2>Admin session</h2><p class="muted">Session tokens expire after five minutes. Setup access point automatically closes after inactivity.</p>
<button id="exit-setup" type="button">Save and exit setup mode</button></section>
</div>
<script>
let token="";
const el=(id)=>document.getElementById(id);
function headers(){return token?{"X-Setup-Token":token}:{}}
async function request(path,options={}){
  const response=await fetch(path,{...options,headers:{...headers(),...(options.headers||{})}});
  const data=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(data.error||`Request failed (${response.status})`);
  return data;
}
async function refreshStatus(){
  try{
    const s=await request("/api/status");
    el("board").textContent=s.board||"Unknown";
    el("firmware").textContent=s.firmware_version||"Unknown";
    el("ap").textContent=`${s.ap_ssid||"—"} (${s.ap_ip||"—"}) · ${s.setup_ap_clients??0} connected`;
    el("wifi").textContent=s.wifi_connected?`Connected · ${s.station_ip}`:"Not connected";
    el("dht").textContent=s.dht_valid?`${s.temperature_c} °C · ${s.humidity_percent}% RH`:
      (s.dht_initialized?"Initialized; waiting for valid sample":"Not initialized / unavailable");
    el("distance").textContent=s.ultrasonic_valid?`${s.distance_cm} cm`:"Unavailable";
    el("ir").textContent=`Left ${s.left_ir_raw??"—"} · Right ${s.right_ir_raw??"—"}`;
    el("sample-age").textContent=s.sensor_sampled?`${Math.round((s.sensor_age_ms||0)/1000)} s`:"No sample";
    el("device-status").textContent=s.sensor_task_active?"Device responding · sensor task active":"Device responding · sensor task unavailable";
  }catch(error){el("device-status").textContent=`Status unavailable: ${error.message}`;}
}
async function loadConfig(){
  const c=await request("/api/config");
  el("ssid").value=c.wifi_ssid||"";
  el("url").value=c.backend_url||"";
  el("api-configured").textContent=c.api_token_configured?"Backend token is saved; blank input preserves it.":"No backend token is saved.";
}
el("auth-button").onclick=async()=>{
  try{
    const response=await fetch("/api/auth",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({code:el("code").value.trim()})});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||`Unlock failed (${response.status})`);
    token=data.token;el("admin").hidden=false;el("auth-message").textContent="Admin session unlocked.";
    await loadConfig();await refreshStatus();
  }catch(error){el("auth-message").textContent=error.message;}
};
el("save-config").onclick=async()=>{
  try{
    const config={wifi_ssid:el("ssid").value.trim(),wifi_password:el("pass").value,
      backend_url:el("url").value.trim()};
    if(el("api").value)config.api_token=el("api").value;
    await request("/api/config",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(config)});
    el("pass").value="";el("api").value="";
    el("auth-message").textContent="Network settings saved.";
    await loadConfig();
  }catch(error){el("auth-message").textContent=`Save failed: ${error.message}`;}
};
el("upload-firmware").onclick=()=>{
  const file=el("firmware-file").files[0];
  if(!token){el("ota-message").textContent="Unlock the admin session first.";return;}
  if(!file||!file.name.toLowerCase().endsWith(".bin")||file.size<1024){
    el("ota-message").textContent="Choose a valid-looking .bin firmware file (at least 1 KiB).";return;
  }
  if(!confirm(`Install ${file.name} (${file.size} bytes)? Do not power off during update.`))return;
  const body=new FormData();body.append("firmware",file,file.name);
  const xhr=new XMLHttpRequest();xhr.open("POST","/api/ota");xhr.setRequestHeader("X-Setup-Token",token);xhr.timeout=240000;
  el("upload-firmware").disabled=true;el("ota-message").textContent="Uploading…";el("upload-progress").value=0;
  xhr.upload.onprogress=(event)=>{if(event.lengthComputable)el("upload-progress").value=Math.round(event.loaded*100/event.total);};
  xhr.onload=()=>{
    let response={};try{response=JSON.parse(xhr.responseText);}catch{}
    if(xhr.status>=200&&xhr.status<300&&response.ok){
      el("upload-progress").value=100;el("ota-message").textContent="Firmware accepted. Device is restarting; reconnect after it returns.";
    }else{
      el("ota-message").textContent=`Update failed (${xhr.status}): ${response.error||"Check the selected image and retry."}`;
      el("upload-firmware").disabled=false;
    }
  };
  xhr.onerror=()=>{el("ota-message").textContent="Upload network error. Check device status before retrying.";el("upload-firmware").disabled=false;};
  xhr.ontimeout=()=>{el("ota-message").textContent="Upload timed out. Check device status before retrying.";el("upload-firmware").disabled=false;};
  xhr.send(body);
};
el("exit-setup").onclick=async()=>{
  try{await request("/api/exit-setup",{method:"POST"});el("auth-message").textContent="Exiting setup mode…";}
  catch(error){el("auth-message").textContent=error.message;}
};
refreshStatus();setInterval(refreshStatus,5000);
</script></body></html>
)HTML";
      server_.send(200, "text/html", html);
    });

    server_.on("/api/status", HTTP_GET, [this]() {
      JsonDocument doc;
      doc["setup_mode"] = setupMode_;
      doc["board"] = BOARD_VARIANT;
      doc["firmware_version"] = FIRMWARE_VERSION;
      doc["ap_ssid"] = apSsid_;
      doc["ap_ip"] = apIp_.toString();
      doc["authenticated"] = isAuthenticated();
      if (statusProvider_) statusProvider_(doc);
      String out;
      serializeJson(doc, out);
      server_.send(200, "application/json", out);
    });

    server_.on("/api/auth", HTTP_POST, [this]() {
      touchActivity();
      if (static_cast<int32_t>(millis() - authLockoutUntilMs_) < 0) {
        server_.send(429, "application/json", "{\"error\":\"temporarily_locked\"}");
        return;
      }
      JsonDocument doc;
      if (deserializeJson(doc, server_.arg("plain"))) {
        server_.send(400, "application/json", "{\"error\":\"invalid_json\"}");
        return;
      }
      String code = doc["code"] | "";
      if (code == approvalCode_ && approvalCode_.length() == 6) {
        char token[33];
        snprintf(token, sizeof(token), "%08lX%08lX%08lX%08lX",
                 static_cast<unsigned long>(esp_random()),
                 static_cast<unsigned long>(esp_random()),
                 static_cast<unsigned long>(esp_random()),
                 static_cast<unsigned long>(esp_random()));
        sessionToken_ = String(token);
        sessionStartedMs_ = millis();
        authFailures_ = 0;
        server_.send(200, "application/json", "{\"token\":\"" + sessionToken_ + "\"}");
      } else {
        if (++authFailures_ >= 5) {
          authFailures_ = 0;
          authLockoutUntilMs_ = millis() + 60000UL;
        }
        server_.send(403, "application/json", "{\"error\":\"invalid_approval_code\"}");
      }
    });

    server_.on("/api/config", HTTP_GET, [this]() {
      touchActivity();
      if (!isAuthenticated()) {
        server_.send(401, "application/json", "{\"error\":\"unauthorized\"}");
        return;
      }
      JsonDocument doc;
      doc["wifi_ssid"] = wifiSsid_;
      doc["backend_url"] = backendUrl_;
      doc["api_token_configured"] = apiToken_.length() > 0;
      String out;
      serializeJson(doc, out);
      server_.send(200, "application/json", out);
    });

    server_.on("/api/config", HTTP_POST, [this]() {
      touchActivity();
      if (!isAuthenticated()) {
        server_.send(401, "application/json", "{\"error\":\"unauthorized\"}");
        return;
      }
      JsonDocument doc;
      if (deserializeJson(doc, server_.arg("plain"))) {
        server_.send(400, "application/json", "{\"error\":\"invalid_json\"}");
        return;
      }
      String ssid = doc["wifi_ssid"] | "";
      String pass = doc["wifi_password"] | "";
      String url = doc["backend_url"] | "";
      String token = doc["api_token"] | "";
      if (ssid.length() > 32 || pass.length() > 63 ||
          url.length() > 200 || token.length() > 256) {
        server_.send(400, "application/json", "{\"error\":\"configuration_value_too_long\"}");
        return;
      }
      if (url.length() > 0 &&
          !(url.startsWith("http://") || url.startsWith("https://"))) {
        server_.send(400, "application/json", "{\"error\":\"backend_url_must_use_http_or_https\"}");
        return;
      }
      if (ssid.length() > 0) {
        wifiSsid_ = ssid;
        prefs_.putString("wifi_ssid", ssid);
      }
      if (pass.length() > 0) {
        wifiPassword_ = pass;
        prefs_.putString("wifi_pass", pass);
      }
      if (url.length() > 0) {
        backendUrl_ = url;
        prefs_.putString("backend_url", url);
      }
      if (doc.containsKey("api_token")) {
        apiToken_ = token;
        prefs_.putString("api_token", token);
      }
      server_.send(200, "application/json", "{\"ok\":true}");
    });

    server_.on("/api/exit-setup", HTTP_POST, [this]() {
      touchActivity();
      if (!isAuthenticated()) {
        server_.send(401, "application/json", "{\"error\":\"unauthorized\"}");
        return;
      }
      server_.send(200, "application/json", "{\"ok\":true}");
      delay(200);
      exitSetupMode();
    });

    server_.on(
        "/api/ota", HTTP_POST,
        [this]() {
          touchActivity();
          if (!isAuthenticated()) {
            if (otaUpdateStarted_) Update.abort();
            otaUpdateStarted_ = false;
            server_.send(401, "application/json", "{\"error\":\"unauthorized\"}");
            return;
          }
          if (!otaUploadSucceeded_ || otaUploadFailed_ || Update.hasError()) {
            String body = "{\"ok\":false,\"error\":\"";
            body += otaErrorMessage_.length() ? otaErrorMessage_ : "firmware_upload_failed";
            body += "\"}";
            server_.send(400, "application/json", body);
            otaUploadSucceeded_ = false;
            otaUploadFailed_ = false;
            otaErrorMessage_ = "";
            return;
          }
          server_.send(200, "application/json", "{\"ok\":true,\"rebooting\":true}");
          otaUploadSucceeded_ = false;
          if (otaUpdateStarted_) {
            otaUpdateStarted_ = false;
          }
          delay(300);
          ESP.restart();
        },
        [this]() {
          touchActivity();
          HTTPUpload& upload = server_.upload();
          if (upload.status == UPLOAD_FILE_START) {
            otaUploadFailed_ = false;
            otaUploadSucceeded_ = false;
            otaImageMagicChecked_ = false;
            otaBytesWritten_ = 0;
            otaErrorMessage_ = "";
            if (!isAuthenticated()) {
              failOtaUpload("setup_session_required");
              return;
            }
            String filename = upload.filename;
            filename.toLowerCase();
            if (!filename.endsWith(".bin")) {
              failOtaUpload("firmware_file_must_be_a_bin");
              return;
            }
            if (!Update.begin(UPDATE_SIZE_UNKNOWN)) {
              Update.printError(Serial);
              failOtaUpload("no_ota_partition_space_or_update_initialization_failed");
              return;
            }
            otaUpdateStarted_ = true;
          } else if (upload.status == UPLOAD_FILE_WRITE) {
            if (!isAuthenticated() || !otaUpdateStarted_ || otaUploadFailed_) {
              if (!otaUploadFailed_) failOtaUpload("setup_session_expired");
              return;
            }
            if (!otaImageMagicChecked_) {
              if (upload.currentSize == 0 || upload.buf[0] != 0xE9) {
                failOtaUpload("invalid_esp_firmware_image");
                return;
              }
              otaImageMagicChecked_ = true;
            }
            if (Update.write(upload.buf, upload.currentSize) != upload.currentSize) {
              Update.printError(Serial);
              failOtaUpload("firmware_write_failed");
              return;
            }
            otaBytesWritten_ += upload.currentSize;
          } else if (upload.status == UPLOAD_FILE_END) {
            if (!isAuthenticated() || !otaUpdateStarted_ || otaUploadFailed_) {
              if (!otaUploadFailed_) failOtaUpload("setup_session_expired");
              return;
            }
            if (!otaImageMagicChecked_ || otaBytesWritten_ < OTA_MIN_IMAGE_BYTES) {
              failOtaUpload("firmware_image_is_empty_or_too_small");
              return;
            }
            if (!Update.end(true)) {
              Update.printError(Serial);
              failOtaUpload("firmware_image_validation_failed");
              return;
            }
            otaUpdateStarted_ = false;
            otaUploadSucceeded_ = true;
          } else if (upload.status == UPLOAD_FILE_ABORTED) {
            failOtaUpload("firmware_upload_aborted");
          }
        });

    server_.onNotFound(captiveRedirect);
  }
};
