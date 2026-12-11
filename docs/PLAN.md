# Mumble + LiveKit Screen Share: Development Plan

Goal: a forked Mumble client (Linux + Windows) with a "Share screen" button. Voice stays on Murmur. Screen video goes through a self-hosted LiveKit SFU. Everything on the server runs under Docker Compose, plus a small landing page where people download the custom clients.

---

## 0. Dependency check against upstream (2026-12-11)

Checked `mumble-voip/mumble` master (last push 2026-12-09) and related projects.

| Item | Current state | Impact on plan |
|---|---|---|
| Mumble stable | v1.5.939 (2026-10-11), **Qt 5** | Don't fork stable |
| Mumble next | v1.6.0-alpha2 (2026-10-25), master is 1.7.x | **Fork from the 1.6 line** (Qt 6) |
| Qt | Qt 6 only on master. Ubuntu CI uses apt `qt6-base-dev` (Ubuntu 24.04 ships 6.4, 26.04 newer). Windows uses Mumble's own vcpkg env (`mumble-voip/vcpkg` release 2026-09) | Need Qt 6.7+ for the screen picker, so no Ubuntu 24.04 apt Qt for anything that uses WebEngine |
| Build system | CMake 3.28+, C++20, Ninja | Fine |
| **Windows build** | **Static only** (`x64-windows-static-md`). Upstream docs: "On Windows we only support static builds" | **QtWebEngine can't be linked statically.** The dock-inside-Mumble idea doesn't work on Windows. See change below |
| `PluginDataTransmission` | Still in `src/Mumble.proto` (senderSession, receiverSessions, data, dataID) | Signaling plan holds |
| Murmur Ice | Still built by default (`option(ice ... ON)`), module now `MumbleServer`, has `getState`, `getUsers`, `sendMessage` | Auth challenge plan holds |
| Ice versions | Docker image ships `libzeroc-ice3.7`. PyPI `zeroc-ice` is 3.8.3 (Python ≥3.12). Ice 3.7.12 released 2026-12-03 | Test Python Ice 3.8 client against Murmur's 3.7 in the Phase 0 spike. Fallback: pin a 3.7 Python build |
| Server image | `mumblevoip/mumble-server` built from `mumble-docker` (Ubuntu 26.04 base) | Pin an image tag, don't run `latest` |
| LiveKit server | v1.14.0 (2026-12-10) | Pin `livekit/livekit-server:v1.14.0` |
| livekit-client (JS) | 2.26.3 | Pin in share page |
| livekit-api (Python) | 2.0.1 | Token service |
| Caddy | v2.11.9 | `caddy:2.11` |

### Change forced by the static Windows build

The screen-share UI moves into a **separate helper app**, `share-helper`. The forked Mumble client stays static, as upstream supports.

- `share-helper` is a small Qt 6.8 LTS app, **shared** build, with QtWebEngine. Qt comes from the official installer through `aqtinstall` in CI, not vcpkg or apt.
- The Mumble fork's "Share screen" button launches it, or talks to it if it's already running, over a local socket (`QLocalSocket`): token, LiveKit URL, mode (share/view), window position.
- The helper sends events back (started, stopped, viewer count) so the button and the user-tree icons stay in sync.
- Bonus: a WebEngine crash can't take voice down with it.
- Both binaries ship in the same installer or AppImage, so users see one app.

### Phase 0 finding: Wayland (2026-12-11)

qt.io's prebuilt QtWebEngine 6.9.3 has **no PipeWire support** (checked the binary: no PipeWire or ScreenCast-portal code). The CI AppImage therefore can't capture on Wayland (tested on Omarchy/Hyprland: "Screen capturing is not available"). Arch's `qt6-webengine` is built with `webengine_webrtc_pipewire=ON`. Linux options: build against distro Qt, ship a Flatpak, or switch the helper to Electron. Windows showed a blank window because the helper had no page loaded with no arguments (now shows a home page).

