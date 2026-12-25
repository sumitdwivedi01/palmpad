// The touch surface: reads the screen, sends frames, draws the finger rings.

import { Contacts, TAP_MOVE_MM, TAP_MS } from "./contacts.js";

const HOLD_MS = 400;
const HOLD_MOVE_MM = 1;
const CARRY_ON_MS = 8;
const BUTTON_LEFT = 1;
// Skip position-only frames when this much is still waiting to be sent. Every
// frame carries the full state, so skipping loses nothing but staleness.
const BACKLOG_BYTES = 1024;

// `link()` returns the current connection or null, `palm()` the share of the
// surface that is palm rest, `origin()` the place of its corner on the virtual touchpad in
// millimetres. `onTap()` runs when the laptop gets a click.
export function createPad(stage, dots, { link, settings, palm, origin, onTap, vibrate }) {
  const contacts = new Contacts();
  let held = false;
  let holdTimer = 0;
  let mostFingers = 0; // on the phone since the first one landed
  let carryTimer = 0;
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

  const restTop = () => stage.clientHeight * (1 - palm());

  function send(time, important) {
    const current = link();
    if (!current) return;
    if (!important && current.backlog() > BACKLOG_BYTES) return;
    const frame = contacts.encode(time, held ? BUTTON_LEFT : 0, settings.speed, origin());
    current.sendTouch(frame, important);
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
    if (contacts.resumeSwipe()) carryTimer = setInterval(carryOn, CARRY_ON_MS);
    send(pendingTime, contacts.cancelled.length > 0);
    draw();
  }

  // Nobody touches the screen any more, but the phone took the fingers in mid-swipe.
  function carryOn() {
    const now = performance.now();
    const swiping = contacts.carryOn(now, settings.speed);
    if (!swiping) stopCarrying();
    send(now, !swiping);
    draw();
  }

  function stopCarrying() {
    clearInterval(carryTimer);
    carryTimer = 0;
  }

  function onDown(event) {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    flushMoves();
    const touch = toTouch(event);
    if (carryTimer && touch.y < restTop()) letGo(); // a new gesture begins
    if (contacts.makeWay(touch, restTop())) {
      if (contacts.fingers.size === 0) allLifted();
      send(touch.time, true);
    }
    if (!contacts.down(touch, restTop())) return;
    mostFingers = Math.max(mostFingers, contacts.fingers.size);
    armHold();
    send(touch.time, true);
    draw();
  }

  function onMove(event) {
    if (event.buttons === 0) return; // a mouse passing over
    const touch = toTouch(event);
    if (!contacts.move(touch, restTop(), settings.speed)) return;
    mostFingers = Math.max(mostFingers, contacts.fingers.size);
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
      if (quick && !held && !finger.late) {
        vibrate(8);
        onTap();
      }
      allLifted();
    }
    send(touch.time, true);
    draw();
  }

  // The phone keeps a touch for itself. It reports several one after the other, and only
  // when the batch is over is it clear whether a finger is left.
  function onCancel(event) {
    if (!contacts.cancel(event.pointerId)) return;
    clearHold();
    if (contacts.fingers.size === 0) allLifted();
    queueMove(event.timeStamp);
  }

  function allLifted() {
    setHeld(false);
    mostFingers = 0;
  }

  function letGo() {
    flushQueued = false;
    stopCarrying();
    clearHold();
    allLifted();
    if (contacts.fingers.size) {
      contacts.cancelAll();
      send(performance.now(), true);
    }
    contacts.cancelled = [];
    draw();
  }

  function armHold() {
    clearHold();
    if (!settings.holdDrag || mostFingers !== 1) return;
    holdTimer = setTimeout(() => {
      holdTimer = 0;
      setHeld(true);
      vibrate(18);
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

  const rings = Array.from({ length: 5 }, () => dots.appendChild(document.createElement("i")));
  let drawQueued = false;

  function draw() {
    if (drawQueued) return;
    drawQueued = true;
    requestAnimationFrame(() => {
      drawQueued = false;
      const fingers = [...contacts.fingers.values()];
      rings.forEach((ring, index) => {
        const finger = fingers[index];
        ring.classList.toggle("on", Boolean(finger));
        if (finger) ring.style.transform = `translate(${finger.x}px, ${finger.y}px)`;
      });
    });
  }

  // "pointerrawupdate" reports movement as soon as the screen senses it instead
  // of once per drawn frame. Chrome has it on https pages; Safari does not.
  const moveEvent = "onpointerrawupdate" in window ? "pointerrawupdate" : "pointermove";
  stage.addEventListener("pointerdown", onDown);
  stage.addEventListener(moveEvent, onMove);
  stage.addEventListener("pointerup", onUp);
  stage.addEventListener("pointercancel", onCancel);
  // Stop the browser's own zoom, text selection and long-press menu, and keep
  // the phone's keyboard open while the pad is used next to it.
  for (const type of ["touchstart", "touchmove", "touchend"]) {
    stage.addEventListener(type, (event) => event.preventDefault(), { passive: false });
  }
  stage.addEventListener("mousedown", (event) => event.preventDefault());
  new ResizeObserver(letGo).observe(stage);

  return { letGo };
}
