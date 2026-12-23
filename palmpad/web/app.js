import { Contacts, MM_PER_PX, TAP_MOVE_MM, TAP_MS } from "/static/contacts.js";

const HOLD_MS = 400;
const HOLD_MOVE_MM = 1;
const PING_MS = 1000;
const BUTTON_LEFT = 1;
// Skip position-only frames when this much is still waiting to be sent. Every
// frame carries the full state, so skipping loses nothing but staleness.
const BACKLOG_BYTES = 1024;

const CLOSE_BAD_KEY = 4001;
const CLOSE_REPLACED = 4002;

const $ = (id) => document.getElementById(id);
const stage = $("stage");
const cover = $("cover");
const dots = $("dots");

// ---------------------------------------------------------------- settings

const settings = {
  palm: 30,
  speed: 1,
  haptics: true,
  holdDrag: false,
  ...readJson("palmpad-settings"),
};

function readJson(name) {
  try {
    return JSON.parse(localStorage.getItem(name)) ?? {};
  } catch {
    return {};
  }
}

function save(name, value) {
  try {
    localStorage.setItem(name, value);
  } catch {
    // Private browsing: settings simply last for this visit.
  }
}

function applySettings() {
  document.documentElement.style.setProperty("--palm", `${settings.palm}%`);
  $("palm").dataset.empty = String(settings.palm === 0);
  $("palm-size").value = settings.palm;
  $("palm-value").textContent = settings.palm ? `${settings.palm}%` : "Off";
  $("speed").value = settings.speed;
  $("speed-value").textContent = `${Number(settings.speed).toFixed(1)}×`;
  $("haptics").checked = settings.haptics;
  $("hold-drag").checked = settings.holdDrag;
}

function changeSetting(name, value) {
  settings[name] = value;
  save("palmpad-settings", JSON.stringify(settings));
  applySettings();
}

$("palm-size").addEventListener("input", (e) => changeSetting("palm", Number(e.target.value)));
$("speed").addEventListener("input", (e) => changeSetting("speed", Number(e.target.value)));
$("speed").addEventListener("change", () => sendSize("resize"));
$("haptics").addEventListener("change", (e) => changeSetting("haptics", e.target.checked));
$("hold-drag").addEventListener("change", (e) => changeSetting("holdDrag", e.target.checked));
$("open-settings").addEventListener("click", () => {
  letGo();
  $("settings").showModal();
});
applySettings();

// -------------------------------------------------------------- connection

const hashKey = location.hash.slice(1);
if (hashKey) save("palmpad-key", hashKey);
const key = hashKey || safeGet("palmpad-key");

let socket = null;
let ready = false;
let started = false;
let retryDelay = 300;
let retryTimer = 0;
let sentSize = "";

function safeGet(name) {
  try {
    return localStorage.getItem(name) ?? "";
  } catch {
    return "";
  }
}

function connect() {
  clearTimeout(retryTimer);
  if (!key) {
    setStatus("offline", "Not paired");
    showCover("Scan the code again", "Open PalmPad by scanning the QR code shown on your laptop.");
    return;
  }
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${scheme}://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  socket = ws;
  // On a dead network the browser can wait a minute before giving up.
  const giveUp = setTimeout(() => ws.close(), 4000);

  ws.onopen = () => sendSize("hello");
  ws.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.t === "ready") {
      clearTimeout(giveUp);
      ready = true;
      retryDelay = 300;
      setStatus("ready", "Connected");
      if (started) hideCover();
      else showStart();
    } else if (message.t === "pong") {
      setStatus("ready", `Connected, ${Math.round(performance.now() - message.c)} ms`);
    }
  };
  ws.onclose = (event) => {
    clearTimeout(giveUp);
    if (socket !== ws) return;
    ready = false;
    sentSize = "";
    contacts.cancelAll();
    contacts.cancelled = [];
    setHeld(false);
    drawDots();
    setStatus("offline", "Not connected");
    if (event.code === CLOSE_BAD_KEY) {
      showCover("This phone isn't paired", "Scan the QR code shown on your laptop to pair it.");
    } else if (event.code === CLOSE_REPLACED) {
      showCover("Another phone took over", "Only one phone can control the laptop at a time.", {
        label: "Use this phone",
        run: connect,
      });
    } else {
      showCover("Looking for your laptop", "Check that PalmPad is running and that both devices are on the same Wi-Fi or hotspot.");
      retryTimer = setTimeout(connect, retryDelay);
      retryDelay = Math.min(retryDelay * 1.6, 3000);
    }
  };
}

