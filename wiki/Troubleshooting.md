# Troubleshooting

Start with the health checks. They tell you which part is broken in under a minute.

## Health checks

Run on the server, in `/opt/stack/mumble-scrnshr/server`:

```bash
docker compose ps                                                                # all four "running"
curl -s https://DOMAIN/healthz                                                   # ok
curl -s https://DOMAIN/api/health                                                # {"ok":true,"murmur":true}
curl -s -o /dev/null -w '%{http_code}\n' https://DOMAIN/rtc/validate             # 401
docker compose logs token-service | grep -i welcome                              # welcome text tagged
```

| Result | Broken part | Go to |
|---|---|---|
| `/healthz` fails or shows another site | reverse proxy | [Pages don't load](#pages-dont-load) |
| `/api/health` gives 502 | token service down | [Token service won't start](#token-service-wont-start) |
| `"murmur":false` | Ice link to Murmur | [Token service can't reach Murmur](#token-service-cant-reach-murmur) |
| `/rtc/validate` isn't 401 | proxy to LiveKit | [Signaling fails](#signaling-fails) |
| No `welcome text` line | discovery | [Custom client buttons stay gray](#custom-client-buttons-stay-gray) |

Logs:

```bash
docker compose logs --tail=100 token-service
docker compose logs --tail=100 livekit
docker compose logs --tail=100 murmur
```

## Server

### Pages don't load

- DNS: `dig +short DOMAIN` must return the server's IP.
- The proxy host must forward to `mumble-scrnshr-web` port `80` over `http`.
- `web` must be on the proxy's network: `docker network inspect <PROXY_NETWORK>` should list `mumble-scrnshr-web`. If `docker compose up` says the network doesn't exist, `PROXY_NETWORK` in `.env` is wrong.

### Token service won't start

`docker compose logs token-service`. A `KeyError` names a missing setting: check `.env` against `.env.example`. If the image can't be pulled, check that the server reaches `ghcr.io`.

### Token service can't reach Murmur

`/api/health` shows `"murmur":false`, or the log repeats `welcome text not tagged yet (...)`.

- Murmur still starting: wait 10 to 20 seconds; the token service retries by itself.
- Murmur crashed: `docker compose logs murmur`. A common cause is a database copied from an old server with the wrong name or owner (see [step 4 of the deployment](Server-Deployment#4-keep-your-old-servers-data-optional)).
- Secret mismatch: both read `MUMBLE_ICE_SECRET` from `.env`. If you edited it, run `docker compose up -d` so both containers restart with the new value.

### Port 64738 is already in use

An old Mumble server still holds it: `docker ps`, `sudo ss -lntup | grep 64738`. Stop the old one (after copying its data, if you want it).

### Docker Hub pulls fail

`livekit/livekit-server` and `nginx` come from Docker Hub. If it's blocked from your server, add a registry mirror in `/etc/docker/daemon.json` (`"registry-mirrors": [...]`), then `sudo systemctl restart docker`.

## Screen sharing

### Signaling fails

The share page says *"Connection failed: …"* and `/rtc/validate` doesn't return 401.

- **Websockets Support** must be ON in the NPM proxy host. Other proxies must pass `Upgrade` / `Connection` headers.
- The proxy must forward `/rtc` unchanged (no custom location that strips it).

### "Media connection failed … UDP 7882 and TCP 7881 look unreachable"

Signaling worked, media didn't. In order of likelihood:

1. The ports are closed in the VPS provider's firewall (separate from `ufw`). Open 7881/tcp and 7882/udp.
2. `PUBLIC_IP` in `.env` is wrong. It must be the address clients reach the server on. Fix it, then `docker compose up -d`.
3. The viewer's own network blocks both (some office and school networks only allow 443). TURN is off in this setup, so these networks can't get media.

Check from another machine: `nc -vz DOMAIN 7881` should connect.

### Custom client buttons stay gray

The client didn't find the welcome-text tag. Its log has no *"Screen sharing is available on this server"* line.

1. `docker compose logs token-service | grep -i welcome` on the server.
   - Nothing: the token service is older than discovery support. `git pull`, `docker compose pull token-service`, `docker compose up -d`.
   - `not tagged yet (...)`: see [Token service can't reach Murmur](#token-service-cant-reach-murmur).
   - `tagged` / `already tagged`: go on.
2. `ADVERTISE_IN_WELCOME` must not be `false`, and `DOMAIN` must be set (the tag needs `https://DOMAIN`).
3. Disconnect and reconnect in the client. It reads the welcome text when it connects.
4. Someone changed the welcome text after the token service started: `docker compose restart token-service`.

### "The server never sent the sign-in code. Is the token service running?"

The client asked for a code and no `lkauth:` message arrived within 15 seconds. Check the [health checks](#health-checks), then `docker compose logs token-service` around the time you clicked.

### Browser: "That name isn't connected to the Mumble server right now"

The name must match your Mumble name exactly (case doesn't matter), and you must be connected at that moment.

### Browser: "Several users have that name"

Two connected users share the name. Rename yourself in Mumble and try again.

### Browser: no code appears in Mumble chat

- You asked less than 20 seconds ago ("A code was just sent"). Look in your Mumble chat log; it's a private message from the server.
- `REQUIRE_REGISTERED=true` and you aren't registered: the page says "Register on the Mumble server to use screen sharing". Register in Mumble (Self → Register) or ask an admin.

### "Code expired" / "Too many attempts" / "Too many requests"

Codes last 2 minutes and allow 5 tries. The API allows 20 requests per minute per IP. Wait a moment and request a new code.

### No "started sharing" message in the channel

- `ANNOUNCE_IN_CHANNEL` must be `true`.
- `docker compose logs token-service | grep -i announce` shows `could not announce` if posting to Murmur failed.
- LiveKit reaches the webhook at `http://token-service:8000` inside Docker. If you renamed services in the compose file, update `webhook.urls` too.

## Linux client

### The client exits right away, only printing "This is Mumble v1.6.0"

Another instance is already running and the new one handed over to it. Look for a tray icon, or `pgrep -a mumble`. Current builds run independently of stock Mumble; older test builds shared its instance lock.

### Crash at startup right after "restoring window state"

Older test builds shared stock Mumble's settings file and could crash on a window layout saved by a different Mumble version. Current builds keep their own settings in `~/.config/Mumble/MumbleShare/`. Update the client.

To test with an empty profile without touching your real settings:

```bash
XDG_CONFIG_HOME=/tmp/mtest/config XDG_DATA_HOME=/tmp/mtest/data ./mumble-share --multiple
```

### `error while loading shared libraries: libprotobuf.so…`

You're running a binary built against another distro's libraries. Use the AppImage or tar.gz, which bundle everything.

### Share button does nothing; terminal shows `NSSUTIL_3.108 not found`

share-helper loaded your system's NSS (the certificate library Chromium uses) on top of the bundled one, and the versions clash. Fixed in current bundles, which ship the matching NSS modules. Update the client.

### Picker never shows up on Wayland

Screen capture on Wayland goes through the desktop portal:

```bash
systemctl --user status xdg-desktop-portal
ls /usr/share/xdg-desktop-portal/portals/      # your desktop's backend must be listed
```

Install the backend for your desktop (`xdg-desktop-portal-gnome`, `-kde`, `-hyprland` or `-wlr`) and log out and back in. Then run `share-helper --test`: if the picker appears there, capture works and the problem is elsewhere.

### `qt.qpa.wayland: Failed to load client buffer integration: "wayland-egl"`

Missing Qt Wayland GPU plugins in older bundles. Qt falls back to software drawing, so it's slow but harmless. Current bundles include the plugins.

### Collecting a crash backtrace

From the extracted tar.gz folder:

```bash
gdb -q -batch -ex "set debuginfod enabled off" -ex "set pagination off" \
    -ex run -ex "bt 30" --args ./usr/bin/mumble --multiple 2>&1 | tail -60
```

Attach the output to an issue.
