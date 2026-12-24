// The touch surface with a pretend page around it.
import assert from "node:assert/strict";
import test from "node:test";
import { Sticky } from "../../palmpad/web/sticky.js";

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
const { createPad } = await import("../../palmpad/web/pad.js");

function setup(settings = {}) {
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
  const log = [];
  const three = new Sticky((on) => log.push(on ? "on" : "off"));
  const pad = createPad(stage, dots, {
    link: () => ({ backlog: () => 0, sendTouch: (frame) => frames.push(new Uint8Array(frame)[1]) }),
    settings: { speed: 1, ...settings },
    palm: () => 0.3,
    three,
    middle: () => 450,
    onTap: () => {},
    onTaken: (fingers) => log.push(`taken ${fingers}`),
    vibrate: () => {},
  });
  const touch = (type, pointerId, y = 300, size = 40) =>
    listeners[type]({ pointerId, clientX: 60 * pointerId, clientY: y, width: size, height: size, timeStamp: 0 });
  return { pad, three, touch, frames, log };
}

test("tapping the button makes the next finger count as three, once", () => {
  const { three, touch, frames, log } = setup();
  three.down(99), three.up(99);
  touch("pointerdown", 1), touch("pointerup", 1);
  touch("pointerdown", 1), touch("pointerup", 1);
  assert.deepEqual(frames, [3, 0, 1, 0]);
  assert.deepEqual(log, ["on", "off"]);
});

test("holding the button works for several swipes", () => {
  const { three, touch, frames, log } = setup();
  three.down(99);
  for (let i = 0; i < 2; i += 1) touch("pointerdown", 1), touch("pointerup", 1);
  three.up(99);
  touch("pointerdown", 1), touch("pointerup", 1);
  assert.deepEqual(frames, [3, 0, 3, 0, 1, 0]);
  assert.deepEqual(log, ["on", "off"]);
});

test("a resting palm neither counts as three nor uses the button up", () => {
  const { three, touch, frames } = setup();
  three.down(99), three.up(99);
  touch("pointerdown", 1, 800, 160);
  assert.ok(three.on);
  touch("pointerdown", 2);
  assert.deepEqual(frames, [3]);
});

test("closing the screen turns the button off", () => {
  const { pad, three } = setup();
  three.down(99);
  pad.letGo();
  assert.equal(three.on, false);
});

test("the hint appears once when the phone takes several fingers away", () => {
  const { touch, log } = setup();
  for (const id of [1, 2, 3]) touch("pointerdown", id);
  for (const id of [1, 2, 3]) touch("pointercancel", id);
  assert.deepEqual(log, ["taken 3"]);
});

test("no hint if the phone only takes away a palm, or a single finger", () => {
  const { touch, log } = setup();
  touch("pointerdown", 3, 800, 160);
  touch("pointerdown", 1), touch("pointerdown", 2);
  touch("pointercancel", 3);
  touch("pointerup", 1), touch("pointerup", 2);
  touch("pointerdown", 1), touch("pointercancel", 1);
  assert.deepEqual(log, []);
});

test("a swipe with four fingers reaches the laptop as three, down to the last lift", () => {
  const { touch, frames } = setup({ fourAsThree: true });
  for (const id of [1, 2, 3, 4]) touch("pointerdown", id);
  for (const id of [1, 2, 3, 4]) touch("pointerup", id);
  assert.deepEqual(frames, [1, 2, 3, 3, 2, 1, 0, 0]);
});
