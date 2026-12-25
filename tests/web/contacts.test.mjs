import assert from "node:assert/strict";
import test from "node:test";
import { Contacts, MM_PER_PX, SWIPE_GAIN } from "../../palmpad/web/contacts.js";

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

const land = (c, touch) => (c.makeWay(touch, REST), c.down(touch, REST));
const landing = (...touches) => {
  const c = new Contacts();
  for (const touch of touches) land(c, touch);
  return c;
};
const sent = (c) => decode(c.encode(0, 0)).filter((f) => !f.cancelled).length;

test("three flat fingers right above the rest are three fingers", () => {
  const flat = (id) => at(id, id * px(16), REST - px(6), 13);
  assert.equal(sent(landing(flat(1))), 0, "alone it could be the palm");
  assert.equal(sent(landing(flat(1), flat(2), flat(3))), 3);
});

test("one of three fingers may land just inside the rest, in any order", () => {
  const hand = [at(1, px(16), REST + px(4)), at(2, px(32), REST - px(6)), at(3, px(48), REST - px(3))];
  for (const order of [[0, 1, 2], [1, 0, 2], [1, 2, 0]]) {
    assert.equal(sent(landing(...order.map((i) => hand[i]))), 3, String(order));
  }
  assert.equal(sent(landing(hand[0], hand[1])), 1, "two are not enough to tell");
});

test("a palm that touches in several places doesn't become fingers", () => {
  const palm = (id, mm, size) => at(id, id * px(18), REST + px(mm), size);
  assert.equal(sent(landing(palm(1, 3, 10), palm(2, 5, 11), palm(3, 8, 9))), 0);
  assert.equal(sent(landing(palm(1, 20, 25), palm(2, 25, 22), at(3, 100, 300), at(4, 180, 290))), 2);
});

test("a finger that lands later beside two others is not taken out of the palm", () => {
  const late = at(1, px(16), REST + px(4), 8, 500);
  assert.equal(sent(landing(at(2, px(32), REST - px(6)), at(3, px(48), REST - px(3)), late)), 2);
});

// A hand that lies in the rest since `time` 0 and reaches 15 mm over it with a small spot.
const PALM = [at(8, px(20), REST + px(28), 26), at(9, px(45), REST + px(32), 22)];
const SPOT = at(7, px(58), REST - px(15), 10);
const finger = (id, time = 900, up = 45) => at(id, id * px(16), REST - px(up), 8, time);

test("the spot of a palm over the rest is not a finger, in whatever order it lands", () => {
  for (const hand of [[...PALM, SPOT], [SPOT, ...PALM]]) {
    const c = landing(...hand);
    assert.equal(sent(c), 0);
    for (const count of [1, 2, 3]) {
      land(c, finger(count));
      assert.equal(sent(c), count);
    }
  }
});

test("without a palm in the rest, the finger above shows that a still spot is one", () => {
  const c = landing(SPOT);
  assert.equal(sent(c), 1);
  assert.equal(c.makeWay(finger(1), REST), true);
  assert.deepEqual(decode(c.encode(0, 0)).map((f) => f.cancelled), [true], "gone before the finger comes");
  c.down(finger(1), REST);
  assert.deepEqual(decode(c.encode(0, 0)).map((f) => f.cancelled), [false]);
});

test("a spot that lands under a moving finger is the palm", () => {
  const c = landing(finger(1));
  c.move({ ...finger(1, 950), x: px(26) }, REST);
  land(c, { ...SPOT, time: 1000 });
  assert.equal(sent(c), 1);
});

test("what leaves a resting palm behind is a finger after all, but never a tap", () => {
  const c = landing(...PALM, SPOT);
  for (const up of [16, 18, 20]) c.move({ ...SPOT, y: REST - px(up) }, REST);
  assert.equal(sent(c), 0, "rolling");
  c.move({ ...SPOT, y: REST - px(23) }, REST);
  assert.equal(sent(c), 1);
  c.up(SPOT);
  assert.deepEqual(decode(c.encode(0, 0)).map((f) => f.cancelled), [true]);
});

test("a hand that slides as a whole stays a palm", () => {
  const c = landing(...PALM, SPOT);
  for (const touch of [...PALM, SPOT]) c.move({ ...touch, y: touch.y - px(12) }, REST);
  c.move({ ...SPOT, y: SPOT.y - px(13) }, REST);
  assert.equal(sent(c), 0);
});

test("a thumb that lands with the index finger can pinch while the palm rests", () => {
  const c = landing(...PALM);
  land(c, at(1, px(20), REST - px(12), 10, 900));
  land(c, finger(2, 920));
  assert.equal(sent(c), 2);
});

test("two flat fingers by the rest scroll once they move", () => {
  const flat = [1, 2].map((id) => at(id, id * px(16), REST - px(6), 13, 900));
  const c = landing(...PALM, ...flat);
  for (const up of [10, 14]) for (const touch of flat) c.move({ ...touch, y: REST - px(up) }, REST);
  assert.equal(sent(c), 2);
});

test("a finger that was let go of comes back when it moves", () => {
  const c = landing(...PALM, finger(1));
  c.cancelAll();
  assert.equal(sent(c), 0);
  c.move(PALM[0], REST);
  assert.equal(sent(c), 0, "the palm stays a palm");
  c.move(finger(1, 950), REST);
  assert.equal(sent(c), 1);
  c.up(finger(1, 960));
  assert.deepEqual(decode(c.encode(0, 0)).map((f) => f.cancelled), [true], "no tap");
});

