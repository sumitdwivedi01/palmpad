// Screens, settings and the connection. The touch surface is in pad.js, the
// on-screen keyboard in keys.js, phone typing in typing.js.

import { MM_PER_PX, SWIPE_GAIN } from "./contacts.js";
import { TYPING_KEYS, buildKeys } from "./keys.js";
import { openLink, parsePairing } from "./link.js";
import { createPad } from "./pad.js";
import { createScanner } from "./scan.js";
import { system } from "./systems.js";
import { mirrorTyping } from "./typing.js";

const VERSION = 2; // also in protocol.py
const PING_MS = 1000;
const LOST_AFTER_MS = 4000;
const HELP_AFTER_MS = 5000; // most gaps are over by then, and need no advice
const BACK_TWICE_MS = 2000;
const LARGEST_MM = 700; // that the laptop accepts, see SIZE_LIMITS_MM in laptop.py

const $ = (id) => document.getElementById(id);
const store = {
  get(name) {
    try {
      return JSON.parse(localStorage.getItem(name));
    } catch {
      return null;
    }
  },
  set(name, value) {
    try {
      localStorage.setItem(name, JSON.stringify(value));
    } catch {
      // Private browsing: it simply lasts for this visit.
    }
  },
};

// ---------------------------------------------------------------- settings

const settings = {
  palm: 30,
  speed: 1,
  haptics: true,
  holdDrag: false,
  ...store.get("palmpad-settings"),
};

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
  store.set("palmpad-settings", settings);
  applySettings();
}

$("palm-size").addEventListener("input", (e) => changeSetting("palm", Number(e.target.value)));
$("speed").addEventListener("input", (e) => changeSetting("speed", Number(e.target.value)));
$("speed").addEventListener("change", () => ready && link.send(JSON.stringify({ t: "size", ...size() })));
$("haptics").addEventListener("change", (e) => changeSetting("haptics", e.target.checked));
$("hold-drag").addEventListener("change", (e) => changeSetting("holdDrag", e.target.checked));
$("open-settings").addEventListener("click", () => $("settings").showModal());

const vibrate = (ms) => settings.haptics && navigator.vibrate?.(ms);

// ----------------------------------------------------------------- pairing

function loadPairing() {
  const scanned = parsePairing(location.hash);
  return scanned ? remember(scanned) : store.get("palmpad-laptop");
}

function remember(scanned) {
  const saved = store.get("palmpad-laptop");
  // The laptop's address differs per network, so remember the recent ones.
  if (scanned.addresses && saved?.fingerprint === scanned.fingerprint) {
    scanned.addresses = [...new Set([...scanned.addresses, ...saved.addresses])].slice(0, 6);
  }
  store.set("palmpad-laptop", scanned);
  return scanned;
}

let pairing = loadPairing();
const laptopName = () => pairing?.name || store.get("palmpad-name") || "your laptop";

// Without reloading the page, which would leave full screen.
function pairWith({ pairing: scanned, hash }) {
  vibrate(18);
  pairing = remember(scanned);
  // After a reload the code in the page's address would win over the remembered one.
  if (location.hash) history.replaceState(history.state, "", hash);
  hangUp();
  connectNow();
}

// -------------------------------------------------------------- connection

let link = null;
let ready = false;
let retryDelay = 300;
let retryTimer = 0; // running only between two attempts
let helpTimer = 0;
let lastHeard = 0;

// The virtual touchpad only has to be large enough for every screen layout.
// One size for all of them means it never has to be replaced while in use.
const longestSide = () => Math.max(screen.width, screen.height, innerWidth, innerHeight);

// The screen lies in the middle of it. Swipes go further than the fingers, so they need
// room around it.
const screenMm = () => longestSide() * MM_PER_PX * settings.speed;
const marginMm = () => Math.min(screenMm() * (SWIPE_GAIN - 1), (LARGEST_MM - screenMm()) / 2);

function size() {
  const mm = screenMm() + 2 * marginMm();
  return { w: mm, h: mm };
}

