// The touch surface with a pretend page around it.
import assert from "node:assert/strict";
import test from "node:test";

globalThis.requestAnimationFrame = () => {};
globalThis.ResizeObserver = class {
  observe() {}
};
globalThis.window = {};
// Node's own would keep the test running forever.
globalThis.MessageChannel = class {
  port1 = {};
  port2 = { postMessage: () => queueMicrotask(() => this.port1.onmessage()) };
};
// Time only passes when a test says so.
let now = 0;
let ticking = null;
globalThis.performance = { now: () => now };
globalThis.setInterval = (run, ms) => ((ticking = { run, ms }), 1);
globalThis.clearInterval = () => (ticking = null);
const { createPad } = await import("../../palmpad/web/pad.js");

const batchOver = () => new Promise((resolve) => queueMicrotask(() => queueMicrotask(resolve)));
const mm = 160 / 25.4;

function pass(ms) {
  const end = now + ms;
  while (ticking && now + ticking.ms <= end) {
    now += ticking.ms;
    ticking.run();
  }
  now = end;
}

// What the laptop was told: how many fingers are down, and how many were cancelled.
function read(frame) {
  const bytes = new Uint8Array(frame);
  const cancelled = Array.from({ length: bytes[1] }, (_, i) => bytes[10 + i * 6]);
  const taken = cancelled.filter(Boolean).length;
  return { down: bytes[1] - taken, cancelled: taken };
}

function setup() {
  now = 0;
  const listeners = {};
  const stage = {
    clientHeight: 900,
    getBoundingClientRect: () => ({ left: 0, top: 0 }),
    addEventListener: (type, listener) => (listeners[type] = listener),
  };
  const ring = () => ({ classList: { toggle() {} }, style: {} });
  const dots = { appendChild: ring, classList: { toggle() {} } };
  globalThis.document = { createElement: () => ({}) };
  const frames = [];
  let taps = 0;
  const pad = createPad(stage, dots, {
    link: () => ({ backlog: () => 0, sendTouch: (frame) => frames.push(read(frame)) }),
    settings: { speed: 1 },
    palm: () => 0.3,
    origin: () => 0,
    onTap: () => (taps += 1),
    vibrate: () => {},
  });
  const touch = (type, pointerId, { x = 60 * pointerId, y = 300, size = 40 } = {}) =>
    listeners[`pointer${type}`]({ pointerId, clientX: x, clientY: y, width: size, height: size, timeStamp: now });
  return { pad, touch, frames, taps: () => taps };
}

const PALM = { x: 100, y: 800, size: 160 };
const FINGERS = [1, 2, 3];

function swipe(touch, howFar) {
  touch("down", 9, PALM);
  pass(700);
  for (const id of FINGERS) touch("down", id);
  pass(40);
  for (const id of FINGERS) touch("move", id, { y: 300 - howFar * mm });
}

test("three fingers count as three while the palm rests", async () => {
  const { touch, frames } = setup();
  swipe(touch, 10);
  await batchOver();
  assert.deepEqual(frames.at(-1), { down: 3, cancelled: 0 });
});

test("a swipe goes on when the phone takes every touch away", async () => {
  const { touch, frames } = setup();
  swipe(touch, 5);
  for (const id of [9, ...FINGERS]) touch("cancel", id);
  await batchOver();
  assert.deepEqual(frames.at(-1), { down: 3, cancelled: 0 }, "still swiping");
  pass(300);
  assert.deepEqual(frames.at(-1), { down: 0, cancelled: 0 });
  assert.equal(ticking, null);
  assert.ok(frames.every((frame) => frame.cancelled === 0));
});

test("a tap counts although the palm reaches over the rest", async () => {
  const { touch, frames, taps } = setup();
  touch("down", 7, { x: 300, y: 600, size: 50 });
  pass(500);
  touch("down", 1);
  pass(50);
  touch("up", 1);
  assert.deepEqual(frames, [
    { down: 1, cancelled: 0 },
    { down: 0, cancelled: 1 },
    { down: 1, cancelled: 0 },
    { down: 0, cancelled: 0 },
  ]);
  assert.equal(taps(), 1);
});

test("fingers taken away before they moved don't click", async () => {
  const { touch, frames, taps } = setup();
  swipe(touch, 0);
  for (const id of FINGERS) touch("cancel", id);
  await batchOver();
  assert.deepEqual(frames.at(-1), { down: 0, cancelled: 3 });
  assert.equal(ticking, null);
  assert.equal(taps(), 0);
});

test("a new finger ends the swipe that was going on by itself, a palm doesn't", async () => {
  const { touch, frames } = setup();
  swipe(touch, 5);
  for (const id of FINGERS) touch("cancel", id);
  await batchOver();
  touch("down", 10, PALM);
  assert.ok(ticking);
  touch("down", 4);
  assert.equal(ticking, null);
  assert.deepEqual(frames.slice(-2), [{ down: 0, cancelled: 3 }, { down: 1, cancelled: 0 }]);
});

test("closing the screen in the middle of it lets go at once", async () => {
  const { pad, touch, frames } = setup();
  swipe(touch, 5);
  for (const id of FINGERS) touch("cancel", id);
  await batchOver();
  pad.letGo();
  assert.equal(ticking, null);
  assert.deepEqual(frames.at(-1), { down: 0, cancelled: 3 });
});

test("whatever hands and phones do, nothing stays down", async () => {
  let seed = 7;
  const random = (n) => (seed = (seed * 48271) % 2147483647) % n;
  for (let round = 0; round < 300; round += 1) {
    const { pad, touch, frames } = setup();
    const down = new Map();
    for (let step = 0; step < 40; step += 1) {
      const id = 1 + random(7);
      const place = { x: random(430), y: random(900), size: 20 + random(140) };
      if (!down.has(id)) touch("down", id, place), down.set(id, place);
      else if (random(4)) touch("move", id, place);
      else if (random(3)) touch("up", id, place), down.delete(id);
      else if (random(3) === 0) pad.letGo();
      else for (const each of [...down.keys()]) touch("cancel", each), down.delete(each);
      if (random(2)) await batchOver();
      pass(random(60));
    }
    for (const id of down.keys()) touch(random(2) ? "up" : "cancel", id);
    await batchOver();
    pass(1000);
    assert.equal(ticking, null);
    if (frames.length) assert.equal(frames.at(-1).down, 0, `round ${round}`);
  }
});
