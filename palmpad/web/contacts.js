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

// Many palms reach over the rest with a spot no larger than a finger, and some phones don't
// tell sizes at all. So this far above the rest, a touch is judged by what the hand does.
const REACH_MM = 25;
const BELOW_MM = 20; // so far below the fingers that it can't be one beside them
// A resting palm rolls a little. What goes further, while the palm doesn't, is a finger.
const ROLL_MM = 6;
const TOGETHER_MS = 200; // touches of one movement of the hand

// Three or more fingers side by side are fingers, whatever their size and even if one of
// them lands just inside the rest: a relaxed hand puts them down flat and low.
const ROW_FINGERS = 3;
const ROW_MM = 25; // from one finger to the next
const OVER_EDGE_MM = 10;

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

// When the phone takes three or more fingers away in the middle of a swipe, the page
// finishes the swipe for them, as long and about as fast as a hand would.
const SWIPE_CLEAR_MM = 2; // from here on it is a swipe, and its direction is known
const SWIPE_MM = 30;
const SWIPE_PACE = 0.2; // mm per ms

export class Contacts {
  constructor() {
    this.fingers = new Map(); // pointerId -> finger
    this.palms = new Map(); // pointerId -> the same, not sent to the laptop
    this.cancelled = []; // reported once, in the next frame
    this.unfinished = null; // the direction of a swipe that goes on without the fingers
    this.sequence = 0;
  }

  // `touch` is {pointerId, x, y, size, time}: CSS pixels relative to the pad.
  // `restTop` is the y where the palm rest begins.

  // Where a touch lands can show that an earlier one is the palm. Call this before `down`,
  // and when it returns true tell the laptop first, so that it sees the palm leave and then
  // a finger come. Both at once would not be a tap.
  makeWay(touch, restTop) {
    const landing = contactFrom(touch);
    const palm = isPalm(landing, restTop);
    let changed = false;
    for (const [pointerId, finger] of [...this.fingers]) {
      const earlier = landing.startTime - finger.startTime;
      const revealed = palm
        ? isSameHand(landing, finger) // which is being laid down
        : earlier >= TOGETHER_MS && isBelow(finger, landing);
      if (!revealed || finger.inRow || !isDoubtful(finger, restTop)) continue;
      this.#reject(pointerId, finger);
      changed = true;
    }
    return changed;
  }