**Result:** share-helper built against Arch's `qt6-webengine` captures on Omarchy/Hyprland (1920×1600 @ 30 fps, portal picker). A second bug was `QWebEngineSettings::ScreenCaptureEnabled`, which is off by default: without it Qt answers `AbortError: Invalid state` after the picker. Linux Wayland is proven; Linux packaging must use a PipeWire-enabled QtWebEngine (distro package or Flatpak), not qt.io binaries. No system audio on Linux (Qt supports loopback audio on Windows only).

Phases 3 and 4 below are written for the embedded dock. Read "dock widget" as "share-helper window" there.

---

## 1. Architecture

```
                        ┌──────────────────────── Docker host ────────────────────────┐
 Custom client          │                                                              │
 (Qt fork)              │  Caddy (443)  ── landing page (static)                       │
  ├─ voice ──TLS/UDP──► │               ── /share/   (screen-share web page)           │
  │   64738             │               ── /api/     ──► token-service (Python)        │
  │                     │               ── lk.<domain> ─► livekit-server :7880 (wss)   │
  ├─ QWebEngineView ──► │                                                              │
  │   (share page,      │  murmur (64738 tcp/udp) ◄── ICE (internal only) ── token-svc │
  │    livekit-client)  │  livekit-server (7881/tcp, 7882/udp, TURN 3478/udp, 5349/tls)│
  └─ PluginData msgs    │  redis (only if you scale LiveKit to >1 node)                │
     via Murmur         └──────────────────────────────────────────────────────────────┘
```

Key decisions:
- **Token service is Python, not Go.** Murmur's admin interface is ZeroC Ice, and Ice has no Go binding. Python has `zeroc-ice` (the same thing MuMo uses) and LiveKit's official `livekit-api` package.
- **The screen-share UI is a web page** (`livekit-client` JS) loaded inside the client through `QWebEngineView`. Native capture through LiveKit's Rust SDK is a later, optional phase.
- **Signaling between clients** uses Mumble's `PluginDataTransmission` protobuf message, sent directly from the forked client code.

---

## 2. Repo layout

```
mumble-share/
├── server/
│   ├── docker-compose.yml
│   ├── .env.example            # DOMAIN, LIVEKIT_API_KEY/SECRET, ICE_SECRET
│   ├── caddy/Caddyfile
│   ├── livekit/livekit.yaml
│   ├── murmur/                 # mumble-server.ini overrides, ICE enabled
│   ├── token-service/          # FastAPI + zeroc-ice + livekit-api, Dockerfile
│   ├── share-page/             # index.html + livekit-client bundle
│   └── landing/                # static download page
├── client/                     # git submodule: your fork of mumble-voip/mumble
└── .github/workflows/
    ├── client-build.yml        # Linux AppImage + Windows MSI
    └── server-images.yml       # build/push token-service image
```

---

## 3. Phases

### Phase 0: Spikes (prove the risky parts first)

1. **Build stock Mumble from source** on Linux and Windows (CMake + vcpkg on Windows). Note which Qt major version the current `master` / latest release uses (5.15 vs 6). This decides everything in step 2.
2. **Screen capture in QtWebEngine.** In a 50-line Qt test app, load a page that calls `getDisplayMedia()`:
   - Qt 6.7+: handle `QWebEnginePage::desktopMediaRequested` and show your own screen/window picker.
   - Qt 5.15: only the `DesktopVideoCapture` feature permission exists, with no picker (it grabs the primary screen). Acceptable for v1, or a reason to push Qt 6.
   - Test on **Wayland** (PipeWire portal) and X11, plus Windows.
3. **LiveKit hello world:** run `livekit-server --dev`, publish a screen from Chrome, view it from a second machine.

Exit: you know the Qt version, and screen capture works inside QtWebEngine on all 3 targets (Windows, Linux X11, Linux Wayland). If Wayland fails, decide now: X11-only for v1, or the native-capture path.

### Phase 1: Server stack (Docker Compose)

