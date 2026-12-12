# mumble-share

Self-hosted Mumble voice with screen sharing. Murmur carries voice, LiveKit carries screen video, and a small token service ties the two together so your Mumble identity is your screen-share identity. Nobody needs a second account.

## Who can do what

| Client | Voice | Watch screens | Share screen |
|---|---|---|---|
| Custom client (Mumble fork + share-helper) | ✅ | ✅ in the app | ✅ one click |
| Any stock Mumble client | ✅ | ✅ in the browser (`/watch/`) | ✅ in the browser (`/watch/`) |

## Pages

- [How it works](How-It-Works): components, ports, sign-in flows, rooms and tokens
- [Server deployment](Server-Deployment): from an empty VPS to a working server
- [Configuration](Configuration): every `.env` setting and what it changes
- [Clients](Clients): the custom client, share-helper, and the browser flow for stock clients
- [Troubleshooting](Troubleshooting): health checks, common problems and fixes

## Repositories

| Repo | What's in it |
|---|---|
| [Moosavim693/mumble-share](https://github.com/Moosavim693/mumble-share) | Server: Docker Compose stack, token service, web pages, landing page |
| [Moosavim693/mumble](https://github.com/Moosavim693/mumble) (branch `screenshare`) | Client: Mumble 1.6 fork, share-helper, Linux AppImage / tar.gz build |

These pages live in the `wiki/` folder of the server repo. Edit them there; a workflow publishes them here on every push to `main`.