function connect() {
  stopRetrying();
  if (!pairing) {
    clearTimeout(helpTimer);
    setStatus("offline", "Not paired");
    showCover({
      title: "Scan the code on your laptop",
      text: "Start PalmPad on the laptop. It shows a QR code for your phone or tablet to scan.",
      action: ["What is PalmPad?", () => (location.href = "https://palmpad.vercel.app/")],
      scan: "main",
    });
    return;
  }
  let farewell = null;
  // Each of these may still come from a link that has been given up.
  const current = openLink(pairing, {
    onopen() {
      if (link !== current) return;
      lastHeard = performance.now();
      current.send(JSON.stringify({ t: "hello", v: VERSION, key: pairing.key, ...size() }));
    },
    onmessage(text) {
      if (link !== current) return;
      lastHeard = performance.now();
      const message = JSON.parse(text);
      if (message.t === "ready") onReady(message);
      else if (message.t === "pong") setStatus("ready", `Connected · ${Math.round(lastHeard - message.c)} ms`);
      else if (message.t === "bye") farewell = message.why;
    },
    onclose() {
      if (link === current) onLost(farewell);
    },
  });
  link = current;
}

function onReady({ os, name }) {
  ready = true;
  clearTimeout(helpTimer);
  if (name) store.set("palmpad-name", name);
  retryDelay = 300;
  store.set("palmpad-system", os);
  showSystem(os);
  setStatus("ready", "Connected");
  $("cover").hidden = true;
  // An installed app is already full screen, so it can go straight back to work.
  if (firstConnection && isInstalled()) show(store.get("palmpad-screen") ?? "menu");
  firstConnection = false;
  if (screenName !== "menu") keepAwake();
}
let firstConnection = true;

function showSystem(name) {
  const { keys: names, manyFingers } = system(name);
  keys.rename(names);
  $("many-fingers").textContent = manyFingers;
}

function connectNow() {
  showCover({ title: `Connecting to ${laptopName()}`, text: "This only takes a moment." });
  startLooking("Connecting");
  connect();
}

function startLooking(status) {
  store.set("palmpad-paused", false);
  retryDelay = 300;
  setStatus("connecting", status);
  clearTimeout(helpTimer);
  helpTimer = setTimeout(showHelp, HELP_AFTER_MS);
}

function stopRetrying() {
  clearTimeout(retryTimer);
  retryTimer = 0;
}

// When there is reason to hope: the phone wakes up, or is back on a network.
function lookNow() {
  if (ready && performance.now() - lastHeard > LOST_AFTER_MS) link.close();
  else if (retryTimer) connect();
}

// The laptop isn't coming back by itself. It is still tried, but the screen may go dark.
function showHelp() {
  letScreenSleep();
  setStatus("offline", "Not connected");
  showCover({
    title: `Can't find ${laptopName()}`,
    help: true,
    action: ["Stop looking", () => pause("Not connected", `PalmPad stopped looking for ${laptopName()}.`)],
    scan: "other",
  });
}

function hangUp() {
  pad.letGo();
  keys.releaseAll();
  stopRetrying();
  clearTimeout(helpTimer);
  const old = link;
  link = null;
  ready = false;
  old?.close();
}

// Lasts until somebody wants to connect again. The phone may reload the page at any time,
// and must not take over the laptop on its own then.
function pause(title, text) {
  vibrate(8);
  store.set("palmpad-paused", true);
  hangUp();
  letScreenSleep();
  showPaused(title, text);
}

function showPaused(title = "Disconnected", text = `You no longer control ${laptopName()} from here.`) {
  setStatus("offline", title);
  showCover({ title, text, action: ["Connect again", connectNow], scan: "other" });
}

