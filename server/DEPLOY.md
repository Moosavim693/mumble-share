# Deploying behind Nginx Proxy Manager

Reference setup: Ubuntu 24.04, 1 vCPU / 2 GB, Docker, Nginx Proxy Manager (NPM) already on 80/443.
Example values below: `voice.nextnet.space`, `37.32.10.217`, stack in `/opt/stack/mumble-scrnshr`.

```
Internet ─443─► NPM ──► mumble-scrnshr-web (nginx) ─┬─ /            landing page
                                                     ├─ /share/      screen-share UI
                                                     ├─ /watch/      browser login for stock Mumble users
                                                     ├─ /api/        token-service ──Ice──► murmur
                                                     └─ /rtc         livekit (WebSocket signaling)
Internet ─64738 tcp/udp──────────────────────────────► murmur (voice, any Mumble client)
Internet ─7881/tcp, 7882/udp─────────────────────────► livekit (screen-share media)
```

## 1. Look at the current Mumble server (if you have one)

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}'
docker inspect <mumble-container> --format '{{json .Mounts}}'
```

Note the container name, image and where its data lives. Port 64738 can only belong to one server, so the old container gets stopped in step 4.

## 2. Get the code

```bash
sudo mkdir -p /opt/stack
sudo git clone https://github.com/Moosavim693/mumble-share.git /opt/stack/mumble-scrnshr
cd /opt/stack/mumble-scrnshr/server
```

## 3. Create `.env`

Find NPM's Docker network:

```bash
docker inspect <npm-container> --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{"\n"}}{{end}}'
```

Then:

```bash
sudo scripts/init-env.sh voice.nextnet.space 37.32.10.217 <npm-network>
```

## 4. Move the existing Mumble data over (keeps users, channels, ACLs, certificate)

If the old server runs `mumblevoip/mumble-server` (or `ghcr.io/mumble-voip/mumble-server`):

```bash
docker stop <old-mumble-container>
sudo mkdir -p data/murmur
sudo cp -a <old-data-path>/. data/murmur/
```

The new container takes ownership of `data/murmur` on start (UID 10000).

If the old image is different (e.g. an older `murmur` image), its database may be called `murmur.sqlite`. Copy it the same way and add to `.env`:

```
# docker-compose passes this through to Murmur's config
MUMBLE_CONFIG_DATABASE=/data/murmur.sqlite
```

(and add `MUMBLE_CONFIG_DATABASE: ${MUMBLE_CONFIG_DATABASE}` under `murmur.environment`). If you're unsure, check before starting the new server.

Starting fresh instead? Skip this step: a new database is created.

## 5. Start

```bash
docker compose pull
docker compose up -d
docker compose ps
docker compose logs --tail=50 murmur livekit token-service
```

`livekit/livekit-server` and `nginx` come from Docker Hub. If Docker Hub is blocked from the VPS, use the same registry mirror your other stacks use (`/etc/docker/daemon.json` → `registry-mirrors`).

## 6. Nginx Proxy Manager

Add a **Proxy Host**:

| Field | Value |
|---|---|
| Domain Names | `voice.nextnet.space` |
| Scheme | `http` |
| Forward Hostname / IP | `mumble-scrnshr-web` |
| Forward Port | `80` |
| Websockets Support | **ON** (LiveKit signaling needs it) |
| Block Common Exploits | ON |
| SSL | Request a new Let's Encrypt certificate, Force SSL, HTTP/2 |

## 7. Firewall

```bash
sudo ufw allow 64738/tcp
sudo ufw allow 64738/udp
sudo ufw allow 7881/tcp
sudo ufw allow 7882/udp
```

Open the same ports in the VPS provider's firewall if it has one. Don't open 6502 (Ice) or 7880 (LiveKit API).

## 8. Check it

```bash
curl -s https://voice.nextnet.space/healthz          # ok
curl -s https://voice.nextnet.space/api/health       # {"ok":true,"murmur":true}
curl -s -o /dev/null -w '%{http_code}\n' https://voice.nextnet.space/rtc/validate   # 401 = reached LiveKit
```

## 9. Test

1. Connect any Mumble client to `voice.nextnet.space:64738`.
2. Browser: open `https://voice.nextnet.space/watch/`, type your Mumble name, enter the 6-digit code that shows up in your Mumble chat, press "Start sharing".
3. A second person in the same channel does step 2. They see your screen. Everyone in the channel also gets a "started sharing" message with the link.
4. share-helper (Linux): `share-helper --url https://voice.nextnet.space/watch/` runs the same flow inside the helper.

## Updating

```bash
cd /opt/stack/mumble-scrnshr && git pull
cd server && docker compose pull && docker compose up -d
```

## Sizing

1 vCPU / 2 GB is fine for a small group: Murmur, LiveKit, token-service and nginx use roughly 200 to 300 MB together at idle. Bandwidth is the real limit: each viewer of a 1080p share costs about 2 to 4 Mbps of upload from the VPS.