test("a fourth finger that is lower but not by the rest counts", () => {
  const hand = [1, 2, 3].map((id) => at(id, id * px(16), REST - px(50)));
  assert.equal(sent(landing(...hand, at(4, px(62), REST - px(30)))), 4);
});

// Three fingers that go `mm` to the right and then are all taken away by the phone.
function takenAfter(mm, ids = [1, 2, 3]) {
  const c = landing(...ids.map((id) => at(id, id * px(16), 300)));
  const start = decode(c.encode(0, 0));
  for (const id of ids) c.move(at(id, id * px(16) + px(mm), 300, 8, 50), REST);
  for (const id of ids) c.cancel(id);
  return { c, start };
}

test("a swipe the phone interrupts is finished, and then the fingers lift", () => {
  const { c, start } = takenAfter(5);
  assert.equal(c.resumeSwipe(), true);
  let last = [];
  let time = 50;
  while (c.carryOn((time += 8))) last = decode(c.encode(time, 0));
  assert.ok(time > 120 && time < 250, `${time} ms`);
  assert.equal(last.length, 3);
  for (const [i, finger] of last.entries()) {
    const went = (finger.x - start[i].x) / 40;
    assert.ok(went > 40 && went < 52, `${went} mm`);
    assert.equal(finger.y, start[i].y);
  }
  assert.deepEqual(decode(c.encode(time, 0)), [], "lifted, not cancelled");
});

test("what was no swipe yet is dropped without a click", () => {
  for (const { c } of [takenAfter(0), takenAfter(1), takenAfter(10, [1, 2])]) {
    assert.equal(c.resumeSwipe(), false);
    assert.ok(decode(c.encode(0, 0)).every((f) => f.cancelled));
  }
});

test("a swipe isn't finished while a finger is still there", () => {
  const { c } = takenAfter(10, [1, 2, 3]);
  c.down(at(4, 200, 200), REST);
  assert.equal(c.resumeSwipe(), false);
});

test("three fingers are three, and four are four", () => {
  for (const count of [3, 4]) {
    const c = new Contacts();
    for (let id = 1; id <= count; id += 1) c.down(at(id, id * 60, 300), REST);
    assert.equal(decode(c.encode(0, 0)).length, count);
  }
});

// How far each finger went for the laptop, in mm, when all move `mm` to the right,
// 1 mm every `ms`.
function carried(count, mm, ms = 8) {
  const c = new Contacts();
  const ids = Array.from({ length: count }, (_, i) => i + 1);
  for (const id of ids) c.down(at(id, id * 60, 300), REST);
  const start = decode(c.encode(0, 0));
  for (let done = 1; done <= mm; done += 1) {
    for (const id of ids) c.move(at(id, id * 60 + px(done), 300, 8, done * ms), REST);
  }
  return decode(c.encode(0, 0)).map((f, i) => Math.round((f.x - start[i].x) / 40));
}

test("swipes go further than the fingers, with three and with four", () => {
  // The first 2 mm could still be a tap.
  const far = Math.round(2 + 28 * SWIPE_GAIN);
  assert.deepEqual(carried(3, 30), Array(3).fill(far));
  assert.deepEqual(carried(4, 30), Array(4).fill(far));
});

test("a very quick swipe gains less, because Linux ignores sudden jumps", () => {
  const [slow] = carried(3, 30, 4);
  const [quick] = carried(3, 30, 1.5);
  assert.equal(slow, Math.round(2 + 28 * SWIPE_GAIN));
  assert.ok(quick > 40 && quick < slow, `${quick} mm`);
});

test("pointing and scrolling stay as they are", () => {
  assert.deepEqual(carried(1, 30), [30]);
  assert.deepEqual(carried(2, 30), [30, 30]);
});

test("a finger that stays after a swipe doesn't jump, and moves normally", () => {
  const c = new Contacts();
  for (const id of [1, 2, 3]) c.down(at(id, id * 60, 300), REST);
  for (const x of [20, 100, 200]) for (const id of [1, 2, 3]) c.move(at(id, id * 60 + x, 300, 8, x), REST);
  const [before] = decode(c.encode(0, 0));
  c.up(at(2, 320, 300)), c.up(at(3, 380, 300));
  const [after] = decode(c.encode(0, 0));
  assert.deepEqual(after, before);
  c.move(at(1, 260 + px(10), 300), REST);
  assert.equal(decode(c.encode(0, 0))[0].x - after.x, 400);
});

test("three fingers tapping stay in place, however little they tremble", () => {
  assert.deepEqual(carried(3, 1), [1, 1, 1]);
});

test("there is room to swipe left from the left edge", () => {
  const c = new Contacts();
  for (const id of [1, 2, 3]) c.down(at(id, id * 60, 300), REST);
  for (const x of [50, 20, 0]) for (const id of [1, 2, 3]) c.move(at(id, x, 300, 8, 200 - x), REST);
  assert.ok(decode(c.encode(0, 0, 1, 80)).every((f) => f.x > 0));
});

test("positions are sent in real millimetres", () => {
  const c = new Contacts();
  c.down(at(1, 160, 320), REST); // 160 px = 1 inch = 25.4 mm
  assert.deepEqual(decode(c.encode(0, 0)).map(({ x, y }) => [x, y]), [[1016, 2032]]);
});
