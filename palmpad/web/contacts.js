// Decides which touches are fingers and which are the resting palm, and packs
// the fingers into the binary frames described in protocol.py. No DOM in here.

export const UNITS_PER_MM = 40;
// Browsers define one CSS pixel as 1/160 inch on phones, near enough to give
// true millimetres on nearly every device.
export const MM_PER_PX = 25.4 / 160;

const MAX_FINGERS = 5;
const MAX_CONTACTS = 16;
const HEADER_BYTES = 9;

// A fingertip is usually 6-12 mm across, the edge of a palm 20 mm or more.
const PALM_MM = 17;
// Next to the palm rest a smaller blob is already suspicious.
const PALM_NEAR_REST_MM = 12;
const NEAR_REST_MM = 10;
// Once a contact has clearly moved like a finger, never reclassify it.
const COMMITTED_MM = 3;

// Between the three fingers that stand for one, about as far as real ones.
const TRIO_MM = 12;

export const TAP_MS = 180;
export const TAP_MOVE_MM = 1.3;

// Three fingers side by side leave little room for a swipe on a phone. So with three or
// more, moving 3 cm counts as 5 cm.
export const SWIPE_GAIN = 5 / 3;
// Linux ignores a finger that gets faster by 7 mm per 12 ms at once, or moves 20 mm in that
// time, and only looks at movements less than 30 ms apart. The extra distance stays below.
const SPEED_UP = 0.5; // mm per ms
const TOP_SPEED = 1.5;
const PAUSE_MS = 30;

export class Contacts {
  constructor() {
    this.fingers = new Map(); // pointerId -> finger
    this.palms = new Set(); // pointerIds ignored until they lift
    this.cancelled = []; // reported once, in the next frame
    this.sequence = 0;
  }

  // `touch` is {pointerId, x, y, size, time}: CSS pixels relative to the pad.
  // `restTop` is the y where the palm rest begins. With `trioAt` the laptop gets three
  // fingers for this one, starting side by side at that x and y. It only matters how they
  // move, and in the middle of the virtual touchpad they have room for that.
  down(touch, restTop, trioAt = null) {
    const inRest = touch.y >= restTop;
    if (inRest || this.#looksLikePalm(touch, restTop) || this.fingers.size >= MAX_FINGERS) {
      this.palms.add(touch.pointerId);
      return false;
    }
    this.fingers.set(touch.pointerId, {
      id: this.#freeId(),
      x: touch.x,
      y: touch.y,
      startX: touch.x,
      startY: touch.y,
      startTime: touch.time,
      travel: 0,
      // How far swiping has carried it beyond where it is. Kept until it lifts, because
      // jumping back would look like a movement.
      aheadX: 0,
      aheadY: 0,
      speed: 0, // while swiping, for the laptop, in mm per ms
      time: touch.time,
      trioAt,
    });
    return true;
  }

  // `scale` is the one that `encode` will get.
  move(touch, restTop, scale = 1) {
    const finger = this.fingers.get(touch.pointerId);
    if (!finger) return false;
    // Not before it is clearly more than a tap, which has to stay in place.
    if ((this.fingers.size >= 3 || finger.trioAt !== null) && finger.travel > TAP_MOVE_MM) {
      this.#stretch(finger, touch, scale);
    }
    finger.x = touch.x;
    finger.y = touch.y;
    finger.time = touch.time;
    const distance = Math.hypot(touch.x - finger.startX, touch.y - finger.startY) * MM_PER_PX;
    finger.travel = Math.max(finger.travel, distance);
    // A palm often lands small and then spreads out.
    if (finger.travel < COMMITTED_MM && this.#looksLikePalm(touch, restTop)) {
      this.#cancel(touch.pointerId, finger);
      this.palms.add(touch.pointerId);
    }
    return true;
  }

  // Returns the finger that lifted, or null if it was a palm.
  up(touch) {
    if (this.palms.delete(touch.pointerId)) return null;
    const finger = this.fingers.get(touch.pointerId) ?? null;
    this.fingers.delete(touch.pointerId);
    return finger;
  }

  // The phone's OS took this touch away; it must not turn into a click.
  cancel(pointerId) {
    if (this.palms.delete(pointerId)) return false;
    const finger = this.fingers.get(pointerId);
    if (finger) this.#cancel(pointerId, finger);
    return Boolean(finger);
  }

  cancelAll() {
    for (const [pointerId, finger] of this.fingers) this.#cancel(pointerId, finger);
    this.palms.clear();
  }

  // `originMm` is where the pad's top left corner lies on the virtual touchpad, which is
  // larger so that swipes have room on every side.
  encode(timeMs, buttons, scale = 1, originMm = 0) {
    const down = [...this.fingers.values()].flatMap(asContacts);
    const all = [...down, ...this.cancelled.flatMap(asContacts)].slice(0, MAX_CONTACTS);
    const view = new DataView(new ArrayBuffer(HEADER_BYTES + all.length * 6));
    this.sequence = (this.sequence + 1) & 0xffff;
    view.setUint8(0, 1);
    view.setUint8(1, all.length);
    view.setUint16(2, this.sequence, true);
    view.setUint32(4, Math.round(timeMs * 10) >>> 0, true);
    view.setUint8(8, buttons);
    const toUnits = (px) => clampU16((px * MM_PER_PX * scale + originMm) * UNITS_PER_MM);
    all.forEach((finger, index) => {
      const at = HEADER_BYTES + index * 6;
      view.setUint8(at, finger.id);
      view.setUint8(at + 1, index >= down.length ? 1 : 0);
      view.setUint16(at + 2, toUnits(finger.x), true);
      view.setUint16(at + 4, toUnits(finger.y), true);
    });
    this.cancelled = [];
    return view.buffer;
  }

  #stretch(finger, touch, scale) {
    const [dx, dy, ms] = [touch.x - finger.x, touch.y - finger.y, touch.time - finger.time];
    const went = Math.hypot(dx, dy) * MM_PER_PX * scale;
    if (!went || ms <= 0) return;
    const most = Math.min(finger.speed + SPEED_UP, TOP_SPEED) * ms;
    const gain = Math.min(SWIPE_GAIN, Math.max(1, most / went));
    finger.aheadX += dx * (gain - 1);
    finger.aheadY += dy * (gain - 1);
    if (ms < PAUSE_MS) finger.speed = (went * gain) / ms;
  }

  #cancel(pointerId, finger) {
    this.fingers.delete(pointerId);
    this.cancelled.push(finger);
  }

  #looksLikePalm(touch, restTop) {
    const size = (touch.size || 0) * MM_PER_PX;
    const nearRest = (restTop - touch.y) * MM_PER_PX < NEAR_REST_MM;
    return size >= (nearRest ? PALM_NEAR_REST_MM : PALM_MM);
  }

  #freeId() {
    const used = new Set([...this.fingers.values(), ...this.cancelled].map((f) => f.id));
    let id = 0;
    while (used.has(id)) id += 1;
    return id;
  }
}

function asContacts({ id, x, y, startX, startY, aheadX, aheadY, trioAt }) {
  if (trioAt === null) return [{ id, x: x + aheadX, y: y + aheadY }];
  return [-1, 0, 1].map((side, index) => ({
    id: id + index * MAX_CONTACTS, // different from every other finger's
    x: trioAt + x + aheadX - startX + (side * TRIO_MM) / MM_PER_PX,
    y: trioAt + y + aheadY - startY,
  }));
}

function clampU16(value) {
  return Math.min(65535, Math.max(0, Math.round(value)));
}
