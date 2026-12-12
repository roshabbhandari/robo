# GORKHE Rover — Wi-Fi Remote Access

## Goal

Reach the existing GORKHE dashboard from outside the rover's local Wi-Fi network, while keeping the ESP32-S3 as an outbound client. Do not expose router ports or create an unauthenticated public endpoint.

## Existing source paths

- FastAPI already provides authenticated HTTP APIs and a token-checked `/ws` endpoint.
- The S3 polls `/api/controller/pending` and posts `/api/telemetry` over Wi-Fi.
- The setup portal stores the Wi-Fi SSID/password, backend URL, and bearer token in ESP32 NVS.
- The controller has a stale-contact stop path and backend watchdog.

## Architecture

1. The rover joins a trusted 2.4 GHz Wi-Fi network.
2. The backend runs on a computer reachable from the Cloudflare Tunnel connector.
3. Cloudflare Tunnel publishes the backend through an HTTPS hostname. No inbound router port-forward is required.
4. A remote browser opens that HTTPS hostname and authenticates with the existing admin token.
5. The ESP32 must use certificate-verified HTTPS to the same hostname before remote control is enabled.

## Current implementation boundary

This commit adds deployment scaffolding only. It does **not** claim end-to-end remote driving is ready.

The current firmware uses `HTTPClient.begin(String)` for controller polling and telemetry and has no explicit certificate-pinned `WiFiClientSecure` transport. Do not enter a public HTTPS URL into the rover or enable remote movement until certificate verification is implemented and tested. Do not use `setInsecure()`, disable certificate checks, or expose the backend with plain HTTP to the internet.

The camera stream is still unavailable because the ESP32-CAM build/stream path is disabled. Motor actuation is still blocked: motor GPIOs are `-1`, and motor driver/power confirmation flags are false. Remote dashboard access does not change those hardware interlocks.

## Cloudflare Tunnel setup (dashboard access stage)

1. Create a Cloudflare Tunnel in your Cloudflare account and add a public hostname, for example `rover.example.com`.
2. Set the tunnel service target to `http://host.docker.internal:8000` when using Docker Desktop on Windows. On Linux, ensure the host-gateway mapping resolves to the backend host.
3. Copy the tunnel token into a private `.env` file beside this compose file as `TUNNEL_TOKEN=...`. Never commit the token.
4. Start the backend on the host with `BACKEND_HOST=0.0.0.0` and a unique `ADMIN_API_TOKEN` of at least 32 characters. Keep the backend computer and Docker host trusted.
5. Start the connector with `docker compose up -d`.
6. Open the HTTPS hostname and sign in using the existing dashboard token field. Use an additional Cloudflare Access policy for the hostname where possible.

Do not publish the backend's setup portal. The ESP32 setup AP at `192.168.4.1` is a local provisioning interface and is not the remote dashboard.

## Remaining engineering work before remote driving

- Add explicit CA-verified HTTPS transport to all S3 backend requests, including controller polling and telemetry.
- Apply the same verified transport to optional firmware audio/music requests.
- Add a remote-connection readiness indicator and distinguish LAN, cloud, and disconnected states.
- Add short command expiry / sequence checks and ensure STOP is prioritized.
- Test loss of Wi-Fi, tunnel, backend, browser, and power; the firmware must stop locally on stale contact.
- Only after electrical verification, motor-driver identification, and controlled supervised testing may motion be enabled.
- Camera capture, encoding, and a bandwidth-bounded authenticated stream require a separately verified camera board and implementation.

## Safety

Remote control is for a small rover in a closed, supervised test area only. Keep speed low during initial tests, maintain a local physical power cutoff, and never test on public roads or near people, animals, stairs, or traffic.
