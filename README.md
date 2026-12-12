# mumble-share

Self-hosted Mumble voice + LiveKit screen sharing.

- **This repo:** server side (Docker Compose), screen-share web page, browser login for stock Mumble users, landing page, CI.
- **Client fork:** [Moosavim693/mumble](https://github.com/Moosavim693/mumble), branch `screenshare` (Mumble 1.6 line, Qt 6) + `share-helper`.
- **Deploy:** [server/DEPLOY.md](server/DEPLOY.md) (behind Nginx Proxy Manager or any TLS reverse proxy)
- **Wiki:** [how it works, deployment, configuration, troubleshooting](https://github.com/Moosavim693/mumble-share/wiki) (source in [`wiki/`](wiki/))
- **Plan:** [docs/PLAN.md](docs/PLAN.md)

## Who can do what

| Client | Voice | Watch screens | Share screen |
|---|---|---|---|
| Custom client + share-helper | ✅ | ✅ in-app | ✅ one click |
| Any stock Mumble client | ✅ | ✅ in the browser (`/watch/`) | ✅ in the browser (`/watch/`) |

Stock clients authenticate in the browser with a 6-digit code the server sends to their Mumble chat, so no extra account is needed. When someone starts sharing, the channel chat gets a message with the link.

## How it fits together

```
reverse proxy (TLS, 443) ─► web (nginx) ─┬─ /, /share/, /watch/   static pages
                                          ├─ /api/  ─► token-service ──Ice──► murmur :64738 (voice)
                                          └─ /rtc   ─► livekit (SFU) :7881/tcp :7882/udp (media)
```

## Layout

```
server/
  docker-compose.yml     murmur + livekit + token-service + web
  .env.example           copy via scripts/init-env.sh
  scripts/init-env.sh    writes .env with random secrets
  web/nginx.conf         internal routing
  token-service/         FastAPI + Ice 3.7 + livekit-api (image on GHCR)
  share-page/            screen-share UI (livekit-client, vendored)
  watch/                 browser login for stock clients
  landing/               download page
docs/PLAN.md
.github/workflows/server.yml
```

## Auth flows

Custom client (hidden): `POST /api/challenge {session}` → private `lkauth:<code>` message over Ice → `POST /api/token {session, code}`.

Browser: `POST /api/web/challenge {username}` → visible 6-digit code in Mumble chat → `POST /api/web/token {username, code}`.

Tokens are scoped to room `ch-<channel id>` and can only publish `screen_share` / `screen_share_audio`.

## Pinned versions (checked 2026-12-11)

| Component | Version |
|---|---|
| mumble-server image | `ghcr.io/mumble-voip/mumble-server:v1.5.939` |
| Ice (token-service) | 3.7 from Ubuntu 24.04 apt |
| livekit-server | `v1.14.0` |
| livekit-client (JS) | `2.26.3` (vendored) |
| livekit-api (Python) | `2.0.1` |
| nginx | `stable-alpine` |

## License

BSD-3-Clause (same as Mumble).