Services:

| Service | Image | Ports | Notes |
|---|---|---|---|
| `murmur` | `mumblevoip/mumble-server` | 64738/tcp+udp | ICE enabled, bound to internal network only, `icesecretwrite` set |
| `livekit` | `livekit/livekit-server` | 7881/tcp, 7882/udp, 3478/udp, 5349/tcp | `network_mode: host` recommended by LiveKit for media ports |
| `token-service` | built locally | internal 8000 | talks to Murmur ICE + LiveKit API |
| `caddy` | `caddy:2` | 80, 443 | auto TLS, serves landing + share page, proxies `/api` and `lk.<domain>` |

`livekit.yaml` essentials:
- `keys:` one API key/secret pair (from `.env`)
- `rtc.tcp_port: 7881`, `rtc.udp_port: 7882` (single-port UDP mux, easier firewalling)
- `rtc.use_external_ip: true`
- `turn.enabled: true`, `udp_port: 3478`, `tls_port: 5349`, `domain: turn.<domain>` (Caddy-issued cert mounted in)
- `room.empty_timeout` short, `room.max_participants` set to your cap

Exit: `docker compose up -d` on a fresh VPS gives working Murmur voice, a reachable `wss://lk.<domain>`, and TLS on everything.

### Phase 2: Token service (auth bridge)

Endpoints:
1. `POST /api/challenge` `{session_id}`
   - Via ICE: confirm that session exists, read its username and current channel.
   - Generate a one-time code (short TTL, e.g. 60s, stored in memory), send it to that session as a Murmur text message prefixed `lkauth:`.
2. `POST /api/token` `{session_id, code}`
   - Check the code, re-read the user's channel through ICE, return a LiveKit JWT:
     - `identity` = Mumble username (registered users only, if you want to block guests)
     - `room` = `ch-<channel_id>`
     - `canSubscribe: true`, `canPublish: true`, `canPublishSources: ["screen_share", "screen_share_audio"]` (no camera or mic through LiveKit)
     - short TTL
3. `GET /api/rooms/<channel_id>/sharers` (authenticated): lists current screen-share publishers through LiveKit's RoomService. Late joiners use this to see who's already sharing.

Optional: respect Mumble ACLs by checking a custom permission or group (e.g. `screenshare`) through ICE before granting `canPublish`.

Exit: with a stock Mumble client connected, you can get a code in chat, exchange it for a token, and join the room in a browser.

### Phase 3: Share page (`server/share-page/`)

Plain HTML + `livekit-client`, no framework needed:
- Reads the token and LiveKit URL from the URL fragment (`#token=...&url=...`). The fragment never reaches server logs.
- **Sharer mode:** `room.localParticipant.setScreenShareEnabled(true, { audio: true })`, simulcast on, with a settings dropdown for 1080p30 / 720p30 / text-mode (high resolution, low fps).
- **Viewer mode:** subscribe to all `screen_share` tracks, one tile per sharer, click a tile to focus it, fullscreen button.
- Talks to the Qt side through `QWebChannel` (events: `started`, `stopped`, `error`, `viewerCount`).

Exit: two browser tabs, one shares and one views, using tokens from Phase 2.

### Phase 4: Client fork

1. **Rebrand.** Rename the app, icons and data directory so it installs alongside stock Mumble. Keep the BSD-3 license and attribution. Point the version check and update URL at your own landing page (or turn them off).
2. **Auth flow (C++).** On connect or channel change:
   - Intercept incoming text messages starting with `lkauth:` and keep them out of the chat log.
   - Call `/api/challenge`, wait for the code, call `/api/token`, cache the token until it expires or the channel changes.
