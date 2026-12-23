import assert from "node:assert/strict";
import test from "node:test";
import { Contacts, MM_PER_PX } from "../../palmpad/web/contacts.js";

const REST = 600; // palm rest starts here, in px
const px = (mm) => mm / MM_PER_PX;
const at = (pointerId, x, y, sizeMm = 8, time = 0) => ({ pointerId, x, y, size: px(sizeMm), time });

function decode(buffer) {
  const view = new DataView(buffer);
  return Array.from({ length: view.getUint8(1) }, (_, i) => ({
    id: view.getUint8(9 + i * 6),
    cancelled: view.getUint8(10 + i * 6) === 1,
    x: view.getUint16(11 + i * 6, true),
    y: view.getUint16(13 + i * 6, true),
  }));
}

test("a palm on the rest is ignored, even if it slides up", () => {
  const c = new Contacts();
  assert.equal(c.down(at(1, 100, 700, 25), REST), false);
  assert.equal(c.move(at(1, 100, 300, 25), REST), false);
  assert.equal(c.up(at(1, 100, 300)), null);
  assert.equal(decode(c.encode(0, 0)).length, 0);
});

test("three fingers work while the palm is resting", () => {
  const c = new Contacts();
  c.down(at(1, 80, 720, 25), REST);
  c.down(at(2, 250, 760, 22), REST);
  for (const id of [3, 4, 5]) assert.equal(c.down(at(id, id * 60, 300), REST), true);
  assert.equal(decode(c.encode(0, 0)).length, 3);
});

test("a finger may slide down into the rest", () => {
  const c = new Contacts();
  c.down(at(1, 100, 500), REST);
  assert.equal(c.move(at(1, 100, 700), REST), true);
  assert.equal(decode(c.encode(0, 0)).length, 1);
});

test("a large contact above the rest is a palm", () => {
  const c = new Contacts();
  assert.equal(c.down(at(1, 100, 300, 20), REST), false);
  assert.equal(c.down(at(2, 100, REST - 20, 13), REST), false, "stricter near the rest");
  assert.equal(c.down(at(3, 100, 300, 13), REST), true);
});

test("a contact that spreads into a palm is cancelled once", () => {
  const c = new Contacts();
  c.down(at(1, 100, 560, 9), REST);
  c.move(at(1, 101, 561, 24), REST);
  assert.deepEqual(decode(c.encode(0, 0)).map((f) => f.cancelled), [true]);
  assert.equal(decode(c.encode(0, 0)).length, 0);
  assert.equal(c.up(at(1, 101, 561)), null);
});

test("a finger that already moved is never reclassified", () => {
  const c = new Contacts();
  c.down(at(1, 100, 300), REST);
  c.move(at(1, 200, 300), REST);
  c.move(at(1, 210, 300, 30), REST);
  assert.deepEqual(decode(c.encode(0, 0)).map((f) => f.cancelled), [false]);
});

test("screens that do not report contact size still work", () => {
  const c = new Contacts();
  assert.equal(c.down({ pointerId: 1, x: 10, y: 10, size: 0, time: 0 }, REST), true);
});

test("ids are reused only after the finger is gone", () => {
  const c = new Contacts();
  c.down(at(11, 10, 10), REST);
  c.down(at(12, 20, 20), REST);
  c.up(at(11, 10, 10));
  c.down(at(13, 30, 30), REST);
  assert.deepEqual(decode(c.encode(0, 0)).map((f) => f.id).sort(), [0, 1]);
});

test("positions are sent in real millimetres", () => {
  const c = new Contacts();
  c.down(at(1, 160, 320), REST); // 160 px = 1 inch = 25.4 mm
  assert.deepEqual(decode(c.encode(0, 0)).map(({ x, y }) => [x, y]), [[1016, 2032]]);
});
