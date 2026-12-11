"""Bridges Mumble identities to LiveKit access tokens.

Custom client flow (automatic, hidden from the user):
  1. POST /api/challenge {"session": N}  -> we send the session a private
     message "lkauth:<code>" over Ice; the forked client hides it.
  2. POST /api/token {"session": N, "code": "..."} -> LiveKit JWT for "ch-<channel>".

Browser flow (for people on the stock Mumble client):
  1. POST /api/web/challenge {"username": "..."} -> we send that Mumble user a
     visible chat message with a 6-digit code.
  2. POST /api/web/token {"username": "...", "code": "123456"} -> LiveKit JWT.
  Possession of the connected Mumble session is the proof of identity.

LiveKit webhooks (POST /api/livekit/webhook) announce shares in the channel chat,
with a link to the browser viewer, so stock-client users know about them.
"""

import json
import logging
import os
import secrets
import threading
import time
from datetime import timedelta
from html import escape

from fastapi import FastAPI, Header, HTTPException, Request
from livekit import api as lk
from pydantic import BaseModel, Field

from murmur import Murmur

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("token-service")

CODE_TTL_S = 60
WEB_CODE_TTL_S = 120
WEB_CODE_COOLDOWN_S = 20
MAX_CODE_ATTEMPTS = 5
TOKEN_TTL = timedelta(hours=4)
RATE_LIMIT = (20, 60)  # requests per window (seconds) per client IP

PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
LIVEKIT_URL = os.environ["LIVEKIT_URL"]
LIVEKIT_PUBLIC_URL = os.environ["LIVEKIT_PUBLIC_URL"]
LK_KEY = os.environ["LIVEKIT_API_KEY"]
LK_SECRET = os.environ["LIVEKIT_API_SECRET"]
REQUIRE_REGISTERED = os.environ.get("REQUIRE_REGISTERED", "false").lower() == "true"
ANNOUNCE_IN_CHANNEL = os.environ.get("ANNOUNCE_IN_CHANNEL", "true").lower() == "true"
ADVERTISE_IN_WELCOME = os.environ.get("ADVERTISE_IN_WELCOME", "true").lower() == "true"

murmur = Murmur(os.environ["ICE_PROXY"], os.environ["ICE_SECRET"])
app = FastAPI(title="mumble-share token service")


def _advertise_loop() -> None:
    """Tag Murmur's welcome text so forked clients find us. Retries until Murmur is up."""
    while True:
        try:
            changed = murmur.ensure_welcome_tag(PUBLIC_BASE_URL)
            log.info("welcome text %s", "tagged" if changed else "already tagged")
            return
        except Exception as e:  # Murmur still starting, Ice not ready, ...
            log.info("welcome text not tagged yet (%s), retrying in 10 s", e)
            time.sleep(10)


if ADVERTISE_IN_WELCOME and PUBLIC_BASE_URL.startswith("https://"):
    threading.Thread(target=_advertise_loop, name="advertise", daemon=True).start()

_lock = threading.Lock()
_challenges: dict[str, dict] = {}  # key: "c:<session>" (client) or "w:<session>" (web)
_hits: dict[str, list[float]] = {}


class ChallengeIn(BaseModel):
    session: int


class TokenIn(BaseModel):
    session: int
    code: str = Field(max_length=64)


class WebChallengeIn(BaseModel):
    username: str = Field(min_length=1, max_length=128)


class WebTokenIn(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=6)


# ---------- helpers ----------

def room_for(channel_id: int) -> str:
    return f"ch-{channel_id}"


def channel_of(room: str) -> int | None:
    try:
        return int(room.removeprefix("ch-")) if room.startswith("ch-") else None
    except ValueError:
        return None


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def rate_limit(key: str) -> None:
    limit, window = RATE_LIMIT
    now = time.time()
    with _lock:
        hits = [t for t in _hits.get(key, []) if now - t < window]
        if len(hits) >= limit:
            raise HTTPException(429, "Too many requests, slow down")
        hits.append(now)
        _hits[key] = hits


def check_allowed(user) -> None:
    if REQUIRE_REGISTERED and user.userid < 0:
        raise HTTPException(403, "Register on the Mumble server to use screen sharing")


def require_session(session: int):
    user = murmur.user(session)
    if user is None:
        raise HTTPException(404, "No such Mumble session")
    check_allowed(user)
    return user


def require_username(username: str):
    matches = murmur.find_by_name(username)
    if not matches:
        raise HTTPException(404, "That name isn't connected to the Mumble server right now")
    if len(matches) > 1:
        raise HTTPException(409, "Several users have that name. Rename yourself in Mumble first")
    check_allowed(matches[0])
    return matches[0]


def new_challenge(key: str, code: str, ttl: int) -> None:
    with _lock:
        prev = _challenges.get(key)
        if prev and key.startswith("w:") and time.time() - prev["created"] < WEB_CODE_COOLDOWN_S:
            raise HTTPException(429, "A code was just sent. Check your Mumble chat")
        _challenges[key] = {"code": code, "expires": time.time() + ttl, "attempts": 0, "created": time.time()}


