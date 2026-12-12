# How it works

## The pieces

```
                         ┌───────────────────────────── Docker host ─────────────────────────────┐
Internet ─443─► reverse  │ web (nginx) ─┬─ /, /share/, /watch/   static pages                      │
                proxy ──►│              ├─ /api/  ─► token-service ──Ice :6502──► murmur           │
                (TLS)    │              └─ /rtc   ─► livekit :7880 (signaling)                     │
Internet ─64738 tcp/udp─►│ murmur (voice)                                                         │
Internet ─7881/tcp ─────►│ livekit (screen-share media, TCP fallback)                             │
Internet ─7882/udp ─────►│ livekit (screen-share media)                                           │
                         └────────────────────────────────────────────────────────────────────────┘
```

| Service | Image | Job | Ports |
|---|---|---|---|
| `murmur` | `ghcr.io/mumble-voip/mumble-server:v1.5.939` | Voice server. Users, channels, ACLs. | 64738 tcp+udp public. Ice 6502 on the Docker network only. |
| `livekit` | `livekit/livekit-server:v1.14.0` | SFU: takes one screen stream from the sharer and forwards it to every viewer. | 7881/tcp and 7882/udp public (media). 7880 internal (signaling and API). |
| `token-service` | `ghcr.io/moosavim693/mumble-share-token-service` | Proves who you are through Murmur, then hands out LiveKit tokens. Posts "started sharing" messages. | 8000, internal only. |
| `web` | `nginx:stable-alpine` | One HTTP entrypoint for the reverse proxy. Serves the pages and routes `/api/` and `/rtc`. | 80, reached only by the reverse proxy over its Docker network. |

Your reverse proxy (Nginx Proxy Manager on the reference setup) terminates TLS for the domain and forwards everything to `web`. Ice (6502) and LiveKit's API port (7880) are never published.

## Rooms and tokens

- Every Mumble channel maps to one LiveKit room named `ch-<channel id>`. You only see screens shared in the channel you're in.
- A token is a LiveKit JWT signed with `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET`. It's valid for 4 hours and lets you:
  - join one room (your channel when the token was issued)
  - subscribe to everything in it
  - publish only `screen_share` and `screen_share_audio` (no camera, no mic, no data messages)
- Identity: `u<user id>` for registered Mumble users, `s<session>` for unregistered ones. Browser tokens get a `-web` suffix, so a browser tab doesn't kick the same person's desktop client out of the room.

## How the custom client finds the server

At startup the token service adds an HTML comment to Murmur's welcome text:

```html
<!-- mumble-share:https://voice.example.com -->
```

Stock clients render nothing for a comment. The custom client looks for it when it connects. If it finds one, it logs *"Screen sharing is available on this server"* and turns on the **Share screen** and **Watch screens** buttons. Any welcome text you already had is kept; only the tag is added or replaced. Turn this off with `ADVERTISE_IN_WELCOME=false`.

## Sign-in: custom client (automatic)

1. You click **Share screen** or **Watch screens**.
2. Client → `POST /api/challenge {"session": <your Mumble session id>}`.
3. The token service asks Murmur (over Ice) to send that session a private message, `lkauth:<random code>`. The custom client hides it. The code is valid for 60 seconds; the client gives up if it hasn't arrived within 15.
4. Client → `POST /api/token {"session": …, "code": …}` → gets a LiveKit token.
5. The client starts `share-helper --background` if it isn't running and tells it to open `https://DOMAIN/share/` with the token, over a local socket.
6. The share page connects to `wss://DOMAIN/rtc` (signaling, through the reverse proxy), then sends and receives media on 7882/udp, or 7881/tcp when UDP is blocked.

Only someone who controls that Mumble session receives the code, so the session is the proof of identity.

## Sign-in: browser (stock Mumble clients)

1. Open `https://DOMAIN/watch/` and type your Mumble name.
2. `POST /api/web/challenge {"username": …}`. The server finds the connected user with that name and sends them a visible chat message with a 6-digit code.
3. You type the code. `POST /api/web/token` → token. The page moves to `/share/` with the token in the URL fragment (`#…`), which browsers never send to the server.
4. You're watching. **Start sharing** appears if the browser can capture the screen.

Limits: a code lasts 2 minutes, allows 5 tries, and a new one can be requested every 20 seconds. The name must match exactly one connected user (case doesn't matter).

## Announcements

LiveKit calls the token service's webhook (`/api/livekit/webhook`, signed with the API key) whenever a track starts or stops. For screen-share tracks it posts to that Mumble channel:

> 🖥️ **Alice** started sharing their screen. [Watch in your browser](https://voice.example.com/watch/)

The custom client rewrites that link so it opens the viewer in share-helper instead of the browser. Turn announcements off with `ANNOUNCE_IN_CHANNEL=false`.

## Changing channels

- Custom client, watching: it re-joins the new channel's room by itself.
- Custom client, sharing: the share stops (it was meant for the old channel).
- Browser: the tab stays in the room it joined. Open `/watch/` again to follow you to the new channel.

## Security notes

- Ice and the LiveKit API are reachable only inside the Docker network. Secrets live in `server/.env` (mode 600).
- `REQUIRE_REGISTERED=true` limits screen sharing to registered Mumble users.
- The token API allows 20 requests per minute per client IP.
- Pending codes are kept in memory. Restarting the token service cancels them; just request a new one.
