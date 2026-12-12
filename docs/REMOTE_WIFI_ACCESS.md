# GORKHE Rover — Wi-Fi Remote Access

## Goal

Access the existing GORKHE dashboard from another internet connection while the rover remains connected to its trusted local Wi-Fi. No router port-forward is needed.

## Existing source paths

- FastAPI provides authenticated HTTP APIs and a token-checked `/ws` endpoint.
- The ESP32-S3 polls `/api/controller/pending` and posts `/api/telemetry` to its configured backend URL.
- The setup portal stores Wi-Fi credentials, backend URL, and bearer token in ESP32 NVS.
- The firmware has a stale-controller-contact stop path.
- Motor GPIOs remain unassigned and motor driver/power confirmation flags remain false.

## Architecture — LAN rover + cloud dashboard

1. The ESP32-S3 and backend computer connect to the same trusted 2.4 GHz Wi-Fi network.
2. The ESP32 continues using the backend computer's private LAN URL, e.g. `http://192.168.1.50:8000`. This traffic does not leave the local network.
3. A Cloudflare Tunnel connector on the backend computer makes an outbound connection and publishes the dashboard hostname over HTTPS.
4. A remote browser opens the HTTPS hostname, passes Cloudflare Access, and signs in with the existing dashboard API token.
5. Commands from the remote dashboard reach the backend through the tunnel; the ESP32 receives them over its existing local Wi-Fi polling connection.

**Important:** Do not configure the ESP32 to use the public hostname for this deployment. The ESP32-to-backend connection remains on the trusted LAN. The tunnel provides remote browser access only.

## Quick setup

See [deploy/cloudflared/README.md](../deploy/cloudflared/README.md) for the complete step-by-step setup. The Cloudflare connector Compose file is in the same directory.

- Backend: `BACKEND_HOST=0.0.0.0`, `BACKEND_PORT=8000`, and a unique `ADMIN_API_TOKEN` of at least 32 characters.
- ESP32 setup portal: private backend LAN URL and the same API bearer token.
- Cloudflare Tunnel: service target `http://host.docker.internal:8000` when using Docker Desktop on Windows.
- Cloudflare Access: restrict the hostname to the owner's account.
- Keep `.env`, tunnel tokens, and API tokens out of Git.

Do not create router port forwards or expose the ESP32 setup AP / setup portal to the public internet.

## Current implementation boundary

This branch adds the remote dashboard deployment scaffold and setup guide. It does not claim that live remote driving or video is ready.

- The current ESP32 HTTP requests remain local-LAN requests; certificate-verified HTTPS in firmware is not required for this LAN-only transport design.
- Live camera streaming is unavailable because camera support is disabled/unverified in the current backend.
- Motor actuation remains disabled because motor GPIO assignments and motor-driver/power confirmation are not verified.
- Remote dashboard reachability does not bypass firmware motor interlocks or prove physical movement capability.

## Validation plan

1. First test dashboard access and read-only telemetry from a second network.
2. Confirm Cloudflare Access and the dashboard API token are both required.
3. Test Wi-Fi, backend, and tunnel disconnections with the rover stationary and motors electrically disconnected.
4. Confirm the local stale-contact stop path works before any supervised, low-speed movement testing in a closed area.

## Safety and security

Use a unique random API token of at least 32 characters. Keep Windows Firewall enabled and restrict backend port 8000 to the Private network profile / trusted LAN. Do not publish the setup portal. Keep a local physical power cutoff available. Never test the rover on public roads or near people, animals, stairs, or traffic.
