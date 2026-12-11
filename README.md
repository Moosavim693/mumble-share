# mumble-share

Self-hosted Mumble voice + LiveKit screen sharing, with a custom Mumble client.

- **This repo:** server side (Docker Compose), the screen-share web page, the download landing page, CI.
- **Client fork:** [Moosavim693/mumble](https://github.com/Moosavim693/mumble), branch `screenshare` (based on upstream `v1.6.0-alpha2`, Qt 6).
- **Plan:** [docs/PLAN.md](docs/PLAN.md)

> Status: scaffold. Nothing here has been run end to end yet. Phase 0 spikes come first (see the plan).

## How it fits together

```
client fork (static Qt 6) ──voice──────────────► murmur :64738
      │  "Share screen" button
      ▼
share-helper (Qt 6 + QtWebEngine, shared build)
      │  loads https://DOMAIN/share/#token=...
      ├──── /api/challenge, /api/token ──► caddy ─► token-service ──Ice──► murmur
      └──── WebRTC ──────────────────────► livekit (SFU) :7881/tcp :7882/udp :3478/udp
```

The Mumble client stays a static build (the only Windows build upstream supports). QtWebEngine can't be linked statically, so the share UI runs in a separate `share-helper` process that ships in the same installer.

## Layout

```
server/
  docker-compose.yml     murmur + livekit + token-service + caddy
  .env.example           copy to .env and fill in
  caddy/Caddyfile        TLS, landing page, /share, /api, lk.DOMAIN
  livekit/livekit.yaml   SFU config (keys come from .env)
  token-service/         FastAPI + Ice 3.7 + livekit-api
  share-page/            screen-share UI (livekit-client, vendored)
  landing/               download page
docs/PLAN.md
.github/workflows/server.yml
```

## Server quickstart

1. DNS: point `DOMAIN` and `lk.DOMAIN` at the server.
2. `cp server/.env.example server/.env` and fill in every value.
3. `cd server && docker compose up -d --build`
4. Open `https://DOMAIN` for the landing page. Connect a Mumble client to `DOMAIN:64738`.

## Ports to open

| Port | Proto | Service |
|---|---|---|
| 80, 443 | tcp (+443/udp) | caddy (HTTPS, ACME) |
| 64738 | tcp + udp | murmur voice |
| 7881 | tcp | livekit ICE/TCP fallback |
| 7882 | udp | livekit media (single-port mux) |
| 3478 | udp | livekit TURN |

Murmur's Ice port (6502) and LiveKit's API port (7880) stay inside the Docker network.

## Auth flow

1. The client (already connected to Murmur) calls `POST /api/challenge {"session": N}`.
2. token-service looks the session up over Ice and sends it a private text message `lkauth:<code>`. The forked client hides these.
3. The client calls `POST /api/token {"session": N, "code": "..."}` and gets a LiveKit JWT for room `ch-<channel id>`, limited to publishing `screen_share` and `screen_share_audio`.

## Pinned versions (checked 2026-12-11)

| Component | Version |
|---|---|
| mumble-server image | `ghcr.io/mumble-voip/mumble-server:v1.5.939` |
| Murmur Ice slice | `MumbleServer.ice` from tag `v1.5.939` |
| Ice (token-service) | 3.7 from Ubuntu 24.04 apt (`python3-zeroc-ice`) |
| livekit-server | `v1.14.0` |
| livekit-client (JS) | `2.26.3` (vendored) |
| livekit-api (Python) | `2.0.1` |
| fastapi / uvicorn | `0.167.0` / `0.56.0` |
| caddy | `2.11` |

Why Ice 3.7 and not 3.8: Murmur's `MumbleServer.ice` includes `Ice/SliceChecksumDict.ice`, which Ice 3.8 removed, and PyPI has no Linux wheels for either version. Ubuntu's apt package is the low-friction path.

## License

Server code here: BSD-3-Clause (same as Mumble). The client fork keeps Mumble's license and attribution.