  // Returns whether the laptop's fingers changed.
  down(touch, restTop, late = false) {
    const contact = { ...contactFrom(touch), late };
    const palm =
      isPalm(contact, restTop) ||
      this.fingers.size >= MAX_FINGERS ||
      (isDoubtful(contact, restTop) && this.#belongsToPalm(contact, restTop));
    if (palm) this.palms.set(touch.pointerId, contact);
    else this.#accept(touch.pointerId, contact);
    return this.#sortByRow(restTop) || !palm;
  }

  // `scale` is the one that `encode` will get.
  move(touch, restTop, scale = 1) {
    const palm = this.palms.get(touch.pointerId);
    if (palm) {
      follow(palm, touch);
      if (!this.#goesItsOwnWay(palm, restTop)) return false;
      this.#accept(touch.pointerId, { ...palm, late: true });
      return true;
    }
    const finger = this.fingers.get(touch.pointerId);
    // `cancelAll` let go of it, for example because the screen changed its size, but it is
    // still there.
    if (!finger) return this.down(touch, restTop, true);
    this.#advance(finger, touch, scale);
    // A palm often lands small and then spreads out.
    if (finger.travel < COMMITTED_MM && looksLikePalm(finger, restTop)) {
      this.#reject(touch.pointerId, finger);
    }
    return true;
  }

  // Returns the finger that lifted, or null if it was a palm.
  up(touch) {
    if (this.palms.delete(touch.pointerId)) return null;
    const finger = this.fingers.get(touch.pointerId) ?? null;
    // For the laptop a late one has only just landed. It must not take that for a tap.
    if (finger?.late) this.#cancel(touch.pointerId, finger);
    else this.fingers.delete(touch.pointerId);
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
    this.unfinished = null;
  }

  // Call this when the phone has taken touches away. If those were all fingers of a swipe,
  // they come back to finish it with `carryOn`, and this returns true.
  resumeSwipe() {
    if (this.fingers.size || this.cancelled.length < ROW_FINGERS) return false;
    const count = this.cancelled.length;
    const x = this.cancelled.reduce((sum, f) => sum + f.x - f.startX, 0) / count;
    const y = this.cancelled.reduce((sum, f) => sum + f.y - f.startY, 0) / count;
    const went = Math.hypot(x, y);
    if (went * MM_PER_PX < SWIPE_CLEAR_MM) return false;
    this.unfinished = { x: x / went, y: y / went, left: SWIPE_MM - went * MM_PER_PX };
    for (const finger of this.cancelled) this.fingers.set(finger, finger);
    this.cancelled = [];
    return true;
  }

  // Moves these fingers to where they would be at `time`. When the swipe is long enough
  // they lift, and this returns false.
  carryOn(time, scale = 1) {
    const { x, y, left } = this.unfinished;
    if (left <= 0) {
      this.fingers.clear();
      this.unfinished = null;
      return false;
    }
    let step = 0;
    for (const finger of this.fingers.values()) {
      step = Math.max(0, time - finger.time) * SWIPE_PACE;
      const px = step / MM_PER_PX;
      this.#advance(finger, { x: finger.x + x * px, y: finger.y + y * px, time }, scale);
    }
    this.unfinished.left -= step;
    return true;
  }

  // `originMm` is where the pad's top left corner lies on the virtual touchpad, which is
  // larger so that swipes have room on every side.
  encode(timeMs, buttons, scale = 1, originMm = 0) {
    const all = [...this.fingers.values(), ...this.cancelled].slice(0, MAX_CONTACTS);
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
      view.setUint8(at + 1, index >= this.fingers.size ? 1 : 0);
      view.setUint16(at + 2, toUnits(finger.x + finger.aheadX), true);
      view.setUint16(at + 4, toUnits(finger.y + finger.aheadY), true);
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

  #advance(finger, touch, scale) {
    // Not before it is clearly more than a tap, which has to stay in place.
    if (this.fingers.size >= ROW_FINGERS && finger.travel > TAP_MOVE_MM) {
      this.#stretch(finger, touch, scale);
    }
    follow(finger, touch);
  }

  #accept(pointerId, contact) {
    this.palms.delete(pointerId);
    // A copy, because the same touch may still be waiting in `cancelled`.
    this.fingers.set(pointerId, { ...contact, id: this.#freeId() });
  }

  #reject(pointerId, finger) {
    this.#cancel(pointerId, finger);
    this.palms.set(pointerId, finger);
  }

  #cancel(pointerId, finger) {
    this.fingers.delete(pointerId);
    this.cancelled.push(finger);
  }

  // For a touch that lands a little above the rest.
  #belongsToPalm(contact, restTop) {
    const withPalm = (palm) => isPalm(palm, restTop) && isSameHand(palm, contact);
    const underBusyFinger = (finger) => finger.travel >= COMMITTED_MM && isBelow(contact, finger);
    return (
      [...this.palms.values()].some(withPalm) ||
      [...this.fingers.values()].some(underBusyFinger) ||
      isStray(contact, this.#row(restTop), restTop)
    );
  }

  #goesItsOwnWay(contact, restTop) {
    if (contact.size >= PALM_MM || contact.startY >= restTop) return false;
    if (contact.travel < ROLL_MM || this.fingers.size >= MAX_FINGERS) return false;
    const resting = (palm) => palm.travel < contact.travel / 2 || couldBeBeside(palm, contact);
    return [...this.palms.values()].every((palm) => palm === contact || resting(palm));
  }

