# Server deployment

Reference setup: Ubuntu 24.04, 1 vCPU / 2 GB RAM, Docker with Compose v2, and Nginx Proxy Manager (NPM) already serving 80/443. Any TLS reverse proxy works; see [Other reverse proxies](#other-reverse-proxies).

Example values on this page: domain `voice.example.com`, public IP `203.0.113.10`, stack in `/opt/stack/mumble-scrnshr`. Replace them with yours.

## What you need

- A DNS `A` record for your domain pointing at the server.
- These ports reachable from the internet. Check the VPS provider's firewall too, not only `ufw`.

| Port | For |
|---|---|
| 443/tcp (and 80 for Let's Encrypt) | reverse proxy: pages, API, LiveKit signaling |
| 64738/tcp + udp | Mumble voice |
| 7881/tcp | screen-share media (fallback when UDP is blocked) |
| 7882/udp | screen-share media |

- Images from `ghcr.io` (Murmur, token service) and Docker Hub (`livekit/livekit-server`, `nginx`). If Docker Hub is blocked from your server, set a registry mirror in `/etc/docker/daemon.json` (`registry-mirrors`).

## 1. Check for an existing Mumble server

Only one process can own port 64738.

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}'
docker inspect <old-mumble-container> --format '{{json .Mounts}}'
```

Note its data path if you want to keep its users and channels (step 4).

## 2. Get the code

```bash
sudo mkdir -p /opt/stack
sudo git clone https://github.com/Moosavim693/mumble-share.git /opt/stack/mumble-scrnshr
cd /opt/stack/mumble-scrnshr/server
```

## 3. Create `.env`

Find the Docker network your reverse proxy is on:

```bash
docker inspect <npm-container> --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{"\n"}}{{end}}'
```

Then generate `.env` with random secrets:

```bash
sudo scripts/init-env.sh voice.example.com 203.0.113.10 <proxy-network>
```

It prints the Mumble SuperUser password once. Save it. All settings are explained on [Configuration](Configuration).

## 4. Keep your old server's data (optional)

For a server running `mumblevoip/mumble-server` or `ghcr.io/mumble-voip/mumble-server`:

```bash
docker stop <old-mumble-container>
sudo mkdir -p data/murmur
sudo cp -a <old-data-path>/. data/murmur/
```

The new container takes ownership of `data/murmur` when it starts (UID 10000). Users, channels, ACLs and the server certificate carry over.

Older images may name the database `murmur.sqlite`. In that case add `MUMBLE_CONFIG_DATABASE=/data/murmur.sqlite` to `.env` and `MUMBLE_CONFIG_DATABASE: ${MUMBLE_CONFIG_DATABASE}` under `murmur.environment` in `docker-compose.yml`. Check the file name before the first start, or Murmur creates an empty database next to it.

Starting fresh? Skip this step.

## 5. Start

```bash
docker compose pull
docker compose up -d
docker compose ps
docker compose logs --tail=50 murmur livekit token-service
```

Look for `welcome text tagged` (or `already tagged`) in the token-service log. That means custom clients will find the server.

## 6. Reverse proxy (Nginx Proxy Manager)

Add a **Proxy Host**:

| Field | Value |
|---|---|
| Domain Names | `voice.example.com` |
| Scheme | `http` |
| Forward Hostname / IP | `mumble-scrnshr-web` |
| Forward Port | `80` |
| Websockets Support | **ON** (LiveKit signaling needs it) |
| Block Common Exploits | ON |
| SSL | Request a Let's Encrypt certificate, Force SSL, HTTP/2 |

### Other reverse proxies

Whatever you use, it has to:

- forward all paths for the domain to the `web` container on port 80
- pass WebSocket upgrades (`Upgrade` / `Connection` headers) on `/rtc`
- not time out idle WebSockets quickly (the internal nginx allows an hour)

The compose file joins `web` to the external Docker network named in `PROXY_NETWORK`. If your proxy runs on the host rather than in Docker, create a network for it (`docker network create proxy`, then `PROXY_NETWORK=proxy`), add `ports: ["127.0.0.1:8080:80"]` to the `web` service, and point the proxy at `http://127.0.0.1:8080`.

## 7. Firewall

```bash
sudo ufw allow 64738/tcp
sudo ufw allow 64738/udp
sudo ufw allow 7881/tcp
sudo ufw allow 7882/udp
```

Open the same ports in the provider's firewall if it has one. Don't open 6502 (Ice) or 7880 (LiveKit API).

## 8. Check it

```bash
curl -s https://voice.example.com/healthz                                         # ok
curl -s https://voice.example.com/api/health                                      # {"ok":true,"murmur":true}
curl -s -o /dev/null -w '%{http_code}\n' https://voice.example.com/rtc/validate   # 401 = reached LiveKit
```

Anything else: see [Troubleshooting](Troubleshooting#health-checks).

## 9. Test with two people

1. Both connect a Mumble client to `voice.example.com:64738` and join the same channel.
2. Person A opens `https://voice.example.com/watch/`, types their Mumble name, enters the 6-digit code from their Mumble chat, and presses **Start sharing**.
3. Everyone in the channel gets a "started sharing" message. Person B follows the link, signs in the same way, and sees A's screen.
4. With the custom client, the **Share screen** / **Watch screens** buttons do the same without the browser.

## Updating

```bash
cd /opt/stack/mumble-scrnshr && git pull
cd server && docker compose pull && docker compose up -d
```

`git pull` updates the compose file and pages; `docker compose pull` updates the token-service image, which is rebuilt on every push to `main`.

## Backups

Everything that matters is in two places:

- `server/.env` (secrets)
- `server/data/murmur/` (users, channels, ACLs, certificate)

LiveKit and the token service keep no state on disk.

## Sizing

1 vCPU / 2 GB handles a small group: the four containers use about 200 to 300 MB together at idle. Bandwidth is the real limit. The server receives each share once and sends a copy to every viewer, so a 1080p share costs about 2 to 4 Mbps of upload per viewer.