function sendSize(kind) {
  if (socket?.readyState !== WebSocket.OPEN) return;
  if (kind === "resize" && !ready) return;
  const w = stage.clientWidth * MM_PER_PX * settings.speed;
  const h = stage.clientHeight * MM_PER_PX * settings.speed;
  const size = `${w}x${h}`;
  if (kind === "resize" && size === sentSize) return;
  sentSize = size;
  const message = { t: kind, w, h };
  if (kind === "hello") message.key = key;
  socket.send(JSON.stringify(message));
}

setInterval(() => {
  if (ready) socket.send(JSON.stringify({ t: "ping", c: performance.now() }));
}, PING_MS);

function setStatus(state, text) {
  $("status").dataset.state = state;
  $("status").textContent = text;
}

function showCover(title, text, action) {
  $("cover-title").textContent = title;
  $("cover-text").textContent = text;
  $("cover-action").hidden = !action;
  if (action) {
    $("cover-action").textContent = action.label;
    $("cover-action").onclick = action.run;
  }
  cover.hidden = false;
}

function hideCover() {
  cover.hidden = true;
}

function showStart() {
  showCover("Connected", "Rest your palm on the lower part of the screen and use your fingers above it.", {
    label: "Start",
    run: start,
  });
}

// Full screen, keep-awake and vibration are only allowed after a tap.
async function start() {
  started = true;
  hideCover();
  keepAwake();
  try {
    await document.documentElement.requestFullscreen?.({ navigationUI: "hide" });
  } catch {
    // Not available on iPhone; Add to Home Screen gives the same result there.
  }
}

async function keepAwake() {
  try {
    await navigator.wakeLock?.request("screen");
  } catch {
    // Low battery mode can refuse this. Touching the screen keeps it on anyway.
  }
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    letGo();
  } else if (started) {
    keepAwake();
    if (!ready && socket?.readyState !== WebSocket.CONNECTING) connect();
  }
});

let resizeTimer = 0;
new ResizeObserver(() => {
  letGo();
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => sendSize("resize"), 200);
}).observe(stage);

// ------------------------------------------------------------------ touch

const contacts = new Contacts();
let held = false;
let holdTimer = 0;
let mostFingers = 0;
let pendingTime = 0;
let flushQueued = false;

function toTouch(event) {
  const box = stage.getBoundingClientRect();
  return {
    pointerId: event.pointerId,
    x: event.clientX - box.left,
    y: event.clientY - box.top,
    size: Math.max(event.width || 0, event.height || 0),
    time: event.timeStamp,
  };
}

const restTop = () => stage.clientHeight * (1 - settings.palm / 100);

function send(time, urgent) {
  if (!ready) return;
  if (!urgent && socket.bufferedAmount > BACKLOG_BYTES) return;
  socket.send(contacts.encode(time, held ? BUTTON_LEFT : 0, settings.speed));
}

// Each finger's movement arrives as its own event. Waiting for the current
// batch to finish puts fingers that moved together into the same frame.
const batchEnd = new MessageChannel();
batchEnd.port1.onmessage = () => flushMoves();

function queueMove(time) {
  pendingTime = Math.max(pendingTime, time);
  if (flushQueued) return;
  flushQueued = true;
  batchEnd.port2.postMessage(0);
}

