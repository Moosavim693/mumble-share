// Screen-share UI, loaded by share-helper as
//   https://DOMAIN/share/#mode=share|view&url=wss://lk.DOMAIN&token=JWT
// share-helper injects window.shareBridge = { notify(type, json) } through QWebChannel.
(() => {
  const { Room, RoomEvent, Track, ScreenSharePresets } = LivekitClient;

  const params = new URLSearchParams(location.hash.slice(1));
  const url = params.get("url");
  const token = params.get("token");
  const mode = params.get("mode") === "share" ? "share" : "view";
  history.replaceState(null, "", location.pathname); // keep the token out of the address bar

  const $ = (id) => document.getElementById(id);
  const grid = $("grid"), empty = $("empty"), statusEl = $("status");
  const toggle = $("toggle"), quality = $("quality");

  const QUALITY = {
    "1080p30": { preset: ScreenSharePresets.h1080fps30, hint: "motion" },
    "720p30": { preset: ScreenSharePresets.h720fps30, hint: "motion" },
    "text": { preset: ScreenSharePresets.h1080fps15, hint: "detail" },
  };

  // Events for share-helper. The bridge arrives asynchronously (QWebChannel), so
  // queue until it fires "sharebridgeready". In a plain browser nothing listens.
  const pending = [];
  const send = (type, data) => { try { window.shareBridge.notify(type, JSON.stringify(data)); } catch (_) {} };
  window.addEventListener("sharebridgeready", () => { pending.splice(0).forEach(([t, d]) => send(t, d)); });
  const emit = (type, data = {}) => {
    console.log("[share]", type, data);
    if (window.shareBridge) send(type, data); else pending.push([type, data]);
  };
  const setStatus = (text) => { statusEl.textContent = text; };

  if (!url || !token) { setStatus("Missing url or token."); emit("error", { reason: "missing-params" }); return; }

  const room = new Room({ adaptiveStream: true, dynacast: true });
  const tiles = new Map(); // participant identity -> tile element

  function addTile(participant, track) {
    let tile = tiles.get(participant.identity);
    if (!tile) {
      tile = document.createElement("div");
      tile.className = "tile";
      tile.innerHTML = `<span class="name"></span>`;
      tile.querySelector(".name").textContent = participant.name || participant.identity;
      tile.addEventListener("click", () => document.fullscreenElement ? document.exitFullscreen() : tile.requestFullscreen());
      grid.appendChild(tile);
      tiles.set(participant.identity, tile);
    }
    const el = track.attach();
    el.muted = track.kind === "video";
    tile.appendChild(el);
    empty.hidden = tiles.size > 0;
  }

  function removeTile(participant, track) {
    track.detach().forEach((el) => el.remove());
    const tile = tiles.get(participant.identity);
    if (tile && !tile.querySelector("video")) { tile.remove(); tiles.delete(participant.identity); }
    empty.hidden = tiles.size > 0;
  }

  const viewerCount = () => emit("viewers", { count: room.remoteParticipants.size });

  room
    .on(RoomEvent.TrackSubscribed, (track, _pub, participant) => {
      if (track.source === Track.Source.ScreenShare || track.source === Track.Source.ScreenShareAudio) addTile(participant, track);
    })
    .on(RoomEvent.TrackUnsubscribed, (track, _pub, participant) => removeTile(participant, track))
    .on(RoomEvent.ParticipantConnected, viewerCount)
    .on(RoomEvent.ParticipantDisconnected, viewerCount)
    .on(RoomEvent.LocalTrackUnpublished, (pub) => {
      // Fires when the user hits the OS/browser "Stop sharing" control too.
      if (pub.source === Track.Source.ScreenShare) setSharing(false, true);
    })
    .on(RoomEvent.SignalConnected, () => setStatus("Signaling connected, setting up media…"))
    .on(RoomEvent.Reconnecting, () => setStatus("Connection lost, reconnecting…"))
    .on(RoomEvent.Reconnected, () => setStatus(sharing ? "You are sharing your screen." : "Reconnected."))
    .on(RoomEvent.Disconnected, (reason) => { setStatus(`Disconnected (reason ${reason}).`); emit("disconnected", { reason }); });

  let sharing = false;

  async function setSharing(on, alreadyStopped = false) {
    try {
      if (on) {
        const q = QUALITY[quality.value];
        await room.localParticipant.setScreenShareEnabled(
          true,
          { audio: true, resolution: q.preset.resolution, contentHint: q.hint },
          { screenShareEncoding: q.preset.encoding },
        );
      } else if (!alreadyStopped) {
        await room.localParticipant.setScreenShareEnabled(false);
      }
      sharing = on;
      toggle.textContent = on ? "Stop sharing" : "Start sharing";
      toggle.className = on ? "danger" : "primary";
      quality.disabled = on;
      setStatus(on ? "You are sharing your screen." : "Not sharing.");
      emit(on ? "started" : "stopped");
    } catch (err) {
      setStatus(`Could not share: ${err.message}`);
      emit("error", { reason: "share-failed", message: err.message });
    }
  }

  toggle.addEventListener("click", () => setSharing(!sharing));

  (async () => {
    try {
      await room.connect(url, token);
      emit("connected", { room: room.name, mode });
      viewerCount();
      const canShare = !!navigator.mediaDevices?.getDisplayMedia;
      toggle.hidden = !canShare;
      quality.hidden = !canShare;
      if (mode === "share" && canShare) {
        await setSharing(true);
      } else {
        setStatus(`Watching${params.get("name") ? " as " + params.get("name") : ""}. Press "Start sharing" to share your own screen.`);
      }
    } catch (err) {
      const msg = String(err?.message || err);
      const media = /pc connection|ice|peer ?connection|timed out/i.test(msg);
      setStatus(media
        ? `Media connection failed: ${msg}. The server answered, but UDP 7882 and TCP 7881 on the server look unreachable from this network.`
        : `Connection failed: ${msg}`);
      emit("error", { reason: media ? "media-failed" : "connect-failed", message: msg });
    }
  })();
})();
