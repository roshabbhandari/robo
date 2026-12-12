# GORKHE Rover remote dashboard — quick setup

This publishes the existing FastAPI dashboard over HTTPS using an outbound Cloudflare Tunnel. The rover and backend computer should remain on the same trusted Wi-Fi LAN.

## 1. Keep the rover on local Wi-Fi

Find the backend computer's LAN IPv4 address (Windows: `ipconfig`). Configure the ESP32 setup portal's Backend URL as:

```text
http://BACKEND_LAN_IP:8000
```

Example only: `http://192.168.1.50:8000`. Use the actual address assigned by your router. Reserve that address in the router's DHCP settings if possible.

The ESP32-to-backend HTTP traffic stays inside the trusted home/lab LAN. Do not set the ESP32 backend URL to a public hostname for this deployment.

## 2. Configure the backend

In the backend `.env` (never commit it), set:

```env
BACKEND_HOST=0.0.0.0
BACKEND_PORT=8000
ADMIN_API_TOKEN=replace-with-a-unique-random-secret-at-least-32-characters
```

Use the exact same API token in the ESP32 setup portal. Keep Windows Firewall enabled; allow TCP 8000 only on the Private network profile and only as needed for the rover LAN. Do not create a router port-forward.

## 3. Create a Cloudflare Tunnel

1. In Cloudflare Zero Trust, create a named tunnel and copy its tunnel token.
2. Add a Public Hostname on a domain you control, e.g. `rover.example.com`.
3. Set the service type to HTTP and service URL to `http://host.docker.internal:8000`.
4. Protect the hostname with a Cloudflare Access application/policy. Restrict it to your own account.
5. In this directory, copy `.env.example` to `.env` and paste the tunnel token into `TUNNEL_TOKEN`.
6. Start Docker Desktop, then run `docker compose up -d` from this directory.
7. Check `docker compose logs -f cloudflared`; verify the hostname opens with HTTPS and Access authentication.

Never commit `.env`, the tunnel token, or the API token. Do not expose the setup portal or the ESP32 SoftAP.

## 4. Test safely

First verify remote dashboard login and read-only telemetry from a second network. Keep the rover stationary and motors electrically disconnected during connectivity testing. Verify disconnect behaviour locally before any supervised movement test.

## Current scope and limitations

- Remote dashboard and API access are provided by the tunnel; the ESP32 continues polling the backend over local Wi-Fi.
- This avoids requiring public internet access from the ESP32 and avoids exposing the rover's Wi-Fi network.
- Live video is not included: camera support is disabled/unverified in the current backend.
- Motor actuation remains disabled in firmware because motor GPIO assignments and electrical driver/power confirmation are not verified. This deployment does not enable motors.
- This is not a public multi-user service. Use Cloudflare Access plus the existing long random API token, and keep the hostname private.