  // The fingers that landed side by side, or nothing if they are fewer than three.
  #row(restTop) {
    const waiting = [...this.fingers.values(), ...this.palms.values()].filter(
      (c) => c.size < PALM_MM && (c.startY - restTop) * MM_PER_PX < OVER_EDGE_MM,
    );
    while (waiting.length >= ROW_FINGERS) {
      const row = [waiting.pop()];
      for (const member of row) {
        for (const other of waiting.filter((c) => areNeighbours(member, c))) {
          row.push(...waiting.splice(waiting.indexOf(other), 1));
        }
      }
      const above = row.filter((c) => c.startY < restTop).length;
      // A palm can touch in several places too, but not with most of them above its rest.
      if (row.length >= ROW_FINGERS && above >= ROW_FINGERS - 1) return row;
    }
    return [];
  }

  // Corrects what was decided before the whole row was down.
  #sortByRow(restTop) {
    const row = this.#row(restTop);
    let changed = false;
    for (const contact of row) contact.inRow = true;
    for (const [pointerId, palm] of [...this.palms]) {
      if (!row.includes(palm) || this.fingers.size >= MAX_FINGERS) continue;
      this.#accept(pointerId, palm);
      changed = true;
    }
    for (const [pointerId, finger] of [...this.fingers]) {
      if (!isStray(finger, row, restTop)) continue;
      this.#reject(pointerId, finger);
      changed = true;
    }
    return changed;
  }

  #freeId() {
    const used = new Set([...this.fingers.values(), ...this.cancelled].map((f) => f.id));
    let id = 0;
    while (used.has(id)) id += 1;
    return id;
  }
}

function contactFrom(touch) {
  const contact = {
    startX: touch.x,
    startY: touch.y,
    startTime: touch.time,
    travel: 0,
    size: 0, // the largest so far, in mm
    inRow: false,
    // How far swiping has carried it beyond where it is. Kept until it lifts, because
    // jumping back would look like a movement.
    aheadX: 0,
    aheadY: 0,
    speed: 0, // while swiping, for the laptop, in mm per ms
  };
  follow(contact, touch);
  return contact;
}

function follow(contact, touch) {
  contact.x = touch.x;
  contact.y = touch.y;
  contact.time = touch.time;
  contact.size = Math.max(contact.size, (touch.size || 0) * MM_PER_PX);
  const distance = Math.hypot(touch.x - contact.startX, touch.y - contact.startY) * MM_PER_PX;
  contact.travel = Math.max(contact.travel, distance);
}

function looksLikePalm({ y, size, inRow }, restTop) {
  const nearRest = (restTop - y) * MM_PER_PX < NEAR_REST_MM;
  return size >= (nearRest && !inRow ? PALM_NEAR_REST_MM : PALM_MM);
}

// Size or place alone are enough to tell.
function isPalm(contact, restTop) {
  return contact.startY >= restTop || looksLikePalm(contact, restTop);
}

// Could be a finger or a spot of the palm.
function isDoubtful(contact, restTop) {
  return (restTop - contact.startY) * MM_PER_PX < REACH_MM && contact.travel < ROLL_MM;
}

function isBelow(contact, finger) {
  return (contact.y - finger.y) * MM_PER_PX >= BELOW_MM;
}

function isStray(contact, row, restTop) {
  if (!row.length || !isDoubtful(contact, restTop)) return false;
  return row.every((finger) => isBelow(contact, finger));
}

function landedTogether(a, b) {
  return Math.abs(a.startTime - b.startTime) < TOGETHER_MS;
}

function areNeighbours(a, b) {
  const apart = Math.hypot(a.startX - b.startX, a.startY - b.startY) * MM_PER_PX;
  return apart < ROW_MM && landedTogether(a, b);
}

// Two fingers side by side at the edge of the rest say nothing about each other.
function couldBeBeside(palm, contact) {
  return palm.size < PALM_MM && areNeighbours(palm, contact);
}

function isSameHand(palm, contact) {
  return landedTogether(palm, contact) && !couldBeBeside(palm, contact);
}

function clampU16(value) {
  return Math.min(65535, Math.max(0, Math.round(value)));
}