const FAREWELLS = {
  key: {
    title: "This phone isn't paired",
    text: "Scan the QR code shown on your laptop to pair it.",
    scan: "main",
  },
  version: {
    title: "PalmPad needs an update",
    text: "Update PalmPad on your laptop, then reload this page.",
    action: ["Reload", () => location.reload()],
  },
  replaced: {
    title: "Another phone took over",
    text: "Only one phone can control the laptop at a time.",
    action: ["Use this phone", connectNow],
  },
  touchpad: {
    title: "The laptop refused",
    text: "PalmPad couldn't create its touchpad. The laptop's terminal says why.",
    action: ["Try again", connectNow],
  },
};

function onLost(why) {
  const wasReady = ready;
  ready = false;
  link = null;
  pad.letGo();
  keys.releaseAll();
  if (FAREWELLS[why]) {
    clearTimeout(helpTimer);
    letScreenSleep();
    setStatus("offline", "Not connected");
    showCover(FAREWELLS[why]);
    return;
  }
  if (wasReady) {
    startLooking("Reconnecting");
    showCover({ title: `Reconnecting to ${laptopName()}`, calm: true });
  }
  retryTimer = setTimeout(connect, retryDelay);
  retryDelay = Math.min(retryDelay * 1.6, 3000);
}

setInterval(() => {
  if (!ready) return;
  if (performance.now() - lastHeard > LOST_AFTER_MS) link.close();
  else link.send(JSON.stringify({ t: "ping", c: performance.now() }));
}, PING_MS);

const STATES = { ready: "Connected to", connecting: "Connecting to", offline: "Not connected to" };

function setStatus(state, text) {
  $("status").dataset.state = state;
  $("status").textContent = text;
  if ($("laptop").dataset.state === state) return;
  $("laptop").dataset.state = state;
  $("laptop-state").textContent = STATES[state];
  $("laptop-name").textContent = laptopName();
  $("disconnect").hidden = state !== "ready";
}

// `scan` shows the button for scanning, as the "main" one or the "other". With `help` the
// cover says what to do on the laptop. A `calm` one lets the screen below shine through.
function showCover({ title, text = "", action, scan, help = false, calm = false }) {
  $("cover").classList.toggle("calm", calm);
  $("cover-title").textContent = title;
  $("cover-text").textContent = text;
  $("cover-text").hidden = !text;
  $("cover-help").hidden = !help;
  $("cover-scan").hidden = !scan;
  $("cover-scan").classList.toggle("other", scan === "other");
  $("cover-action").hidden = !action;
  $("cover-action").classList.toggle("other", scan === "main" || help);
  if (action) [$("cover-action").textContent, $("cover-action").onclick] = action;
  $("cover").hidden = false;
}

// ----------------------------------------------------------------- screens

let screenName = "menu";
let lastBack = -Infinity;
const isInstalled = () => matchMedia("(display-mode: standalone), (display-mode: fullscreen)").matches || navigator.standalone;

function show(name) {
  pad.letGo();
  keys.releaseAll();
  screenName = name;
  document.body.dataset.screen = name;
  $("hint").hidden = true;
  store.set("palmpad-screen", name);
  if (name === "typing") $("typed").focus();
  else $("typed").blur();
  if (name !== "menu") {
    // Going back should lead to the menu, not out of the page.
    if (history.state?.screen !== "open") history.pushState({ screen: "open" }, "");
    keepAwake();
  }
}

for (const button of document.querySelectorAll("[data-open]")) {
  button.addEventListener("click", () => {
    vibrate(8);
    show(button.dataset.open);
    // The phone's keyboard can cover a full-screen page without telling it.
    setFullScreen(button.dataset.open !== "typing");
  });
}

$("back").addEventListener("click", () => {
  vibrate(8);
  show("menu");
});

// Android's back swipe starts at the screen edge, where a finger on the touchpad
// often is. Asking twice keeps it from closing the touchpad by accident.
window.addEventListener("popstate", () => {
  if (screenName === "menu") return;
  if (performance.now() - lastBack < BACK_TWICE_MS) {
    show("menu");
    return;
  }
  lastBack = performance.now();
  history.pushState({ screen: "open" }, "");
  showHint("Go back again for the menu", BACK_TWICE_MS);
});

let hintTimer = 0;