function flushMoves() {
  if (!flushQueued) return;
  flushQueued = false;
  send(pendingTime, contacts.cancelled.length > 0);
  drawDots();
}

function onDown(event) {
  if (event.pointerType === "mouse" && event.button !== 0) return;
  flushMoves();
  const touch = toTouch(event);
  if (!contacts.down(touch, restTop())) return;
  mostFingers = Math.max(mostFingers, contacts.fingers.size);
  armHold();
  send(touch.time, true);
  drawDots();
}

function onMove(event) {
  const touch = toTouch(event);
  if (!contacts.move(touch, restTop())) return;
  if (holdTimer && [...contacts.fingers.values()].some((f) => f.travel > HOLD_MOVE_MM)) {
    clearHold();
  }
  queueMove(touch.time);
}

function onUp(event) {
  flushMoves();
  const touch = toTouch(event);
  const finger = contacts.up(touch);
  if (!finger) return;
  clearHold();
  if (contacts.fingers.size === 0) {
    const quick = touch.time - finger.startTime < TAP_MS && finger.travel < TAP_MOVE_MM;
    if (quick && !held && settings.haptics) navigator.vibrate?.(8);
    setHeld(false);
    mostFingers = 0;
  }
  send(touch.time, true);
  drawDots();
}

function onCancel(event) {
  flushMoves();
  if (!contacts.cancel(event.pointerId)) return;
  clearHold();
  if (contacts.fingers.size === 0) {
    setHeld(false);
    mostFingers = 0;
  }
  send(event.timeStamp, true);
  drawDots();
}

function letGo() {
  flushQueued = false;
  clearHold();
  setHeld(false);
  mostFingers = 0;
  if (contacts.fingers.size) {
    contacts.cancelAll();
    send(performance.now(), true);
  }
  drawDots();
}

function armHold() {
  clearHold();
  if (!settings.holdDrag || mostFingers !== 1) return;
  holdTimer = setTimeout(() => {
    holdTimer = 0;
    setHeld(true);
    if (settings.haptics) navigator.vibrate?.(18);
    send(performance.now(), true);
  }, HOLD_MS);
}

function clearHold() {
  clearTimeout(holdTimer);
  holdTimer = 0;
}

function setHeld(value) {
  held = value;
  dots.classList.toggle("held", value);
}

// "pointerrawupdate" reports movement as soon as the screen senses it instead
// of once per drawn frame. Chrome has it on https pages; Safari does not.
const moveEvent = "onpointerrawupdate" in window ? "pointerrawupdate" : "pointermove";
stage.addEventListener("pointerdown", onDown);
stage.addEventListener(moveEvent, onMove);
stage.addEventListener("pointerup", onUp);
stage.addEventListener("pointercancel", onCancel);

// Stop the browser's own zoom, text selection and long-press menu.
for (const type of ["touchstart", "touchmove", "touchend"]) {
  stage.addEventListener(type, (event) => event.preventDefault(), { passive: false });
}
for (const type of ["contextmenu", "gesturestart", "selectstart"]) {
  document.addEventListener(type, (event) => event.preventDefault());
}

// A sideways swipe from the edge means "back" on Android. Stay on this page.
history.pushState(null, "", location.href);
window.addEventListener("popstate", () => history.pushState(null, "", location.href));

// ------------------------------------------------------------------- dots

const dotPool = Array.from({ length: 5 }, () => dots.appendChild(document.createElement("i")));
let drawQueued = false;

function drawDots() {
  if (drawQueued) return;
  drawQueued = true;
  requestAnimationFrame(() => {
    drawQueued = false;
    const fingers = [...contacts.fingers.values()];
    dotPool.forEach((dot, index) => {
      const finger = fingers[index];
      dot.classList.toggle("on", Boolean(finger));
      if (finger) dot.style.transform = `translate(${finger.x}px, ${finger.y}px)`;
    });
  });
}

// Scanning a new code while the page is open only changes the part after "#".
window.addEventListener("hashchange", () => location.reload());

connect();
