"""Bridges Mumble identities to LiveKit access tokens.

1. A client connected to Murmur calls POST /api/challenge {"session": N}.
2. We look the session up over Ice and send it a private text message
   "lkauth:<code>". The forked client hides these messages.
3. The client calls POST /api/token {"session": N, "code": "..."}. We re-read its
   channel over Ice and return a LiveKit JWT for room "ch-<channel id>".
"""

import json
import logging
import os
import secrets
import threading
import time
from datetime import timedelta

from fastapi import FastAPI, Header, HTTPException, Request
from livekit import api as lk
from pydantic import BaseModel

from murmur import Murmur

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("token-service")

CODE_TTL_S = 60
MAX_CODE_ATTEMPTS = 5
TOKEN_TTL = timedelta(hours=2)
RATE_LIMIT = (20, 60)  # requests per window (seconds) per client IP

LIVEKIT_URL = os.environ["LIVEKIT_URL"]
LIVEKIT_PUBLIC_URL = os.environ["LIVEKIT_PUBLIC_URL"]
LK_KEY = os.environ["LIVEKIT_API_KEY"]
LK_SECRET = os.environ["LIVEKIT_API_SECRET"]
REQUIRE_REGISTERED = os.environ.get("REQUIRE_REGISTERED", "true").lower() == "true"

murmur = Murmur(os.environ["ICE_PROXY"], os.environ["ICE_SECRET"])
app = FastAPI(title="mumble-share token service")

_lock = threading.Lock()
_challenges: dict[int, dict] = {}
_hits: dict[str, list[float]] = {}


class ChallengeIn(BaseModel):
    session: int


class TokenIn(BaseModel):
    session: int
    code: str


def room_for(channel_id: int) -> str:
    return f"ch-{channel_id}"


def rate_limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    limit, window = RATE_LIMIT
    now = time.time()
    with _lock:
        hits = [t for t in _hits.get(ip, []) if now - t < window]
        if len(hits) >= limit:
            raise HTTPException(429, "Too many requests")
        hits.append(now)
        _hits[ip] = hits


def require_user(session: int):
    user = murmur.user(session)
    if user is None:
        raise HTTPException(404, "No such Mumble session")
    if REQUIRE_REGISTERED and user.userid < 0:
        raise HTTPException(403, "Register on the Mumble server to use screen sharing")
    return user


@app.get("/api/health")
def health():
    return {"ok": True, "murmur": murmur.ping()}


@app.post("/api/challenge")
def challenge(body: ChallengeIn, request: Request):
    rate_limit(request)
    require_user(body.session)
    code = secrets.token_urlsafe(16)
    with _lock:
        _challenges[body.session] = {"code": code, "expires": time.time() + CODE_TTL_S, "attempts": 0}
    murmur.send_private(body.session, f"lkauth:{code}")
    return {"expires_in": CODE_TTL_S}


@app.post("/api/token")
def token(body: TokenIn, request: Request):
    rate_limit(request)
    with _lock:
        entry = _challenges.get(body.session)
        if not entry or entry["expires"] < time.time():
            _challenges.pop(body.session, None)
            raise HTTPException(401, "Challenge expired, request a new one")
        entry["attempts"] += 1
        if entry["attempts"] > MAX_CODE_ATTEMPTS:
            _challenges.pop(body.session, None)
            raise HTTPException(401, "Too many attempts")
        if not secrets.compare_digest(entry["code"], body.code):
            raise HTTPException(401, "Wrong code")
        _challenges.pop(body.session, None)

    user = require_user(body.session)
    room = room_for(user.channel)
    identity = f"u{user.userid}" if user.userid >= 0 else f"s{body.session}"
    jwt = (
        lk.AccessToken(LK_KEY, LK_SECRET)
        .with_identity(identity)
        .with_name(user.name)
        .with_metadata(json.dumps({"session": body.session, "channel": user.channel}))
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
    return {"token": jwt, "url": LIVEKIT_PUBLIC_URL, "room": room, "identity": identity}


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