function showHint(text, ms) {
  $("hint").textContent = text;
  $("hint").hidden = false;
  clearTimeout(hintTimer);
  hintTimer = setTimeout(() => ($("hint").hidden = true), ms);
}

async function setFullScreen(on) {
  try {
    if (on && !document.fullscreenElement) {
      await document.documentElement.requestFullscreen?.({ navigationUI: "hide" });
    } else if (!on && document.fullscreenElement) {
      await document.exitFullscreen();
    }
  } catch {
    // Not available on iPhone; Add to Home Screen gives the same result there.
  }
}

let awake = null; // lets the screen go dark again when released

function letScreenSleep() {
  awake?.release();
}

async function keepAwake() {
  if (awake && !awake.released) return;
  try {
    awake = await navigator.wakeLock?.request("screen");
  } catch {
    // Low battery mode can refuse this. Touching the screen keeps it on anyway.
  }
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    pad.letGo();
    keys.releaseAll();
  } else {
    lookNow();
    if (ready && screenName !== "menu") keepAwake();
  }
});
window.addEventListener("online", lookNow);

// iPhones lay the keyboard over the page instead of making room for it.
visualViewport?.addEventListener("resize", () => {
  document.body.style.height = `${visualViewport.height}px`;
  scrollTo(0, 0);
});

for (const type of ["contextmenu", "gesturestart"]) {
  document.addEventListener(type, (event) => event.preventDefault());
}

// ------------------------------------------------------------------- input

const liveLink = () => (ready ? link : null);
const sendKey = (code, down) => liveLink()?.send(JSON.stringify({ t: "key", k: code, d: down }));
const sendText = (text, backspaces) =>
  liveLink()?.send(JSON.stringify({ t: "text", s: text, b: backspaces }));

const typing = mirrorTyping($("typed"), sendText);
const pad = createPad($("stage"), $("dots"), {
  link: liveLink,
  settings,
  palm: () => (screenName === "touchpad" ? settings.palm / 100 : 0),
  origin: marginMm,
  // A click can move the laptop's cursor, so older text can't be corrected now.
  onTap: typing.reset,
  vibrate,
});
const keys = buildKeys(
  [
    [$("keys"), null],
    [$("typing-keys"), TYPING_KEYS],
  ],
  { send: sendKey, onPress: () => vibrate(6) },
);
showSystem(store.get("palmpad-system")); // most phones only ever meet one laptop

const scanner = createScanner(
  {
    dialog: $("scanner"),
    title: $("scanner-title"),
    view: $("scanner-view"),
    video: $("scanner-video"),
    text: $("scanner-text"),
    again: $("scanner-again"),
  },
  pairWith,
);
$("disconnect").addEventListener("click", () => pause());
for (const button of document.querySelectorAll(".scan")) {
  button.addEventListener("click", scanner.open);
}

// ----------------------------------------------------------- installed app

const onWebsite = location.protocol === "https:" && !/^[\d.]+$/.test(location.hostname);
if (onWebsite) navigator.serviceWorker?.register("sw.js").catch(console.warn);

// iPhones give the installed app a separate memory. Without a manifest they save
// the full link instead, which includes the pairing.
if (navigator.standalone === false) document.querySelector("link[rel=manifest]").remove();

let installPrompt = null;
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  $("install").hidden = false;
});
$("install").addEventListener("click", async () => {
  await installPrompt.prompt();
  installPrompt = null;
  $("install").hidden = true;
});

// Scanning a new code while the page is open only changes the part after "#".
window.addEventListener("hashchange", () => {
  store.set("palmpad-paused", false);
  location.reload();
});

applySettings();
// Opening the link from a code is a wish to connect. Coming back to a page that still has it
// in its address is not.
const [{ type: arrival } = {}] = performance.getEntriesByType("navigation");
const scannedNow = parsePairing(location.hash) && arrival === "navigate" && !document.wasDiscarded;
if (pairing && store.get("palmpad-paused") && !scannedNow) showPaused();
else {
  startLooking("Connecting");
  connect();
}