3. **Share button.** Toolbar action + menu entry + global shortcut. It opens a dock widget with `QWebEngineView` loading `https://<domain>/share/#mode=share&token=...`. Grant only the desktop-capture permission, and only for your own origin.
4. **Signaling over Mumble.** Send a `PluginDataTransmission` with data ID `screenshare/v1` and a JSON payload `{"type":"start"|"stop","user":"...","channel":N}` to everyone in the channel.
   - When a start arrives: show a "<user> is sharing. Watch" banner, or auto-open the viewer dock (make it a setting).
   - On channel join: call `/sharers` to catch shares already running.
   - Stock Mumble clients ignore unknown data IDs, so mixed clients are safe.
5. **Indicators.** Add a screen icon next to sharing users in the user tree.
6. **Cleanup.** Stop sharing when the user changes channel, disconnects or closes the dock. Rely on LiveKit's disconnect handling as the fallback.

Exit: 2 forked clients on different networks (one behind strict NAT, which forces TURN) can share and view with one click, and a stock Mumble client in the same channel still works for voice.

### Phase 5: Packaging, CI and landing page

1. **GitHub Actions matrix** (`client-build.yml`):
   - Linux: Ubuntu runner, build, then package an **AppImage** with `linuxdeploy` + the Qt plugin (QtWebEngine needs its `QtWebEngineProcess` and resources bundled; check this explicitly). Optional: a `.deb`.
   - Windows: MSVC + vcpkg, `windeployqt`, then the Mumble **MSI** (WiX) or a zip.
   - On tag `v*`: attach artifacts to a GitHub Release, and generate `SHA256SUMS`.
2. **Landing page** (`server/landing/`): one static page.
   - Detects OS and highlights the right download.
   - Download links point at the latest GitHub Release assets, or at files mirrored onto the server (better if GitHub downloads are unreliable for your users). A tiny deploy step in CI can `rsync` releases into `landing/downloads/`.
   - A "Connect" button with a `mumble://<domain>/?version=1.2.0` link, and the server address for manual setup.
   - Checksums and a short install note (AppImage `chmod +x`, Windows SmartScreen warning until you code-sign).
3. **Server images** (`server-images.yml`): build the token-service image and push it to GHCR on change.

Exit: a new user opens the landing page, installs the client and joins voice + screen share with no manual config.

### Phase 6: Hardening

- Rate-limit `/api/challenge` and `/api/token` (per IP + per session).
- Firewall: only 80/443, 64738, 7881, 7882/udp, 3478/udp and 5349 open. ICE never exposed.
- LiveKit webhooks → token service for logging start/stop events (optional).
- Load test: one sharer, N headless viewers (`lk load-test` from the LiveKit CLI), and watch server egress + CPU.
- Bandwidth sizing: egress ≈ viewers × bitrate. Simulcast lets weak viewers drop to lower layers.
- Code signing for Windows (removes the SmartScreen warning), when it's worth the cost.

### Phase 7 (optional): native capture

Replace the web view with LiveKit's Rust SDK (through its C FFI) + native capture (DXGI Desktop Duplication on Windows, PipeWire portal on Linux) and render with Qt. Only do this if the web view is a real problem (memory use, Wayland issues, or Qt 5 lacking a picker).

---

## 4. Open questions to settle early

1. Which Qt version does current Mumble use, and does QtWebEngine capture work on Wayland there? (Phase 0)
2. Registered users only for sharing, or guests too?
3. Max viewers per share, which drives VPS size and bandwidth.
4. Downloads from GitHub Releases or mirrored on your server?
5. Is a domain + TLS available, or does it need to work by IP only? (TURN-TLS and `getDisplayMedia` both need HTTPS, so a domain is close to mandatory.)

## 5. Reference links

- Mumble source: https://github.com/mumble-voip/mumble
- Mumble server Docker: https://github.com/mumble-voip/mumble-docker
- Murmur ICE interface (MumbleServer.ice) in the Mumble repo under `src/murmur/`
- LiveKit server + config: https://docs.livekit.io/home/self-hosting/deployment/
- LiveKit JS client: https://github.com/livekit/client-sdk-js
- LiveKit Python server API: https://github.com/livekit/python-sdks
