# Configuration

All settings live in `server/.env`. `scripts/init-env.sh` creates it from `.env.example` with random secrets. After changing it, apply it with:

```bash
cd /opt/stack/mumble-scrnshr/server
docker compose up -d
```

Compose recreates only the containers whose settings changed.

## Settings

| Setting | Default | What it does |
|---|---|---|
| `DOMAIN` | (required) | Public hostname served by your reverse proxy. Used for page links, the welcome-text tag, and LiveKit's public URL (`wss://DOMAIN`). |
| `PUBLIC_IP` | (required) | The server's public IPv4. LiveKit tells clients to send media here. A wrong value means signaling works but media never connects. |
| `PROXY_NETWORK` | `npm_default` | Docker network your reverse proxy is on. `web` joins it so the proxy can reach `mumble-scrnshr-web:80`. |
| `MURMUR_DATA_DIR` | `./data/murmur` | Murmur's database, certificate and config. |
| `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET` | (generated) | Sign and verify LiveKit tokens and webhooks. Changing them invalidates every token in use; people just reconnect. |
| `MUMBLE_SUPERUSER_PASSWORD` | (generated) | Password for Mumble's `SuperUser` account. |
| `MUMBLE_ICE_SECRET` | (generated) | Shared secret between Murmur's Ice interface and the token service. Both read it from here, so they always match. |
| `REQUIRE_REGISTERED` | `false` | `true`: only registered Mumble users can share or watch. Others get "Register on the Mumble server to use screen sharing". |
| `ANNOUNCE_IN_CHANNEL` | `true` | Post "X started / stopped sharing" with a watch link in the channel chat. |
| `ADVERTISE_IN_WELCOME` | `true` | Add the hidden `<!-- mumble-share:https://DOMAIN -->` tag to the welcome text so custom clients find the server. With `false`, the custom client's buttons stay off. |
| `MAX_PARTICIPANTS` | `50` | Most people in one LiveKit room (one channel), sharers and viewers together. |

## Fixed in `docker-compose.yml`

These aren't in `.env`; edit the compose file if you need to change them.

| What | Value |
|---|---|
| LiveKit media ports | 7881/tcp, 7882/udp |
| LiveKit TURN | off (clients use 7882/udp or 7881/tcp directly) |
| Empty room cleanup | 300 seconds |
| LiveKit public IP discovery | off; uses `PUBLIC_IP` (STUN discovery needs servers that may be unreachable from the VPS) |
| Murmur Ice endpoint | `tcp -h 0.0.0.0 -p 6502`, Docker network only |

## Fixed in the token service

| What | Value |
|---|---|
| Token lifetime | 4 hours |
| Custom-client code lifetime | 60 seconds |
| Browser code lifetime / tries / resend cooldown | 2 minutes / 5 / 20 seconds |
| Rate limit | 20 API requests per minute per client IP |

## Welcome text

The token service keeps whatever welcome text Murmur already has and only adds or replaces its own tag. It runs once at token-service startup. If you change the welcome text later (in Murmur's config or with an admin tool) and the tag disappears, restart the token service:

```bash
docker compose restart token-service
docker compose logs token-service | grep -i welcome
```