def consume_challenge(key: str, code: str) -> None:
    with _lock:
        entry = _challenges.get(key)
        if not entry or entry["expires"] < time.time():
            _challenges.pop(key, None)
            raise HTTPException(401, "Code expired, request a new one")
        entry["attempts"] += 1
        if entry["attempts"] > MAX_CODE_ATTEMPTS:
            _challenges.pop(key, None)
            raise HTTPException(401, "Too many attempts, request a new code")
        if not secrets.compare_digest(entry["code"], code.strip()):
            raise HTTPException(401, "Wrong code")
        _challenges.pop(key, None)


def issue_token(user, suffix: str = "") -> dict:
    room = room_for(user.channel)
    base = f"u{user.userid}" if user.userid >= 0 else f"s{user.session}"
    identity = base + suffix
    jwt = (
        lk.AccessToken(LK_KEY, LK_SECRET)
        .with_identity(identity)
        .with_name(user.name)
        .with_metadata(json.dumps({"session": user.session, "channel": user.channel}))
        .with_ttl(TOKEN_TTL)
        .with_grants(
            lk.VideoGrants(
                room_join=True,
                room=room,
                can_publish=True,
                can_subscribe=True,
                can_publish_data=False,
                can_publish_sources=["screen_share", "screen_share_audio"],
            )
        )
        .to_jwt()
    )
    log.info("token issued identity=%s room=%s", identity, room)
    return {"token": jwt, "url": LIVEKIT_PUBLIC_URL, "room": room, "identity": identity, "name": user.name}


# ---------- endpoints ----------

@app.get("/api/health")
def health():
    return {"ok": True, "murmur": murmur.ping()}


@app.post("/api/challenge")
def challenge(body: ChallengeIn, request: Request):
    rate_limit(client_ip(request))
    require_session(body.session)
    code = secrets.token_urlsafe(16)
    new_challenge(f"c:{body.session}", code, CODE_TTL_S)
    murmur.send_private(body.session, f"lkauth:{code}")
    return {"expires_in": CODE_TTL_S}


@app.post("/api/token")
def token(body: TokenIn, request: Request):
    rate_limit(client_ip(request))
    consume_challenge(f"c:{body.session}", body.code)
    return issue_token(require_session(body.session))


@app.post("/api/web/challenge")
def web_challenge(body: WebChallengeIn, request: Request):
    rate_limit(client_ip(request))
    user = require_username(body.username)
    code = f"{secrets.randbelow(1_000_000):06d}"
    new_challenge(f"w:{user.session}", code, WEB_CODE_TTL_S)
    murmur.send_private(
        user.session,
        f"Screen-share login code: <b>{code}</b> (valid 2 minutes).<br>"
        f"Ignore this if you didn't ask for it.",
    )
    return {"expires_in": WEB_CODE_TTL_S}


@app.post("/api/web/token")
def web_token(body: WebTokenIn, request: Request):
    rate_limit(client_ip(request))
    user = require_username(body.username)
    consume_challenge(f"w:{user.session}", body.code)
    # "-web" so a browser tab doesn't kick the same user's desktop client out of the room
    return issue_token(user, suffix="-web")


@app.get("/api/rooms/{channel_id}/sharers")
async def sharers(channel_id: int, authorization: str = Header(default="")):
    """Who is sharing in a channel. Auth: the caller's own LiveKit token for that room."""
    room = room_for(channel_id)
    raw = authorization.removeprefix("Bearer ").strip()
    try:
        claims = lk.TokenVerifier(LK_KEY, LK_SECRET).verify(raw)
    except Exception:
        raise HTTPException(401, "Invalid token")
    if not claims.video or claims.video.room != room:
        raise HTTPException(403, "Token is for another room")

    async with lk.LiveKitAPI(LIVEKIT_URL, LK_KEY, LK_SECRET) as client:
        try:
            res = await client.room.list_participants(lk.ListParticipantsRequest(room=room))
        except Exception:
            return {"room": room, "sharers": []}
    out = [
        {"identity": p.identity, "name": p.name}
        for p in res.participants
        if any(t.source == lk.TrackSource.SCREEN_SHARE for t in p.tracks)
    ]
    return {"room": room, "sharers": out}


@app.post("/api/livekit/webhook")
async def livekit_webhook(request: Request, authorization: str = Header(default="")):
    body = (await request.body()).decode()
    try:
        event = lk.WebhookReceiver(lk.TokenVerifier(LK_KEY, LK_SECRET)).receive(body, authorization)
    except Exception:
        raise HTTPException(401, "Bad webhook signature")

    if not ANNOUNCE_IN_CHANNEL or event.event not in ("track_published", "track_unpublished"):
        return {"ok": True}
    if event.track.source != lk.TrackSource.SCREEN_SHARE:
        return {"ok": True}
    channel = channel_of(event.room.name)
    if channel is None:
        return {"ok": True}

    name = escape(event.participant.name or event.participant.identity)
    if event.event == "track_published":
        link = f"{PUBLIC_BASE_URL}/watch/" if PUBLIC_BASE_URL else "/watch/"
        text = f"🖥️ <b>{name}</b> started sharing their screen. <a href=\"{link}\">Watch in your browser</a>"
    else:
        text = f"🖥️ <b>{name}</b> stopped sharing."
    try:
        murmur.send_channel(channel, text)
    except Exception:
        log.warning("could not announce in channel %s", channel, exc_info=True)
    return {"ok": True}
