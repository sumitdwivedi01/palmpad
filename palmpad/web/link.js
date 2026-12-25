// The connection to the laptop. Two kinds, behind one small interface:
//
//   direct     WebRTC data channels, straight to the laptop. Used when this page
//              comes from a normal website. Encrypted, no certificate warning.
//   websocket  Used when the laptop itself served this page.
//
// direct.py explains how "direct" works without a server in between.

const WEBSITE = "https://palmpad.vercel.app/app/"; // also in pairing.py
const OPEN_TIMEOUT_MS = 5000;
// Touch frames travel without retransmission, so a late one never holds up the
// next. Frames that start or end a touch are repeated in case one gets lost.
const REPEAT_AFTER_MS = [4, 20];

// The part of the link after "#": either just the key (page served by the
// laptop) or k=key & f=fingerprint & a=addresses & p=port & n=name.
export function parsePairing(hash) {
  const text = hash.replace(/^#/, "");
  if (!text) return null;
  if (!text.includes("=")) return { key: text };
  const fields = new URLSearchParams(text);
  const pairing = {
    key: fields.get("k"),
    fingerprint: fields.get("f"),
    addresses: (fields.get("a") ?? "").split(",").filter(isAddress),
    port: Number(fields.get("p")),
    name: fields.get("n") ?? "",
  };
  const valid =
    pairing.key &&
    /^[\w-]{43}$/.test(pairing.fingerprint ?? "") &&
    pairing.addresses.length > 0 &&
    pairing.port > 0 &&
    pairing.port < 65536;
  return valid ? pairing : null;
}

// What a scanned code is for the page at `page`: a pairing, or the reason why it is none.
// Nothing else is ever opened.
export function readCode(text, page) {
  let url;
  try {
    url = new URL(text);
  } catch {
    return { problem: "other" };
  }
  const pairing = parsePairing(url.hash);
  // Codes without a fingerprint come from `palmpad --local`. They only work on the page
  // which that laptop serves itself.
  const fromLaptop = isAddress(url.hostname) || url.hostname === "localhost";
  if (!pairing || (!pairing.fingerprint && !fromLaptop)) return { problem: "other" };
  if (url.origin === page.origin && url.pathname === page.pathname) return { pairing, hash: url.hash };
  // Only for PalmPad's own addresses, so that nobody is sent to somebody else's page.
  const known = pairing.fingerprint
    ? url.origin + url.pathname === WEBSITE
    : url.pathname === "/" && /^[\w-]{20,}$/.test(pairing.key);
  return { problem: known ? "elsewhere" : "other" };
}

const isAddress = (text) => /^\d{1,3}(\.\d{1,3}){3}$/.test(text);
const isHostname = (text) => /^[a-z0-9-]{1,63}$/i.test(text);

export function openLink(pairing, handlers) {
  return pairing.fingerprint ? openDirect(pairing, handlers) : openSocket(handlers);
}

function openSocket({ onopen, onmessage, onclose }) {
  const url = new URL("ws", location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(url);
  socket.binaryType = "arraybuffer";
  const timer = setTimeout(() => socket.close(), OPEN_TIMEOUT_MS);
  socket.onopen = () => {
    clearTimeout(timer);
    onopen();
  };
  socket.onmessage = (event) => onmessage(event.data);
  socket.onclose = () => {
    clearTimeout(timer);
    onclose();
  };
  const isOpen = () => socket.readyState === WebSocket.OPEN;
  return {
    send: (text) => isOpen() && socket.send(text),
    sendTouch: (frame) => isOpen() && socket.send(frame),
    backlog: () => socket.bufferedAmount,
    close: () => socket.close(),
  };
}

function openDirect(pairing, { onopen, onmessage, onclose }) {
  const peer = new RTCPeerConnection({ iceServers: [] });
  const control = peer.createDataChannel("control");
  const touch = peer.createDataChannel("touch", { ordered: false, maxRetransmits: 0 });
  let finished = false;

  const finish = () => {
    if (finished) return;
    finished = true;
    clearTimeout(timer);
    peer.close();
    onclose();
  };
  const timer = setTimeout(finish, OPEN_TIMEOUT_MS);
  const opened = () => {
    if (finished || control.readyState !== "open" || touch.readyState !== "open") return;
    clearTimeout(timer);
    onopen();
  };

  control.onopen = opened;
  touch.onopen = opened;
  control.onmessage = (event) => onmessage(event.data);
  control.onclose = finish;
  touch.onclose = finish;
  peer.onconnectionstatechange = () => {
    if (["failed", "closed"].includes(peer.connectionState)) finish();
  };

  (async () => {
    const offer = await peer.createOffer();
    await peer.setLocalDescription(offer);
    const mid = /^a=mid:(.+)$/m.exec(offer.sdp)?.[1].trim() ?? "0";
    await peer.setRemoteDescription({ type: "answer", sdp: await laptopDescription(pairing, mid) });
  })().catch((error) => {
    console.error("Could not start the direct connection:", error);
    finish();
  });

  const sendFrame = (frame) => {
    if (touch.readyState === "open") touch.send(frame);
  };
  return {
    send: (text) => control.readyState === "open" && control.send(text),
    sendTouch(frame, important) {
      sendFrame(frame);
      if (important) for (const delay of REPEAT_AFTER_MS) setTimeout(sendFrame, delay, frame);
    },
    backlog: () => touch.bufferedAmount,
    close: finish,
  };
}

// What the laptop would have answered, written on its behalf.
async function laptopDescription({ key, fingerprint, addresses, port, name }, mid) {
  const hosts = [...addresses];
  // The laptop's own name still works after its address changes.
  if (isHostname(name)) hosts.push(`${name}.local`);
  return [
    "v=0",
    "o=- 1 1 IN IP4 127.0.0.1",
    "s=-",
    "t=0 0",
    "a=ice-lite",
    `a=group:BUNDLE ${mid}`,
    "m=application 9 UDP/DTLS/SCTP webrtc-datachannel",
    "c=IN IP4 0.0.0.0",
    `a=mid:${mid}`,
    "a=ice-ufrag:palmpad",
    `a=ice-pwd:${await icePassword(key)}`,
    `a=fingerprint:sha-256 ${colonHex(fingerprint)}`,
    "a=setup:passive",
    "a=sctp-port:5000",
    "a=max-message-size:65536",
    ...hosts.map((host, i) => `a=candidate:${i + 1} 1 udp ${2130706431 - i} ${host} ${port} typ host`),
    "a=end-of-candidates",
    "",
  ].join("\r\n");
}

// Must match ice_password() in direct.py.
async function icePassword(key) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`palmpad-ice:${key}`));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function colonHex(base64url) {
  const binary = atob(base64url.replace(/-/g, "+").replace(/_/g, "/"));
  return Array.from(binary, (c) => c.charCodeAt(0).toString(16).padStart(2, "0").toUpperCase()).join(":");
}
