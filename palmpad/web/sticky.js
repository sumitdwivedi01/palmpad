// A button that stays on after a short tap until it has been used once, like Shift on
// a phone's keyboard. Held down, it stays on for as long as the finger does. No DOM.

export class Sticky {
  #on = false;
  #finger = null; // the pointerId that holds it down
  #leaving = false; // it goes off when that finger lifts
  #onChange;

  constructor(onChange) {
    this.#onChange = onChange;
  }

  get on() {
    return this.#on;
  }

  // Without `latch` it is a plain button that goes off again when released.
  down(pointerId, latch = true) {
    if (this.#finger !== null) return; // a second finger on the same button
    this.#finger = pointerId;
    this.#leaving = this.#on || !latch;
    this.#set(true);
  }

  // Returns whether this finger was the one holding it.
  up(pointerId) {
    if (this.#finger === null || pointerId !== this.#finger) return false;
    this.#finger = null;
    if (this.#leaving) this.#set(false);
    return true;
  }

  // It is being used now, and what it was used for is over.
  use() {
    this.#leaving = true;
  }

  done() {
    if (this.#finger === null) this.#set(false);
  }

  reset() {
    this.#finger = null;
    this.#set(false);
  }

  #set(on) {
    if (on === this.#on) return;
    this.#on = on;
    this.#onChange(on);
  }
}
